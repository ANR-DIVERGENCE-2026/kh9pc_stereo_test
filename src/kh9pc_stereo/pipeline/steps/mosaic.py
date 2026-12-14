"""Step 5: mosaic of the pair DEMs of step 4."""

import pandas as pd

from kh9pc_stereo.evaluation import dem_report
from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.layout import Step
from kh9pc_stereo.plotting import dem_figure, save_figure
from kh9pc_stereo.stereo import dem_mosaic, geodiff


def run(config: PipelineConfig) -> None:
    """Mosaic the pair DEMs of step 4 and compare all the DEMs with the reference DEM.

    :param config: pipeline configuration
    """
    mosaic(config, "mosaic", "stereo-dem")


def mosaic(config: PipelineConfig, step: Step, stereo_step: Step) -> None:
    """Mosaic the pair DEMs of a stereo step, then compare them and the mosaic with the reference DEM.

    :param config: pipeline configuration
    :param step: step whose outputs to write, "mosaic" or "refine-mosaic"
    :param stereo_step: step whose pair DEMs to mosaic, "stereo-dem" or "refine-stereo-dem"
    """
    overwrite, bin_dir, threads = config.overwrite, config.asp_bin_dir, config.threads
    masked_dem = config.path("init", "masked_ref_dem")
    pair_dems = {pair_id: config.path(stereo_step, "dem", pair_id=pair_id) for pair_id in config.pair_images}
    dem = config.path(step, "dem")
    dem_plot = config.path(step, "dem_plot")
    dem_stats = config.path(step, "dem_stats")

    if not skip_existing(dem.parent, overwrite):
        with atomic_output(dem.parent) as tmp:
            tmp.mkdir()
            dem_mosaic(list(pair_dems.values()), tmp / "run-DEM.tif", bin_dir, threads)
            geodiff(tmp / "run-DEM.tif", masked_dem, tmp / "run", bin_dir, threads)

    if not skip_existing(dem_plot, overwrite):
        title = f"DEM mosaic (sub{config.sub_res})"
        with atomic_output(dem_plot) as tmp:
            save_figure(dem_figure(dem, config.path(step, "dem_diff"), title, profile=True), tmp)

    if not skip_existing(dem_stats, overwrite):
        stats = pd.concat([
            dem_report(pair_dems, masked_dem, config.stereo_area),
            dem_report({"mosaic": dem}, masked_dem, config.stereo_area),
        ])
        with atomic_output(dem_stats) as tmp:
            stats.to_csv(tmp)
