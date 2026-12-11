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

from kh9pc_stereo.bundle import read_gcp_report, read_pointmap
from kh9pc_stereo.evaluation import sample_dem
from kh9pc_stereo.matches import ip_positions, read_match_file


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


def bundle_adjust_figure(ba_prefix: str | Path, ref_dem_file: str | Path, crs: CRS, title: str) -> Figure:
    """Create the figure of the final residuals of a bundle adjustment, mapped point by point.

    Panels: reprojection error of the tie points, reprojection error of the GCPs against their input position,
    and height of the tie points minus the reference DEM.

    :param ba_prefix: output prefix of bundle_adjust
    :param ref_dem_file: path to the reference DEM, nodata where it should not be compared
    :param crs: projection of the maps
    :param title: title of the figure
    :return: the figure
    """
    points = read_pointmap(f"{ba_prefix}-final_residuals_pointmap.csv")
    ties = points[points["kind"] != "GCP"]
    gcps = read_gcp_report(f"{ba_prefix}-gcp-report.csv")
    heights = sample_dem(ref_dem_file, ties["lon"], ties["lat"])

    fig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True, sharey=True, layout="constrained")
    x, y = transform("EPSG:4326", crs, ties["lon"], ties["lat"])
    plot_points_on_ax(axes[0], x, y, ties["residual_px"], "Reprojection error (pixels)", "Tie points, reprojection error (pixels)")
    plot_points_on_ax(
        axes[2], x, y, ties["height"].to_numpy() - heights, "Height difference (m)", "Tie points - reference DEM on stable terrain (m)",
        diverging=True,
    )
    x, y = transform("EPSG:4326", crs, gcps["lon"], gcps["lat"])
    plot_points_on_ax(
        axes[1], x, y, gcps["reproj_input_px"], "Reprojection error (pixels)",
        "GCPs, reprojection error to their input position (pixels)",
    )
    fig.suptitle(title)
    return fig


def matches_figure(
    map_match_file: str | Path,
    raw_match_file: str | Path,
    filtered_match_file: str | Path,
    left_map: str | Path,
    right_map: str | Path,
    title: str,
) -> Figure:
    """Create a map of the matches of an image pair, kept or removed by `matches.filter_matches_on_ground`.

    :param map_match_file: path to the matches between the mapprojected images
    :param raw_match_file: path to the same matches between the raw images
    :param filtered_match_file: path to the filtered raw matches
    :param left_map: path to the mapprojected left image
    :param right_map: path to the mapprojected right image
    :param title: title of the figure
    :return: the figure
    """
    # The filter copies the raw records it keeps byte for byte, and keeps the order of the mapprojected ones
    kept_records = set(read_match_file(filtered_match_file)[0])
    keep = np.array([record in kept_records for record in read_match_file(raw_match_file)[0]], dtype=bool)
    with rasterio.open(left_map) as src:
        x, y = src.transform * ip_positions(read_match_file(map_match_file)[0]).T

    fig, ax = plt.subplots(figsize=(12, 6))
    plot_orthos_on_satellite_ax(ax, [left_map, right_map], title)
    ax.scatter(x[keep], y[keep], s=2, color="C0", label=f"kept ({keep.sum()})")
    ax.scatter(x[~keep], y[~keep], s=2, color="C1", label=f"removed ({(~keep).sum()})")
    ax.legend(markerscale=4)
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


def plot_points_on_ax(
    ax: Axes,
    x: np.ndarray,
    y: np.ndarray,
    values: np.ndarray,
    label: str,
    title: str,
    diverging: bool = False,
) -> None:
    """Plot points colored by a value, with its median and NMAD (diverging) or 95th percentile in the title.

    Non-finite values are not drawn; a diverging scale is centered on zero.
    """
    values = np.ma.masked_invalid(values).filled(np.nan)
    valid = np.isfinite(values)
    # Largest values on top, so that a few outliers are not hidden under the bulk of the points
    order = np.argsort(np.abs(values[valid]))
    x, y, values = np.asarray(x)[valid][order], np.asarray(y)[valid][order], values[valid][order]

    if diverging:
        vmax = np.percentile(np.abs(values), 95)
        points = ax.scatter(x, y, c=values, s=1, cmap="RdBu", vmin=-vmax, vmax=vmax)
        title += f"\n{values.size} points, median {np.median(values):.2f}, NMAD {nmad(values):.2f}"
    else:
        points = ax.scatter(x, y, c=values, s=1, cmap="viridis", vmin=0, vmax=np.percentile(values, 95))
        title += f"\n{values.size} points, median {np.median(values):.2f}, 95th percentile {np.percentile(values, 95):.2f}"
    ax.figure.colorbar(points, ax=ax, label=label, extend="both" if diverging else "max")
    ax.set_aspect("equal")
    ax.set_title(title)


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
