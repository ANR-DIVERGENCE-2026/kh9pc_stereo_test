"""Step 0: overlapping image pairs, reference DEMs, orthoimage and downsampled images."""

from pathlib import Path

import matplotlib.pyplot as plt
import geopandas as gpd
import rasterio
from matplotlib.figure import Figure
from rasterio.warp import transform_bounds
from shapely.geometry import box

from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.plotting import plot_dem_on_ax, plot_ortho_on_ax, save_figure
from kh9pc_stereo.raster import downsample, mask_where, warp_to_bounds
from kh9pc_stereo.reference import crop_dem_to_geometries, make_seed_dem


def run(config: PipelineConfig) -> None:
    """List the overlapping image pairs, prepare the reference DEMs and the orthoimage, and downsample the images.

    The orthoimage is averaged to the UTM zone of the footprints and the GCP resolution.

    :param config: pipeline configuration
    """
    overwrite = config.overwrite
    pairs_file = config.path("init", "pairs")
    ref_dem = config.path("init", "ref_dem")
    seed_dem = config.path("init", "seed_ref_dem")
    masked_dem = config.path("init", "masked_ref_dem")
    ref_dem_plot = config.path("init", "ref_dem_plot")
    ortho = config.path("init", "ortho")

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

    if not skip_existing(ortho, overwrite):
        _check_ortho_coverage(config)
        with atomic_output(ortho) as tmp:
            warp_to_bounds(config.ortho_file, tmp, config.crs.to_string(), config.ortho_bounds, config.gcp_res)

    ortho_plot = config.path("init", "ortho_plot")
    if not skip_existing(ortho_plot, overwrite):
        with atomic_output(ortho_plot) as tmp:
            save_figure(_ortho_figure(ortho, config.footprints.to_crs(config.crs)), tmp)

    for entity_id in config.entity_ids:
        image = config.path("init", "image", entity_id=entity_id)
        if not skip_existing(image, overwrite):
            with atomic_output(image) as tmp:
                downsample(config.images_dir / f"{entity_id}.tif", tmp, config.sub_res)


def _check_ortho_coverage(config: PipelineConfig) -> None:
    """Raise a ValueError naming the images whose footprint the extent of the orthoimage does not cover."""
    with rasterio.open(config.ortho_file) as src:
        extent = box(*transform_bounds(src.crs, config.crs, *src.bounds))
    footprints = config.footprints.to_crs(config.crs)
    outside = footprints.index[~footprints.within(extent)]
    if len(outside):
        raise ValueError(f"{config.ortho_file} does not cover the footprints of {', '.join(outside)}")


def _ref_dems_figure(ref_dem: Path, seed_dem: Path, masked_dem: Path) -> Figure:
    """Figure of the three reference DEMs, one above the other."""
    fig, axes = plt.subplots(3, 1, figsize=(12, 15))
    plot_dem_on_ax(axes[0], ref_dem, title="Reference DEM")
    plot_dem_on_ax(axes[1], seed_dem, title="Seed DEM: blurred, sea at 0, used for mapprojection")
    plot_dem_on_ax(axes[2], masked_dem, title="Reference DEM on stable terrain")
    return fig


def _ortho_figure(ortho: Path, footprints: gpd.GeoDataFrame) -> Figure:
    """Figure of the orthoimage with the footprints of the images."""
    fig, ax = plt.subplots(figsize=(12, 8))
    plot_ortho_on_ax(ax, ortho, title="Orthoimage used for the GCPs, with the footprints of the images")
    footprints.boundary.plot(ax=ax, color="C1", linewidth=1)
    for entity_id, footprint in footprints.geometry.items():
        ax.annotate(entity_id, footprint.centroid.coords[0], ha="center", color="C1", fontsize=7)
    return fig
