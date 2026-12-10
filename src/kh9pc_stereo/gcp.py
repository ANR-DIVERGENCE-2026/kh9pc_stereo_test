"""Ground control points: ASP GCP files, gcp_gen and dem2gcp."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from kh9pc_stereo.asp import remove_logs, run
from kh9pc_stereo.evaluation import sample_dem

# Columns of an ASP GCP file: id, lat, lon, height, their three sigmas, then for each image
# its path, pixel x, pixel y and their two sigmas


def read_gcp(gcp_file: str | Path) -> list[list[str]]:
    """Read the rows of an ASP GCP file, as lists of strings."""
    return [line.split() for line in open(gcp_file) if line.strip() and not line.startswith("#")]


def write_gcp(gcp_file: str | Path, rows: Sequence[Sequence[str]]) -> None:
    """Write rows to an ASP GCP file."""
    Path(gcp_file).write_text("".join(" ".join(row) + "\n" for row in rows))


def merge_gcp_files(
    gcp_files: Sequence[str | Path], output_file: str | Path, sigma: float, first_id: int = 0
) -> None:
    """Concatenate GCP files, renumbering the GCPs and setting the same ground sigma to all.

    :param gcp_files: paths to the input GCP files
    :param output_file: path to the output GCP file
    :param sigma: sigma of the latitude, longitude and height of every GCP, in metres
    :param first_id: id of the first GCP, the others following
    """
    rows = [row for gcp_file in gcp_files for row in read_gcp(gcp_file)]
    write_gcp(output_file, [[str(first_id + i), *row[1:4], *[str(sigma)] * 3, *row[7:]] for i, row in enumerate(rows)])


def remove_unstable_gcps(gcp_file: str | Path, unstable_mask_file: str | Path, output_file: str | Path) -> None:
    """Copy a GCP file without the GCPs on unstable terrain or at height 0, the sea of the reference DEM.

    :param gcp_file: path to the input GCP file
    :param unstable_mask_file: path to the raster that is non-zero on unstable terrain
    :param output_file: path to the output GCP file
    """
    rows = read_gcp(gcp_file)
    lat, lon, height = np.array([row[1:4] for row in rows], dtype=float).reshape(-1, 3).T
    # Outside the mask, terrain counts as stable
    unstable = sample_dem(unstable_mask_file, lon, lat).filled(0) != 0
    write_gcp(output_file, [row for row, drop in zip(rows, unstable | (height == 0)) if not drop])


def covered_tenths(rows: Sequence[Sequence[str]], width: int, min_points: int = 20) -> int:
    """Number of tenths of the image width holding at least `min_points` GCPs, from rows of a one-image GCP file."""
    counts, _ = np.histogram([float(row[8]) for row in rows], bins=10, range=(0, width))
    return int((counts >= min_points).sum())


def gcp_gen(
    camera_image: str | Path,
    ortho_image: str | Path,
    mapproj_image: str | Path,
    dem_file: str | Path,
    output_dir: str | Path,
    options: Sequence[str] = (),
    bin_dir: str | Path | None = None,
    threads: int = 0,
) -> None:
    """Find GCPs for an image by matching its mapprojected version to an orthoimage, writing output_dir/run.gcp.

    :param camera_image: path to the raw image the GCPs refer to
    :param ortho_image: path to the orthoimage giving the GCP positions
    :param mapproj_image: path to the image mapprojected with its camera; its tags name the camera and the DEM
    :param dem_file: path to the DEM giving the GCP heights
    :param output_dir: path to the output directory, which also holds the intermediate files
    :param options: other gcp_gen options, such as the interest point detector
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    :param threads: threads of the tool; 0 for the ASP default, every core of the machine
    """
    prefix = Path(output_dir) / "run"
    prefix.parent.mkdir(parents=True, exist_ok=True)
    run(
        "gcp_gen",
        [
            "--camera-image", camera_image,
            "--ortho-image", ortho_image,
            "--mapproj-image", mapproj_image,
            "--dem", dem_file,
            *options,
            "--threads", threads,
            "--output-prefix", prefix,
            "-o", f"{prefix}.gcp",
        ],
        bin_dir,
    )
    remove_logs(prefix)


def dem2gcp(
    dem_file: str | Path,
    ref_dem_file: str | Path,
    disparity_file: str | Path,
    left_image: str | Path,
    right_image: str | Path,
    left_camera: str | Path,
    right_camera: str | Path,
    match_file: str | Path,
    output_file: str | Path,
    options: Sequence[str] = (),
    bin_dir: str | Path | None = None,
    threads: int = 0,
) -> None:
    """Create GCPs tying the dense stereo matches of a pair to a reference DEM, from the DEM to reference disparity.

    :param dem_file: path to the stereo DEM
    :param ref_dem_file: path to the reference DEM on the grid of the DEM, nodata where it should not be used
    :param disparity_file: path to the disparity from the DEM hillshade to the reference DEM hillshade
    :param left_image: path to the left raw image
    :param right_image: path to the right raw image
    :param left_camera: path to the left camera used for stereo
    :param right_camera: path to the right camera used for stereo
    :param match_file: path to the dense matches between the raw images
    :param output_file: path to the output GCP file
    :param options: other dem2gcp options
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    :param threads: threads of the tool; 0 for the ASP default, every core of the machine
    """
    run(
        "dem2gcp",
        [
            "--warped-dem", dem_file,
            "--ref-dem", ref_dem_file,
            "--warped-to-ref-disparity", disparity_file,
            "--left-image", left_image,
            "--right-image", right_image,
            "--left-camera", left_camera,
            "--right-camera", right_camera,
            "--match-file", match_file,
            *options,
            "--threads", threads,
            "--output-gcp", output_file,
        ],
        bin_dir,
    )
    remove_logs(output_file)
