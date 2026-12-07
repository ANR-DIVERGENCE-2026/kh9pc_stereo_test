"""Diagnostic figures. The `plot_*_on_ax` functions draw on a given matplotlib axis."""

from collections.abc import Sequence
from pathlib import Path

import contextily as ctx
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from geoutils import Raster
from geoutils.stats import nmad
from matplotlib import colormaps
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from rasterio.crs import CRS
from rasterio.warp import transform
from xdem import DEM


def save_figure(fig: Figure, output_file: str | Path) -> None:
    """Save a figure and close it."""
    fig.savefig(output_file, dpi=150, bbox_inches="tight")
    plt.close(fig)


def dem_figure(dem_file: str | Path, ddem_file: str | Path, title: str, profile: bool = False) -> Figure:
    """Create the figure of a DEM: hillshaded DEM, then its difference to the reference DEM.

    :param dem_file: path to the DEM
    :param ddem_file: path to the DEM - reference DEM difference
    :param title: title of the first panel
    :param profile: if True, add a third panel with the difference along the easting
    :return: the figure
    """
    fig, axes = plt.subplots(3 if profile else 2, 1, figsize=(12, 13 if profile else 9))
    plot_dem_on_ax(axes[0], dem_file, title=title)
    plot_ddem_on_ax(axes[1], ddem_file, title="DEM - reference DEM, stable terrain")
    if profile:
        plot_ddem_profile_on_ax(axes[2], ddem_file, title="Difference along the easting")
    return fig


def orthos_figure(ortho_files: Sequence[str | Path], title: str, alpha: float = 0.7) -> Figure:
    """Create a figure of orthoimages over satellite imagery.

    :param ortho_files: paths to the 8-bit orthoimages
    :param title: title of the figure
    :param alpha: opacity of the orthoimages
    :return: the figure
    """
    fig, ax = plt.subplots(figsize=(12, 6))
    plot_orthos_on_satellite_ax(ax, list(ortho_files), title, alpha=alpha)
    return fig


def _load_quickview(raster_file: str | Path, max_size: int, crs: CRS | None = None) -> Raster:
    """Load a raster downsampled so that its largest side is at most `max_size` pixels, optionally reprojected."""
    downsample = max(1, max(Raster(raster_file).shape) / max_size)
    raster = Raster(raster_file, downsample=downsample)

    # Hillshading needs metric pixels
    if crs is None and raster.crs.is_geographic:
        crs = raster.get_metric_crs()
    if crs is not None and crs != raster.crs:
        raster = raster.reproject(crs=crs)
    return raster


def plot_dem_on_ax(
    ax: Axes,
    dem_file: str | Path,
    title: str | None = None,
    max_size: int = 1500,
    crs: CRS | None = None,
    show_stats: bool = True,
) -> None:
    """Plot a DEM with a hillshade overlay, optionally with its resolution and min/max/median in the title."""
    # Read before downsampling, to report the native resolution of the file
    native = Raster(dem_file)
    res_unit = "°" if native.crs.is_geographic else " m"
    dem = DEM(_load_quickview(dem_file, max_size, crs))
    values = dem.data.compressed()

    vmin, vmax = np.percentile(values, [2, 98])
    dem.plot(ax=ax, cmap="terrain", vmin=vmin, vmax=vmax, cbar_title="Elevation (m)")
    dem.hillshade().plot(ax=ax, cmap="gray", alpha=0.4, add_cbar=False)

    title = Path(dem_file).name if title is None else title
    if show_stats:
        title += (
            f"\nres {native.res[0]:g}{res_unit}, "
            f"min {values.min():.0f} m, max {values.max():.0f} m, median {np.median(values):.0f} m"
        )
    ax.set_title(title)


def plot_ddem_on_ax(
    ax: Axes,
    ddem_file: str | Path,
    title: str | None = None,
    max_size: int = 1500,
    crs: CRS | None = None,
    show_stats: bool = True,
) -> None:
    """Plot an elevation difference map centered on zero, optionally with its min/max/NMAD in the title."""
    ddem = _load_quickview(ddem_file, max_size, crs)
    values = ddem.data.compressed()

    # Robust bound so that a few blunders do not flatten the colors of the stable terrain
    vmax = np.percentile(np.abs(values), 95)
    ddem.plot(ax=ax, cmap="RdBu", vmin=-vmax, vmax=vmax, cbar_title="Elevation difference (m)")

    title = Path(ddem_file).name if title is None else title
    if show_stats:
        title += f"\nmin {values.min():.1f} m, max {values.max():.1f} m, NMAD {nmad(values):.2f} m"
    ax.set_title(title)


