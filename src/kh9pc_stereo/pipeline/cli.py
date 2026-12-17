"""Command line of the reference pipeline."""

import logging
import shlex
from pathlib import Path

import click
import rasterio

from kh9pc_stereo import run_log
from kh9pc_stereo.pipeline import project
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.steps import (
    bundle_adjust,
    camera_init,
    gcp,
    init,
    mosaic,
    refine,
    refine_mosaic,
    refine_stereo_dem,
    stereo_dem,
)
from kh9pc_stereo.reference import download_esri_ortho

STEPS = [init, camera_init, gcp, bundle_adjust, stereo_dem, mosaic, refine, refine_stereo_dem, refine_mosaic]
# Steps that process each stereo pair on its own, and so accept --pair
PAIR_STEPS = {4, 7}



def _find_config(ctx: click.Context, param: click.Parameter, config_file: Path | None) -> Path:
    """Default --config to the single .toml of the current directory."""
    if config_file is not None:
        return config_file
    match sorted(Path.cwd().glob("*.toml")):
        case [config_file]:
            return config_file
        case []:
            raise click.UsageError(f"no .toml file in {Path.cwd()}, give one with -c/--config")
        case files:
            names = ", ".join(file.name for file in files)
            raise click.UsageError(f"several .toml files in {Path.cwd()} ({names}), choose one with -c/--config")


config_option = click.option(
    "-c",
    "--config",
    "config_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    callback=_find_config,
    help="TOML configuration file; by default the only .toml of the current directory.",
)
overwrite_option = click.option("--overwrite", is_flag=True, default=None, help="Overwrite existing files")


class _PositionalConfig(click.Command):
    """Also accept the configuration as first argument, as Slurm jobs submitted before --config still call it.

    Temporary: remove once those jobs are over.
    """

    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        """Turn a leading TOML file into --config."""
        if args and args[0].endswith(".toml"):
            args = ["-c", *args]
        return super().parse_args(ctx, args)


@click.group()
def cli() -> None:
    """Build DEMs from KH-9 panoramic camera images with the Ames Stereo Pipeline."""


