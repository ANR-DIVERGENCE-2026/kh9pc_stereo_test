"""Step 4: stereo DEM of each pair."""

from collections.abc import Iterable, Mapping
from pathlib import Path

from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.layout import Step
from kh9pc_stereo.plotting import dem_figure, save_figure
from kh9pc_stereo.stereo import geodiff, parallel_stereo, point2dem


def run(config: PipelineConfig, pair_id: str | None = None) -> None:
    """Run stereo on each pair with the cameras of the bundle adjustment and grid its DEM.

    :param config: pipeline configuration
    :param pair_id: the only pair to process; all the stereo pairs if None
    """
    ids = config.entity_ids
    stereo_dems(
        config,
        "stereo-dem",
        [pair_id] if pair_id else config.pair_images,
        {e: config.path("bundle-adjust", "camera", entity_id=e) for e in ids},
        {e: config.path("bundle-adjust", "map_image", entity_id=e) for e in ids},
    )


def stereo_dems(
    config: PipelineConfig,
    step: Step,
    pair_ids: Iterable[str],
    cameras: Mapping[str, Path],
    map_images: Mapping[str, Path],
) -> None:
    """Run stereo on some pairs, grid their DEM and compare it with the reference DEM.

    :param config: pipeline configuration
    :param step: step whose outputs to write, "stereo-dem" or "refine-stereo-dem"
    :param pair_ids: pairs to process, among the stereo pairs
    :param cameras: path to the camera of each image, by entity id
    :param map_images: path to each image mapprojected onto the seed DEM with its camera, by entity id
    """
    overwrite, bin_dir, threads = config.overwrite, config.asp_bin_dir, config.threads
    seed_dem = config.path("init", "seed_ref_dem")

    for pair_id in pair_ids:
        forward, aft = config.pair_images[pair_id]
        stereo_dir = config.path(step, "point_cloud", pair_id=pair_id).parent
        dem = config.path(step, "dem", pair_id=pair_id)
        dem_plot = config.path(step, "dem_plot", pair_id=pair_id)

        if not skip_existing(stereo_dir, overwrite):
            with atomic_output(stereo_dir) as tmp:
                parallel_stereo(
                    map_images[forward],
                    map_images[aft],
                    cameras[forward],
                    cameras[aft],
                    seed_dem,
                    tmp,
                    config.stereo.parallel_stereo_options,
                    bin_dir,
                    threads,
                )

        if not skip_existing(dem.parent, overwrite):
            with atomic_output(dem.parent) as tmp:
                srs, options = config.crs.to_string(), config.stereo.point2dem_options
                point2dem(stereo_dir / "run-PC.tif", tmp, srs, config.dem_res, options, bin_dir, threads)
                geodiff(tmp / "run-DEM.tif", config.path("init", "masked_ref_dem"), tmp / "run", bin_dir, threads)

        if not skip_existing(dem_plot, overwrite):
            title = f"{pair_id} DEM (sub{config.sub_res})"
            with atomic_output(dem_plot) as tmp:
                save_figure(dem_figure(dem, config.path(step, "dem_diff", pair_id=pair_id), title), tmp)
