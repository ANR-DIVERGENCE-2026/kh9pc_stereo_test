"""Projects of several strips: one strip configuration each, then run on its own by kh9pc-stereo."""

import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import tomlkit

from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.scenes import find_strips, read_footprints, strip_id

logger = logging.getLogger(__name__)


def prepare_strips(project_file: str | Path, overwrite: bool = False) -> None:
    """Group the scenes of a project into strips, list them, and write a configuration per strip.

    The project configuration is a strip configuration without its scenes: `entity_ids` is optional and restricts
    the scenes considered (all those of `scenes_metadata_file` by default), and `output_dir` is the project directory.
    Each strip gets the directory `<output_dir>/<strip_id>`, with a `strip.toml` copied from the project
    configuration, comments included, with the scenes and output directory of the strip, and `ortho_file` in that
    directory unless the project sets one. `<output_dir>/strips.gpkg` lists the strips (layer "strips") and the
    scenes left out with the reason (layer "excluded"), and is rewritten at each call.

    :param project_file: path to the project configuration
    :param overwrite: rewrite the strip configurations that already exist, which are otherwise kept since they may
        have been edited
    """
    project_text = Path(project_file).read_text()
    project = tomlkit.parse(project_text).unwrap()
    candidates = project.pop("entity_ids", None)
    # Validated with placeholders for what each strip sets, to catch errors before writing anything
    settings = PipelineConfig.model_validate({"ortho_file": "", **project, "entity_ids": []})

    footprints = read_footprints(settings.scenes_metadata_file, candidates)
    has_image = np.array([(settings.images_dir / f"{e}.tif").exists() for e in footprints.index])
    strips = find_strips(footprints[has_image], settings.pair_min_overlap, settings.bundle_adjust.match_min_overlap)

    for ids in strips:
        strip_dir = settings.output_dir / strip_id(ids)
        config_file = strip_dir / "strip.toml"
        if skip_existing(config_file, overwrite):
            continue
        strip = tomlkit.parse(project_text)
        strip["output_dir"] = str(strip_dir)
        strip["entity_ids"] = tomlkit.array(ids).multiline(True)
        if "ortho_file" not in strip:
            strip["ortho_file"] = str(strip_dir / "esri_ortho.tif")
        PipelineConfig.model_validate(strip.unwrap())
        header = f"# {strip_id(ids)} of {Path(project_file).resolve()}, written by kh9pc-prepare-strips\n\n"
        with atomic_output(config_file) as tmp:
            tmp.write_text(header + tomlkit.dumps(strip))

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