def plot_ortho_on_ax(
    ax: Axes, ortho_file: str | Path, title: str | None = None, max_size: int = 1500, crs: CRS | None = None
) -> None:
    """Plot an 8-bit grayscale orthoimage."""
    ortho = _load_quickview(ortho_file, max_size, crs)
    ortho.plot(ax=ax, cmap="gray", vmin=0, vmax=255, add_cbar=False)

    ax.set_title(Path(ortho_file).name if title is None else title)


def plot_orthos_on_satellite_ax(
    ax: Axes, ortho_files: list[str | Path], title: str, max_size: int = 1500, alpha: float = 0.7
) -> None:
    """Plot semi-transparent 8-bit grayscale orthoimages over an Esri World Imagery basemap."""
    for ortho_file in ortho_files:
        ortho = _load_quickview(ortho_file, max_size)
        ortho.plot(ax=ax, cmap="gray", vmin=0, vmax=255, add_cbar=False, alpha=alpha)

    # imshow sets the limits to the extent of the last image only, not the union of all of them
    ax.relim()
    ax.autoscale()

    # Tiles are fetched for the current axes limits, so the orthos must be plotted first;
    # images default to zorder 0, hence -1 to keep the basemap below
    ctx.add_basemap(ax, crs=ortho.crs, source=ctx.providers.Esri.WorldImagery, zorder=-1)
    ax.set_title(title)


def plot_disparity_on_ax(
    ax: Axes, disparity_file: str | Path, band: int, title: str | None = None, max_size: int = 1500
) -> None:
    """Plot one component of an ASP disparity map centered on zero, with its median/NMAD in the title."""
    with rasterio.open(disparity_file) as src:
        factor = max(1, max(src.shape) / max_size)
        # Nearest resampling (the default) never mixes valid and invalid disparities
        disparity, valid = src.read([band, 3], out_shape=(2, round(src.height / factor), round(src.width / factor)))
        left, bottom, right, top = src.bounds
    disparity = np.ma.masked_where(valid == 0, disparity)
    values = disparity.compressed()

    vmax = np.percentile(np.abs(values), 98)
    image = ax.imshow(
        disparity, cmap="RdBu", vmin=-vmax, vmax=vmax, extent=(left, right, bottom, top), interpolation="nearest"
    )
    ax.figure.colorbar(image, ax=ax, label="Disparity (pixels)", extend="both")

    title = Path(disparity_file).name if title is None else title
    ax.set_title(f"{title}\nmedian {np.median(values):.2f} px, NMAD {nmad(values):.2f} px")


def plot_gcps_on_ax(
    ax: Axes,
    gcp_file: str | Path,
    disparity_file: str | Path,
    background_file: str | Path,
    title: str | None = None,
    max_size: int = 1500,
) -> None:
    """Plot the GCP locations over an 8-bit image, colored by disparity magnitude (red where there is none)."""
    lats, lons = np.loadtxt(gcp_file, usecols=(1, 2), unpack=True, ndmin=2)

    with rasterio.open(disparity_file) as src:
        x, y = transform("EPSG:4326", src.crs, lons, lats)
        # GCPs sit at their reference position, a few pixels from where the disparity was measured;
        # the disparity is smooth enough for this to only matter for display
        dx, dy, valid = np.array(list(src.sample(zip(x, y)))).T
        crs = src.crs
    magnitude = np.where(valid > 0, np.hypot(dx, dy), np.nan)

    plot_ortho_on_ax(ax, background_file, max_size=max_size, crs=crs)
    cmap = colormaps["viridis"].with_extremes(bad="red")
    points = ax.scatter(
        x, y, c=magnitude, s=1, cmap=cmap, vmax=np.nanpercentile(magnitude, 98), plotnonfinite=True
    )
    ax.figure.colorbar(points, ax=ax, label="Disparity magnitude (pixels)", extend="max")

    title = Path(gcp_file).name if title is None else title
    ax.set_title(f"{title}\n{len(x)} GCPs")


def plot_ddem_profile_on_ax(ax: Axes, ddem_file: str | Path, title: str | None = None, bins: int = 100) -> None:
    """Plot the median and NMAD of an elevation difference map along the easting."""
    ddem = Raster(ddem_file)
    values = ddem.data
    edges = np.linspace(0, ddem.width, bins + 1).astype(int)
    eastings = ddem.bounds.left + (edges[:-1] + edges[1:]) / 2 * ddem.res[0]

    medians, spreads = np.full((2, bins), np.nan)
    for i, (start, stop) in enumerate(zip(edges[:-1], edges[1:])):
        column = values[:, start:stop].compressed()
        if column.size:
            medians[i], spreads[i] = np.median(column), nmad(column)

    ax.plot(eastings, medians, label="median")
    ax.fill_between(eastings, medians - spreads, medians + spreads, alpha=0.3, label="± NMAD")
    ax.axhline(0, color="black", linewidth=0.5)
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Elevation difference (m)")
    ax.legend()
    ax.set_title(Path(ddem_file).name if title is None else title)