@cli.command(cls=_PositionalConfig)
@config_option
@click.argument("steps", nargs=-1, type=click.IntRange(0, len(STEPS) - 1))
@overwrite_option
@click.option("--threads", type=click.IntRange(0), default=0, help="Threads of each ASP tool; 0 for every core.")
@click.option(
    "-s",
    "--strip",
    help="Take --config as a project and process this strip: its id, or its index in the strips of strips.gpkg.",
)
@click.option(
    "-p",
    "--pair",
    help="Process only this stereo pair (steps 4 and 7 only): its id, or its index in the list of kh9pc pairs.",
)
def stereo(
    config_file: Path, steps: tuple[int, ...], overwrite: bool, threads: int, strip: str | None, pair: str | None
) -> None:
    """Run STEPS (all by default, always in order) on one strip.

    The strip is the one described by the configuration, or, with --strip, one of the strips of a project
    configuration, read from the strip.toml written by kh9pc prepare-stereo.

    Steps: 0 init, 1 camera-init, 2 gcp, 3 bundle-adjust, 4 stereo-dem, 5 mosaic, 6 refine, 7 refine-stereo-dem,
    8 refine-mosaic. Steps 4 and 7 work per pair, the others on the whole strip.
    The commands run are appended to commands.sh in the output directory.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if strip is not None:
        config_file = project.strip_config_file(config_file, strip)
    config = PipelineConfig.from_toml(config_file)
    config.overwrite = overwrite
    config.threads = threads
    steps = sorted(set(steps or range(len(STEPS))))
    pair_id = None
    if pair is not None:
        if not set(steps) <= PAIR_STEPS:
            raise click.UsageError(f"--pair only goes with steps {' and '.join(map(str, sorted(PAIR_STEPS)))}")
        pair_ids = list(config.pair_images)
        pair_id = pair_ids[int(pair)] if pair.isdigit() and int(pair) < len(pair_ids) else pair
        if pair_id not in config.pair_images:
            message = f"neither a stereo pair of the strip nor an index below {len(pair_ids)}: {pair}"
            raise click.BadParameter(message, param_hint="--pair")

    title = f"kh9pc stereo -c {config_file.resolve()} {shlex.join(map(str, steps))}"
    title += f" --pair {pair_id}" if pair_id else ""
    title += " --overwrite" if overwrite else ""
    title += f" --threads {threads}" if threads else ""
    run_log.start(config.output_dir, title, config.asp_bin_dir, _run_context(config, steps, pair_id))

    for step in steps:
        if pair_id is None:
            STEPS[step].run(config)
        else:
            STEPS[step].run(config, pair_id)


def _run_context(config: PipelineConfig, steps: list[int], pair_id: str | None) -> dict:
    """Steps, pair, configuration and raw image sizes (width, height in pixels) of a run, for resources.jsonl."""
    image_sizes = {}
    for entity_id in config.entity_ids:
        with rasterio.open(config.images_dir / f"{entity_id}.tif") as src:
            image_sizes[entity_id] = [src.width, src.height]
    return {"steps": steps, "pair": pair_id, "config": config.model_dump(mode="json"), "image_sizes": image_sizes}


@cli.command()
@config_option
@click.option("-s", "--strip", help="Take --config as a project and print the pairs of this strip: its id or index.")
def pairs(config_file: Path, strip: str | None) -> None:
    """Print the stereo pairs of the strip described by the configuration, one pair id per line.

    The line number, from 0, is the index accepted by kh9pc stereo --pair. The pairs come from the footprints, so
    the list is known before step 0, e.g. to size a Slurm array over steps 4 and 7.
    """
    if strip is not None:
        config_file = project.strip_config_file(config_file, strip)
    click.echo("\n".join(PipelineConfig.from_toml(config_file).pair_images))


@cli.command()
@click.argument("ref_dem_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("output_file", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--res", type=float, default=12, show_default=True, help="Pixel size, in units of the DEM CRS.")
def ortho(ref_dem_file: Path, output_file: Path, res: float) -> None:
    """Download the ESRI World Imagery orthoimage over the extent of REF_DEM_FILE into OUTPUT_FILE.

    The orthoimage is in the CRS of the DEM, which must be projected.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    with rasterio.open(ref_dem_file) as src:
        bounds, crs = tuple(src.bounds), src.crs.to_string()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    download_esri_ortho(output_file, bounds, crs, res)


@cli.command()
@click.argument("project_file", type=click.Path(dir_okay=False, path_type=Path))
@overwrite_option
def create(project_file: Path, overwrite: bool) -> None:
    """Write a project configuration to PROJECT_FILE, with the input paths left to fill in."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    project.create_project(project_file, overwrite)


@cli.command()
@click.argument("scheduler", type=click.Choice(["slurm"]))
@config_option
@overwrite_option
def add_hpc(scheduler: str, config_file: Path, overwrite: bool) -> None:
    """Write the job script of a project into the SCHEDULER directory beside its configuration.

    Run the script on the login node with a strip id or index: it submits the pipeline on that strip as chained jobs,
    with one array task per pair.
    """
    script = config_file.resolve().parent / scheduler / "submit_strip.sh"
    if script.exists() and not overwrite:
        raise click.UsageError(f"{script} already exists, use --overwrite to replace it")
    template = (Path(__file__).parent / "templates" / scheduler / "submit_strip.sh").read_text()
    script.parent.mkdir(exist_ok=True)
    for name, value in {"config_file": config_file.resolve(), "log_dir": script.parent / "logs"}.items():
        template = template.replace(f"{{{{ {name} }}}}", str(value))
    script.write_text(template)
    script.chmod(0o755)
    click.echo(f"wrote {script}")


@cli.command()
@config_option
@overwrite_option
def prepare_stereo(config_file: Path, overwrite: bool) -> None:
    """Group the scenes of a project into strips and write a configuration per strip.

    The strips are listed in <output_dir>/strips.gpkg; each is then run on its own with
    kh9pc stereo -c <project.toml> --strip <strip_id>.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    project.prepare_strips(config_file, overwrite)


if __name__ == "__main__":
    cli()
