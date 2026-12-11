"""Accuracy measures of cameras and DEMs against a reference DEM."""

import itertools
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import rowcol
from shapely.geometry.base import BaseGeometry

from kh9pc_stereo.bundle import bundle_adjust, link_matches, read_camera_offsets, read_pointmap, read_residual_stats
from kh9pc_stereo.camera import scan_parameters
from kh9pc_stereo.raster import read_on_grid
from kh9pc_stereo.scenes import camera_letter


def nmad(values: np.ndarray) -> float:
    """Normalized median absolute deviation."""
    return float(1.4826 * np.median(np.abs(values - np.median(values))))


def difference_stats(differences: np.ndarray) -> dict[str, float]:
    """Count, median, NMAD and 95th percentile of the absolute value of elevation differences.

    Masked and non-finite values are ignored.
    """
    values = np.ma.masked_invalid(differences).compressed()
    if not values.size:
        return {"n": 0}
    return {
        "n": values.size,
        "median": float(np.median(values)),
        "nmad": nmad(values),
        "p95": float(np.percentile(np.abs(values), 95)),
    }


def sample_dem(dem_file: str | Path, lon: Sequence[float], lat: Sequence[float]) -> np.ma.MaskedArray:
    """Heights of a DEM at geographic points (nearest pixel), masked outside the DEM and on nodata."""
    with rasterio.open(dem_file) as src:
        dem = src.read(1, masked=True)
        x, y = Transformer.from_crs(4326, src.crs, always_xy=True).transform(lon, lat)
        rows, cols = map(np.asarray, rowcol(src.transform, x, y))
    inside = (rows >= 0) & (rows < dem.shape[0]) & (cols >= 0) & (cols < dem.shape[1])
    heights = np.ma.masked_all(len(rows))
    heights[inside] = dem[rows[inside], cols[inside]]
    return heights


def quick_measure(
    image_files: Sequence[str | Path],
    camera_files: Sequence[str | Path],
    match_file: str | Path,
    ref_dem_file: str | Path,
    output_dir: str | Path,
    bin_dir: str | Path | None = None,
    threads: int = 0,
) -> dict[str, float]:
    """Triangulate the matches of an image pair with fixed cameras and compare their heights with a reference DEM.

    Much faster than stereo, so it suits comparing many camera solutions on the same points.

    :param image_files: paths to the left and right images
    :param camera_files: paths to their cameras, in the same order
    :param match_file: path to the matches between the two images
    :param ref_dem_file: path to the reference DEM, nodata where it should not be compared
    :param output_dir: path to the working directory
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    :param threads: threads of the tool; 0 for the ASP default, every core of the machine
    :return: the `difference_stats` of the heights (m) and the median reprojection error "residual_px"
    """
    output_dir = Path(output_dir)
    link_prefix = output_dir / "matches/run"
    link_matches(link_prefix, {(image_files[0], image_files[1]): match_file})
    bundle_adjust(
        image_files,
        camera_files,
        output_dir,
        options=[
            "--inline-adjustments",
            "--match-files-prefix", link_prefix,
            "--max-pairwise-matches", "40000",
            # Only the triangulation written in the initial residual report is used: no optimization, no filtering
            "--num-iterations", "0",
            "--num-passes", "1",
            "--min-triangulation-angle", "0.0001",
            "--remove-outliers-params", "75 3 100000 100000",
        ],
        bin_dir=bin_dir,
        threads=threads,
    )
    points = read_pointmap(output_dir / "run-initial_residuals_pointmap.csv")
    heights = sample_dem(ref_dem_file, points["lon"], points["lat"])
    return difference_stats(points["height"].to_numpy() - heights) | {"residual_px": float(points["residual_px"].median())}


def camera_summary(ba_prefix: str | Path, cameras: Mapping[str, str | Path]) -> pd.DataFrame:
    """Summarize a bundle adjustment per image, to spot the images where it failed.

    :param ba_prefix: output prefix of bundle_adjust
    :param cameras: path to the adjusted camera of each image, by image file stem
    :return: one row per image: median reprojection error (px), horizontal and vertical camera displacement (m),
        velocity norm and motion compensation factor
    """
    residuals = read_residual_stats(f"{ba_prefix}-final_residuals_stats.txt")[["median_px"]]
    offsets = read_camera_offsets(f"{ba_prefix}-camera_offsets.txt")
    scan = pd.DataFrame(
        [scan_parameters(camera) for camera in cameras.values()], index=list(cameras), columns=["velocity", "mcf"]
    )
    return residuals.join(offsets).join(scan)


def check_cameras(
    summary: pd.DataFrame,
    velocity_range: tuple[float, float],
    mcf_range: tuple[float, float],
    max_median_px: float = 1,
    max_velocity_spread: float = 0.2,
) -> pd.Series:
    """Check a bundle adjustment without reference data, to catch the images that ran away.

    :param summary: output of `camera_summary`, indexed by entity id
    :param velocity_range: plausible velocity norm (m/s)
    :param mcf_range: plausible absolute motion compensation factor; it is negative for forward images
    :param max_median_px: largest acceptable median reprojection error (px)
    :param max_velocity_spread: largest relative departure of a velocity from the median of all images
    :return: per image, the names of the failed checks separated by spaces, empty if none failed
    """
    sign = np.where(summary.index.map(camera_letter) == "F", -1, 1)
    spread = (summary["velocity"] / summary["velocity"].median() - 1).abs()
    failed = pd.DataFrame({
        "residual": summary["median_px"] > max_median_px,
        "velocity": ~summary["velocity"].between(*velocity_range) | (spread > max_velocity_spread),
        "mcf": ~(sign * summary["mcf"]).between(*mcf_range),
    })
    return failed.apply(lambda row: " ".join(row.index[row]), axis=1)


def dem_report(
    dem_files: Mapping[str, str | Path], ref_dem_file: str | Path, area: BaseGeometry | None = None
) -> pd.DataFrame:
    """Compare DEMs with a reference DEM, and overlapping DEMs with each other, on the grid of the reference.

    Only pixels where the reference is valid count, so a reference masked on unstable terrain restricts the
    comparison to stable terrain.

    :param dem_files: paths to the DEMs, by name
    :param ref_dem_file: path to the reference DEM
    :param area: area in the CRS of the reference; if given, the share of it each DEM covers is added
    :return: one row per DEM ("name") and per pair of overlapping DEMs ("a - b"), with their `difference_stats`
    """
    with rasterio.open(ref_dem_file) as src:
        ref = src.read(1, masked=True).astype("float64")
        transform = src.transform
    dems = {name: read_on_grid(dem_file, ref_dem_file) for name, dem_file in dem_files.items()}

    rows = {name: difference_stats(dem - ref) for name, dem in dems.items()}
    if area is not None:
        inside = geometry_mask([area], out_shape=ref.shape, transform=transform, invert=True)
        for name, dem in dems.items():
            rows[name]["coverage_percent"] = 100 * (~np.ma.getmaskarray(dem) & inside).sum() / inside.sum()

    for a, b in itertools.combinations(dems, 2):
        difference = dems[a] - dems[b]
        difference.mask = np.ma.getmaskarray(difference) | np.ma.getmaskarray(ref)
        # Below this, the DEMs only touch at their edges
        if difference.count() >= 50:
            rows[f"{a} - {b}"] = difference_stats(difference)
    return pd.DataFrame.from_dict(rows, orient="index")
