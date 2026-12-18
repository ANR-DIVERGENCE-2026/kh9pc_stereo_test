"""Projects of several strips: one strip configuration each, then run on its own by kh9pc stereo."""

import logging
import tomllib
from pathlib import Path

import geopandas as gpd
import numpy as np

from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.toml_writer import model_to_toml
from kh9pc_stereo.scenes import find_strips, read_entity_ids, read_footprints, strip_id

logger = logging.getLogger(__name__)


def create_project(project_file: str | Path, overwrite: bool = False) -> None:
    """Write a project configuration with every default setting and the input paths left to fill in.

    :param project_file: path to the project configuration to write
    :param overwrite: rewrite the file if it already exists
    """
    if skip_existing(project_file, overwrite):
        return
    required = ["output_dir", "images_dir", "scenes_metadata_file", "ref_dem_file", "unstable_mask_file"]
    # None is written as a commented-out key, for what a project may leave unset
    template = PipelineConfig.model_construct(**dict.fromkeys(required, ""), entity_id_file=None, ortho_file=None)
    header = (
        "Project configuration, written by kh9pc create. Fill in the empty paths, then run kh9pc prepare-stereo on this "
        "file. entity_id_file restricts the scenes considered (all those of scenes_metadata_file by default); without "
        "ortho_file, each strip expects its own esri_ortho.tif in its directory."
    )
    with atomic_output(project_file) as tmp:
        tmp.write_text(model_to_toml(template, header, exclude={"threads", "overwrite"}))
    logger.info("Project configuration written to %s", project_file)


def prepare_strips(project_file: str | Path, overwrite: bool = False) -> None:
    """Group the scenes of a project into strips, list them, and write a configuration per strip.

    The project configuration is a strip configuration without its scenes: `entity_id_file` is optional and restricts
    the scenes considered (all those of `scenes_metadata_file` by default), and `output_dir` is the project directory.
    Each strip gets the directory `<output_dir>/<strip_id>`, with a `strip.toml` holding every setting, commented:
    those of the project and the defaults, with the scenes and output directory of the strip, and `ortho_file` in
    that directory unless the project sets one. `<output_dir>/strips.gpkg` lists the strips (layer "strips") and the
    scenes left out with the reason (layer "excluded"), and is rewritten at each call.

    :param project_file: path to the project configuration
    :param overwrite: rewrite the strip configurations that already exist, which are otherwise kept since they may
        have been edited
    """
    with open(project_file, "rb") as file:
        project = tomllib.load(file)
    candidate_file = project.pop("entity_id_file", None)
    candidates = None if candidate_file is None else read_entity_ids(candidate_file)
    # Validated with a placeholder for what each strip sets, to catch errors before writing anything
    settings = PipelineConfig.model_validate({"ortho_file": "unset", **project})

    footprints = read_footprints(settings.scenes_metadata_file, candidates)
    has_image = np.array([(settings.images_dir / f"{e}.tif").exists() for e in footprints.index])
    strips = find_strips(footprints[has_image], settings.pair_min_overlap, settings.bundle_adjust.match_min_overlap)

    for ids in strips:
        strip_dir = settings.output_dir / strip_id(ids)
        config_file = strip_dir / "strip.toml"
        if skip_existing(config_file, overwrite):
            continue
        entity_id_file = strip_dir / "entity_ids.txt"
        # Before the validation, which needs the file to exist
        with atomic_output(entity_id_file) as tmp:
            tmp.write_text("".join(f"{e}\n" for e in ids))
        strip = PipelineConfig.model_validate(
            {
                "ortho_file": strip_dir / "esri_ortho.tif",
                **project,
                "output_dir": strip_dir,
                "entity_id_file": entity_id_file,
            }
        )
        header = f"{strip_id(ids)} of {Path(project_file).resolve()}, written by kh9pc prepare-stereo"
        with atomic_output(config_file) as tmp:
            # Set by the command line at each run
            tmp.write_text(model_to_toml(strip, header, exclude={"threads", "overwrite"}))

    in_strips = {e for ids in strips for e in ids}
    excluded = footprints.assign(reason=np.where(has_image, "no stereo pair", "no image"))
    excluded = excluded.loc[~excluded.index.isin(in_strips), ["reason", "geometry"]]
    strips_table = gpd.GeoDataFrame(
        {"strip_id": [strip_id(ids) for ids in strips], "entity_ids": [",".join(ids) for ids in strips]},
        geometry=[footprints.loc[ids].union_all() for ids in strips],
        crs=footprints.crs,
    )
    with atomic_output(settings.output_dir / "strips.gpkg") as tmp:
        strips_table.to_file(tmp, layer="strips")
        excluded.reset_index().to_file(tmp, layer="excluded")
    logger.info("%d strips, %d scenes left out (layer excluded of strips.gpkg)", len(strips), len(excluded))


def strip_config_file(project_file: str | Path, strip: str) -> Path:
    """Find the configuration of one strip of a project, among those written by `prepare_strips`.

    :param project_file: path to the project configuration
    :param strip: strip id, or index of the strip in the "strips" layer of `<output_dir>/strips.gpkg`
    :return: path to the strip.toml of the strip
    """
    with open(project_file, "rb") as file:
        output_dir = Path(tomllib.load(file)["output_dir"])
    strip_ids = list(gpd.read_file(output_dir / "strips.gpkg", layer="strips")["strip_id"])
    if strip.isdigit() and int(strip) < len(strip_ids):
        strip = strip_ids[int(strip)]
    if strip not in strip_ids:
        raise ValueError(f"neither a strip of {project_file} nor an index below {len(strip_ids)}: {strip}")
    return output_dir / strip / "strip.toml"
