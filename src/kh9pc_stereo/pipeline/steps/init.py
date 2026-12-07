"""Step 0: stereo pairs, reference DEMs and downsampled images."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.plotting import plot_dem_on_ax, save_figure
from kh9pc_stereo.raster import downsample, mask_where
from kh9pc_stereo.reference import crop_dem_to_geometries, make_seed_dem


def run(config: PipelineConfig) -> None:
    """Select the stereo pairs, prepare the reference DEMs and downsample the images.

    :param config: pipeline configuration
    """
    overwrite = config.overwrite
    pairs_file = config.path("init", "pairs")
    ref_dem = config.path("init", "ref_dem")
    seed_dem = config.path("init", "seed_ref_dem")
    masked_dem = config.path("init", "masked_ref_dem")
    ref_dem_plot = config.path("init", "ref_dem_plot")

    if not skip_existing(pairs_file, overwrite):
        with atomic_output(pairs_file) as tmp:
            config.pairs.to_file(tmp)

    # The footprints come from approximate corner coordinates
    area = config.footprints.to_crs(config.crs).buffer(config.ref_margin)

    if not skip_existing(ref_dem, overwrite):
        with atomic_output(ref_dem) as tmp:
            crop_dem_to_geometries(config.ref_dem_file, tmp, area, config.dem_res)

    if not skip_existing(seed_dem, overwrite):
        with atomic_output(seed_dem) as tmp:
            make_seed_dem(ref_dem, tmp, area, config.seed_sigma)

    if not skip_existing(masked_dem, overwrite):
        with atomic_output(masked_dem) as tmp:
            mask_where(ref_dem, config.unstable_mask_file, tmp)

    if not skip_existing(ref_dem_plot, overwrite):
        with atomic_output(ref_dem_plot) as tmp:
            save_figure(_ref_dems_figure(ref_dem, seed_dem, masked_dem), tmp)

    for entity_id in config.entity_ids:
        image = config.path("init", "image", entity_id=entity_id)
        if not skip_existing(image, overwrite):
            with atomic_output(image) as tmp:
                downsample(config.images_dir / f"{entity_id}.tif", tmp, config.sub_res)


def _ref_dems_figure(ref_dem: Path, seed_dem: Path, masked_dem: Path) -> Figure:
    """Figure of the three reference DEMs, one above the other."""
    fig, axes = plt.subplots(3, 1, figsize=(12, 15))
    plot_dem_on_ax(axes[0], ref_dem, title="Reference DEM")
    plot_dem_on_ax(axes[1], seed_dem, title="Seed DEM: blurred, sea at 0, used for mapprojection")
    plot_dem_on_ax(axes[2], masked_dem, title="Reference DEM on stable terrain")
    return fig
