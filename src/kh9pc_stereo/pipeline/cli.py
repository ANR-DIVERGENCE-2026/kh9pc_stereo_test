"""Command line of the reference pipeline."""

import logging
import shlex
from datetime import datetime
from pathlib import Path

import click
import rasterio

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
from kh9pc_stereo.shell import log_commands_to

STEPS = [init, camera_init, gcp, bundle_adjust, stereo_dem, mosaic, refine, refine_stereo_dem, refine_mosaic]
# Steps that process each stereo pair on its own, and so accept --pair
PAIR_STEPS = {4, 7}


@click.group()
def cli() -> None:
    """Build DEMs from KH-9 panoramic camera images with the Ames Stereo Pipeline."""


@cli.command()
@click.argument("config_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("steps", nargs=-1, type=click.IntRange(0, len(STEPS) - 1))
@click.option("--overwrite", is_flag=True, help="Redo the outputs that already exist.")
@click.option("--threads", type=click.IntRange(0), default=0, help="Threads of each ASP tool; 0 for every core.")
@click.option(
    "--pair",
    help="Process only this stereo pair (steps 4 and 7 only): its id, or its index in the list of kh9pc pairs.",
)
def stereo(config_file: Path, steps: tuple[int, ...], overwrite: bool, threads: int, pair: str | None) -> None:
    """Run STEPS (all by default, always in order) on the strip described by CONFIG_FILE.

    Steps: 0 init, 1 camera-init, 2 gcp, 3 bundle-adjust, 4 stereo-dem, 5 mosaic, 6 refine, 7 refine-stereo-dem,
    8 refine-mosaic. Steps 4 and 7 work per pair, the others on the whole strip.
    The commands run are appended to commands.sh in the output directory.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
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

    header = f"\n# ===== {datetime.now():%Y-%m-%d %H:%M:%S} kh9pc stereo {config_file.resolve()} {shlex.join(map(str, steps))}"
    header += f" --pair {pair_id}" if pair_id else ""
    header += " --overwrite" if overwrite else ""
    header += f" --threads {threads}\n" if threads else "\n"
    if config.asp_bin_dir is not None:
        header += f"export PATH={shlex.quote(str(config.asp_bin_dir))}:$PATH\n"
    log_commands_to(config.output_dir / "commands.sh", header, _run_context(config, steps, pair_id))

    for step in steps:
        if pair_id is None:
            STEPS[step].run(config)
        else:
            STEPS[step].run(config, pair_id)


# Entry point of the former kh9pc-stereo script, which Slurm jobs submitted before the rename still call
main = stereo


def _run_context(config: PipelineConfig, steps: list[int], pair_id: str | None) -> dict:
    """Steps, pair, configuration and raw image sizes (width, height in pixels) of a run, for resources.jsonl."""
    image_sizes = {}
    for entity_id in config.entity_ids:
        with rasterio.open(config.images_dir / f"{entity_id}.tif") as src:
            image_sizes[entity_id] = [src.width, src.height]
    return {"steps": steps, "pair": pair_id, "config": config.model_dump(mode="json"), "image_sizes": image_sizes}


@cli.command()
@click.argument("config_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def pairs(config_file: Path) -> None:
    """Print the stereo pairs of the strip described by CONFIG_FILE, one pair id per line.

    The line number, from 0, is the index accepted by kh9pc stereo --pair. The pairs come from the footprints, so
    the list is known before step 0, e.g. to size a Slurm array over steps 4 and 7.
    """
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
@click.option("--overwrite", is_flag=True, help="Rewrite the file if it already exists.")
def create(project_file: Path, overwrite: bool) -> None:
    """Write a project configuration to PROJECT_FILE, with the input paths left to fill in."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    project.create_project(project_file, overwrite)


@cli.command()
@click.argument("project_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--overwrite", is_flag=True, help="Rewrite the strip configurations that already exist.")
def prepare_stereo(project_file: Path, overwrite: bool) -> None:
    """Group the scenes of the project PROJECT_FILE into strips and write a configuration per strip.

    The strips are listed in <output_dir>/strips.gpkg; each is then run on its own with
    kh9pc stereo <output_dir>/<strip_id>/strip.toml.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    project.prepare_strips(project_file, overwrite)


if __name__ == "__main__":
    cli()
