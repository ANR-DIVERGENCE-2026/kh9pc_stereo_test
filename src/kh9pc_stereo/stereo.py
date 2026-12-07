"""Mapprojection, stereo correlation and DEM generation."""

from collections.abc import Sequence
from pathlib import Path

from kh9pc_stereo.asp import remove_logs, run


def mapproject(
    image_file: str | Path,
    camera_file: str | Path,
    dem_file: str | Path,
    res: float,
    output_file: str | Path,
    bin_dir: str | Path | None = None,
) -> None:
    """Mapproject an image onto a DEM with its camera.

    :param image_file: path to the raw image
    :param camera_file: path to its camera
    :param dem_file: path to the DEM, whose projection the output takes
    :param res: output resolution, in units of the DEM projection
    :param output_file: path to the mapprojected image
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    """
    run("mapproject", ["--tr", res, dem_file, image_file, camera_file, output_file], bin_dir)
    remove_logs(output_file)


def parallel_stereo(
    left_map: str | Path,
    right_map: str | Path,
    left_camera: str | Path,
    right_camera: str | Path,
    map_dem: str | Path,
    output_dir: str | Path,
    options: Sequence[str] = (),
    bin_dir: str | Path | None = None,
) -> None:
    """Correlate and triangulate a mapprojected stereo pair, writing everything under output_dir/run.

    :param left_map: path to the mapprojected left image
    :param right_map: path to the mapprojected right image
    :param left_camera: path to the camera used to mapproject the left image
    :param right_camera: path to the camera used to mapproject the right image
    :param map_dem: path to the DEM used to mapproject both images
    :param output_dir: path to the output directory
    :param options: other parallel_stereo options
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    """
    prefix = Path(output_dir) / "run"
    run("parallel_stereo", [*options, left_map, right_map, left_camera, right_camera, prefix, map_dem], bin_dir)
    remove_logs(prefix)


def correlate(
    left_image: str | Path,
    right_image: str | Path,
    output_dir: str | Path,
    options: Sequence[str] = (),
    bin_dir: str | Path | None = None,
) -> None:
    """Compute the disparity between two images on the same grid, writing output_dir/run-F.tif.

    :param left_image: path to the image to measure the distortion of
    :param right_image: path to the image of reference
    :param output_dir: path to the output directory
    :param options: other parallel_stereo options
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    """
    prefix = Path(output_dir) / "run"
    run("parallel_stereo", ["--correlator-mode", *options, left_image, right_image, prefix], bin_dir)
    remove_logs(prefix)


def point2dem(
    point_cloud: str | Path,
    output_dir: str | Path,
    srs: str,
    res: float,
    options: Sequence[str] = (),
    bin_dir: str | Path | None = None,
) -> None:
    """Grid a point cloud into output_dir/run-DEM.tif.

    :param point_cloud: path to the point cloud from parallel_stereo
    :param output_dir: path to the output directory
    :param srs: projection of the DEM
    :param res: resolution of the DEM, in units of `srs`
    :param options: other point2dem options
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    """
    prefix = Path(output_dir) / "run"
    run("point2dem", ["--t_srs", srs, "--tr", res, *options, "-o", prefix, point_cloud], bin_dir)
    remove_logs(prefix)


def geodiff(
    dem_file: str | Path, ref_dem_file: str | Path, output_prefix: str | Path, bin_dir: str | Path | None = None
) -> None:
    """Subtract a reference DEM from a DEM, writing <output_prefix>-diff.tif.

    :param dem_file: path to the DEM
    :param ref_dem_file: path to the DEM to subtract, nodata where it should not be compared
    :param output_prefix: prefix of the output
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    """
    run("geodiff", [dem_file, ref_dem_file, "-o", output_prefix], bin_dir)
    remove_logs(output_prefix)
    remove_logs(f"{output_prefix}-diff")


def dem_mosaic(dem_files: Sequence[str | Path], output_file: str | Path, bin_dir: str | Path | None = None) -> None:
    """Blend DEMs into one mosaic.

    :param dem_files: paths to the DEMs
    :param output_file: path to the mosaic
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    """
    run("dem_mosaic", [*dem_files, "-o", output_file], bin_dir)
    remove_logs(output_file)
