"""OpticalBar cameras of the KH-9 panoramic camera."""

from pathlib import Path

import numpy as np
import rasterio

from kh9pc_stereo.asp import remove_logs, run


def write_sample_tsai(output_file: str | Path, sub_res: int) -> None:
    """Write the ASP sample KH-9 PC OpticalBar camera, scaled to 1/`sub_res` resolution."""
    # Full-resolution values of the ASP sample_sub16.tsai (21599 x 1363 at 1/16, 7 µm scan pitch).
    # cam_gen later overwrites image_size and image_center with each image's real size.
    width, height = round(345584 / sub_res), round(21808 / sub_res)
    Path(output_file).write_text(
        f"""VERSION_4
OPTICAL_BAR
image_size = {width} {height}
image_center = {width / 2} {height / 2}
pitch = {7e-6 * sub_res:g}
f = 1.52
scan_time = 1
forward_tilt = 0
iC = 0 0 0
iR = 1 0 0 0 1 0 0 0 1
speed = 0
mean_earth_radius = 6371000
mean_surface_elevation = 0
motion_compensation_factor = 0
scan_dir = right
velocity = 0 0 0
""",
        encoding="utf-8",
    )


def cam_gen(
    image_file: str | Path,
    sample_tsai: str | Path,
    dem_file: str | Path,
    output_file: str | Path,
    bin_dir: str | Path | None = None,
    threads: int = 0,
) -> None:
    """Fit an OpticalBar camera to an image from the corner coordinates embedded in it.

    :param image_file: path to the image, whose GCPs are its corners in lon/lat
    :param sample_tsai: path to the sample camera giving the intrinsics
    :param dem_file: path to the DEM giving the corner heights
    :param output_file: path to the output camera
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    :param threads: threads of the tool; 0 for the ASP default, every core of the machine
    """
    # The embedded corner GCPs are lon/lat in raw image traversal order (TL, TR, BR, BL),
    # which is what --lon-lat-values expects; this also handles the 180° forward/aft rotation
    with rasterio.open(image_file) as src:
        lon_lat = " ".join(f"{gcp.x} {gcp.y}" for gcp in src.gcps[0])

    run(
        "cam_gen",
        [
            image_file,
            "--camera-type", "opticalbar",
            "--sample-file", sample_tsai,
            "--lon-lat-values", lon_lat,
            "--reference-dem", dem_file,
            "--refine-camera",
            "--threads", threads,
            "-o", output_file,
        ],
        bin_dir,
    )
    remove_logs(output_file)


def read_tsai(tsai_file: str | Path) -> dict[str, str]:
    """Read the "key = value" lines of a .tsai camera file."""
    return dict(line.strip().split(" = ", 1) for line in open(tsai_file) if " = " in line)


def scan_parameters(tsai_file: str | Path) -> tuple[float, float]:
    """Norm of the velocity and motion compensation factor of an OpticalBar camera."""
    tsai = read_tsai(tsai_file)
    velocity = np.array(tsai["velocity"].split(), float)
    return float(np.linalg.norm(velocity)), float(tsai["motion_compensation_factor"])
