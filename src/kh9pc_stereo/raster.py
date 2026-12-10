"""Generic raster operations on images and DEMs."""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window, from_bounds
from scipy.ndimage import uniform_filter

from kh9pc_stereo.shell import run_command


def downsample(image_file: str | Path, output_file: str | Path, factor: int) -> None:
    """Downsample an image by an integer factor, averaging the pixels."""
    size = f"{100 / factor}%"
    run_command(["gdal_translate", "-outsize", size, size, "-r", "average", image_file, output_file])


def warp_to_bounds(
    raster_file: str | Path, output_file: str | Path, crs: str, bounds: tuple[float, float, float, float], res: float
) -> None:
    """Resample a raster, averaging its pixels, onto a grid of `res` aligned on its multiples over `bounds` in `crs`."""
    run_command(
        [
            "gdalwarp",
            "-t_srs", crs,
            "-te", *bounds,
            "-tr", res, res,
            "-tap",
            "-r", "average",
            "-co", "TILED=YES",
            "-co", "COMPRESS=DEFLATE",
            raster_file,
            output_file,
        ]
    )


def warp_to_grid(raster_file: str | Path, grid_file: str | Path, output_file: str | Path) -> None:
    """Resample a raster, with cubic interpolation, onto the grid (projection, extent and size) of another one."""
    with rasterio.open(grid_file) as grid:
        run_command(
            [
                "gdalwarp",
                "-r", "cubic",
                "-t_srs", grid.crs.to_string(),
                "-te", *grid.bounds,
                "-ts", grid.width, grid.height,
                raster_file,
                output_file,
            ]
        )


def read_on_grid(raster_file: str | Path, grid_file: str | Path) -> np.ma.MaskedArray:
    """Read the first band of a raster, bilinearly resampled onto the grid of another one, as float64."""
    with rasterio.open(grid_file) as grid, rasterio.open(raster_file) as src:
        with WarpedVRT(
            src,
            crs=grid.crs,
            transform=grid.transform,
            width=grid.width,
            height=grid.height,
            resampling=Resampling.bilinear,
        ) as vrt:
            return vrt.read(1, masked=True).astype("float64")


def hillshade(dem_file: str | Path, output_file: str | Path) -> None:
    """Compute the multidirectional hillshade of a DEM."""
    run_command(["gdaldem", "hillshade", "-multidirectional", "-compute_edges", dem_file, output_file])


def mask_where(raster_file: str | Path, mask_file: str | Path, output_file: str | Path) -> None:
    """Set to nodata the pixels of a raster where a mask, resampled onto its grid, is non-zero."""
    with rasterio.open(raster_file) as src, rasterio.open(mask_file) as mask_src:
        with WarpedVRT(
            mask_src,
            crs=src.crs,
            transform=src.transform,
            width=src.width,
            height=src.height,
            resampling=Resampling.nearest,
        ) as vrt:
            masked = vrt.read(1).astype(bool)

        data = src.read(1)
        data[masked] = src.nodata

        with rasterio.open(output_file, "w", **src.profile) as dst:
            dst.write(data, 1)


def equalize_local_contrast(
    image_file: str | Path,
    output_file: str | Path,
    bounds: tuple[float, float, float, float] | None = None,
    size: int = 101,
) -> None:
    """Stretch an image to 8 bits around its local mean and standard deviation, keeping its tags.

    :param image_file: path to the input image; nodata and values <= 0 are invalid
    :param output_file: path to the output 8-bit image, with 0 as nodata
    :param bounds: extent (left, bottom, right, top) to crop to, in the image CRS; the whole image if None
    :param size: side of the moving window, in pixels
    """
    with rasterio.open(image_file) as src:
        window = Window(0, 0, src.width, src.height)
        if bounds is not None:
            window = from_bounds(*bounds, src.transform).round_offsets().round_lengths().intersection(window)
        data = src.read(1, window=window, masked=True).filled(0).astype("float32")
        profile = src.profile | {
            "count": 1,
            "dtype": "uint8",
            "nodata": 0,
            "width": int(window.width),
            "height": int(window.height),
            "transform": src.window_transform(window),
        }
        tags = src.tags()

    valid = data > 0
    data[~valid] = 0
    weight = np.maximum(uniform_filter(valid.astype("float32"), size), 1e-6)
    mean = uniform_filter(data, size) / weight
    std = np.sqrt(np.maximum(uniform_filter(data * data, size) / weight - mean**2, 0))
    # The floor on the deviation avoids dividing by zero on uniform areas such as the sea
    stretched = np.clip(128 + 45 * (data - mean) / (std + 1e-3 * np.median(data[valid])), 1, 255).astype("uint8")
    stretched[~valid] = 0

    with rasterio.open(output_file, "w", **profile) as dst:
        dst.write(stretched, 1)
        # gcp_gen reads the camera and the DEM of a mapprojected image from its tags
        dst.update_tags(**tags)
