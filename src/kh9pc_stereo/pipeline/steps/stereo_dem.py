"""Step 4: stereo DEM of each pair and their mosaic."""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from kh9pc_stereo.evaluation import dem_report
from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.layout import Step
from kh9pc_stereo.plotting import dem_figure, save_figure
from kh9pc_stereo.stereo import dem_mosaic, geodiff, parallel_stereo, point2dem


def run(config: PipelineConfig) -> None:
    """Run stereo on each pair with the cameras of the bundle adjustment, then mosaic the DEMs.

    :param config: pipeline configuration
    """
    ids = config.entity_ids
    stereo_and_mosaic(
        config,
        "stereo-dem",
        {e: config.path("bundle-adjust", "camera", entity_id=e) for e in ids},
        {e: config.path("bundle-adjust", "map_image", entity_id=e) for e in ids},
    )


def stereo_and_mosaic(
    config: PipelineConfig, step: Step, cameras: Mapping[str, Path], map_images: Mapping[str, Path]
) -> None:
    """Run stereo on each pair and grid its DEM, then mosaic the DEMs and compare them with the reference DEM.

    :param config: pipeline configuration
    :param step: step whose outputs to write, "stereo-dem" or "refine"
    :param cameras: path to the camera of each image, by entity id
    :param map_images: path to each image mapprojected onto the seed DEM with its camera, by entity id
    """
    overwrite, bin_dir, threads = config.overwrite, config.asp_bin_dir, config.threads
    seed_dem = config.path("init", "seed_ref_dem")
    masked_dem = config.path("init", "masked_ref_dem")

    dems = {}
    for pair_id, (forward, aft) in config.pair_images.items():
        stereo_dir = config.path(step, "point_cloud", pair_id=pair_id).parent
        dems[pair_id] = config.path(step, "dem", pair_id=pair_id)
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

        if not skip_existing(dems[pair_id].parent, overwrite):
            with atomic_output(dems[pair_id].parent) as tmp:
                _grid_dem(config, stereo_dir / "run-PC.tif", tmp)

        if not skip_existing(dem_plot, overwrite):
            title = f"{pair_id} DEM (sub{config.sub_res})"
            with atomic_output(dem_plot) as tmp:
                save_figure(dem_figure(dems[pair_id], config.path(step, "dem_diff", pair_id=pair_id), title), tmp)

    mosaic = config.path(step, "mosaic")
    mosaic_plot = config.path(step, "mosaic_plot")
    dem_stats = config.path(step, "dem_stats")

    if not skip_existing(mosaic.parent, overwrite):
        with atomic_output(mosaic.parent) as tmp:
            _mosaic(config, list(dems.values()), tmp)

    if not skip_existing(mosaic_plot, overwrite):
        title = f"DEM mosaic (sub{config.sub_res})"
        with atomic_output(mosaic_plot) as tmp:
            save_figure(dem_figure(mosaic, config.path(step, "mosaic_diff"), title, profile=True), tmp)

    if not skip_existing(dem_stats, overwrite):
        stats = pd.concat([
            dem_report(dems, masked_dem, config.stereo_area),
            dem_report({"mosaic": mosaic}, masked_dem, config.stereo_area),
        ])
        with atomic_output(dem_stats) as tmp:
            stats.to_csv(tmp)


def _grid_dem(config: PipelineConfig, point_cloud: Path, output_dir: Path) -> None:
    """Grid a point cloud into output_dir/run-DEM.tif, and its difference to the stable terrain reference."""
    bin_dir, threads = config.asp_bin_dir, config.threads
    srs, options = config.crs.to_string(), config.stereo.point2dem_options
    point2dem(point_cloud, output_dir, srs, config.dem_res, options, bin_dir, threads)
    geodiff(output_dir / "run-DEM.tif", config.path("init", "masked_ref_dem"), output_dir / "run", bin_dir, threads)


def _mosaic(config: PipelineConfig, dem_files: list[Path], output_dir: Path) -> None:
    """Mosaic DEMs into output_dir/run-DEM.tif, and its difference to the stable terrain reference."""
    output_dir.mkdir(parents=True)
    bin_dir, threads = config.asp_bin_dir, config.threads
    dem_mosaic(dem_files, output_dir / "run-DEM.tif", bin_dir, threads)
    geodiff(output_dir / "run-DEM.tif", config.path("init", "masked_ref_dem"), output_dir / "run", bin_dir, threads)
