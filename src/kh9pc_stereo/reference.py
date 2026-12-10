"""Reference data: reference DEMs and orthoimage."""

import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.mask import mask
from rasterio.vrt import WarpedVRT
from rasterio.warp import calculate_default_transform
from scipy.ndimage import gaussian_filter

from kh9pc_stereo.shell import run_command

# GDAL WMS description of the ESRI World Imagery tiles
ESRI_WORLD_IMAGERY = """<GDAL_WMS>
  <Service name="TMS">
    <ServerUrl>https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${y}/${x}</ServerUrl>
  </Service>
  <DataWindow>
    <UpperLeftX>-20037508.342789244</UpperLeftX>
    <UpperLeftY>20037508.342789244</UpperLeftY>
    <LowerRightX>20037508.342789244</LowerRightX>
    <LowerRightY>-20037508.342789244</LowerRightY>
    <TileLevel>19</TileLevel>
    <YOrigin>top</YOrigin>
  </DataWindow>
  <Projection>EPSG:3857</Projection>
  <BlockSizeX>256</BlockSizeX>
  <BlockSizeY>256</BlockSizeY>
  <BandsCount>3</BandsCount>
  <ZeroBlockHttpCodes>404</ZeroBlockHttpCodes>
</GDAL_WMS>"""


def crop_dem_to_geometries(
    dem_file: str | Path, output_file: str | Path, geometries: gpd.GeoSeries, res: float
) -> None:
    """Resample a DEM to the CRS of some geometries, crop it to their extent and mask the pixels outside them.

    :param dem_file: path to the input DEM
    :param output_file: path to the output DEM
    :param geometries: geometries to crop to, whose CRS becomes the DEM CRS
    :param res: output resolution, in units of that CRS; the DEM is averaged onto it
    """
    with rasterio.open(dem_file) as src:
        dst_transform, dst_width, dst_height = calculate_default_transform(
            src.crs, geometries.crs, src.width, src.height, *src.bounds, resolution=res
        )
        with WarpedVRT(
            src,
            crs=geometries.crs,
            transform=dst_transform,
            width=dst_width,
            height=dst_height,
            resampling=Resampling.average,
        ) as vrt:
            cropped, transform = mask(vrt, geometries, crop=True)

        profile = src.profile | {
            "crs": geometries.crs,
            "height": cropped.shape[1],
            "width": cropped.shape[2],
            "transform": transform,
        }

    with rasterio.open(output_file, "w", **profile) as dst:
        dst.write(cropped)


def make_seed_dem(dem_file: str | Path, output_file: str | Path, geometries: gpd.GeoSeries, sigma: float) -> None:
    """Fill the nodata of a DEM inside some geometries with 0 (sea), then blur it there.

    :param dem_file: path to the input DEM
    :param output_file: path to the output DEM, with -9999 as nodata outside the geometries
    :param geometries: geometries to fill and blur, in the DEM CRS
    :param sigma: standard deviation of the Gaussian blur, in pixels
    """
    with rasterio.open(dem_file) as src:
        dem = src.read(1, masked=True)
        profile = src.profile
        inside = geometry_mask(geometries, out_shape=dem.shape, transform=src.transform, invert=True)

    # Normalizing by the blurred footprint weights the blur by inside pixels only,
    # so that the outside nodata (filled with 0 here) does not drag the footprint edges down
    blurred = gaussian_filter(dem.filled(0).astype("float32"), sigma)
    weight = gaussian_filter(inside.astype("float32"), sigma)
    seed_dem = np.full_like(blurred, -9999)
    np.divide(blurred, weight, out=seed_dem, where=inside)

    # The reference DEM may use 0 as nodata, which would mask the 0-filled sea
    profile.update(dtype="float32", nodata=-9999)
    with rasterio.open(output_file, "w", **profile) as dst:
        dst.write(seed_dem, 1)


def download_esri_ortho(
    output_file: str | Path, bounds: tuple[float, float, float, float], crs: str, res: float
) -> None:
    """Download a grayscale orthoimage of ESRI World Imagery over an extent.

    :param output_file: path to the output GeoTIFF
    :param bounds: extent (xmin, ymin, xmax, ymax) in `crs`
    :param crs: CRS of the output, e.g. "EPSG:32627"
    :param res: pixel size in `crs` units
    """
    with tempfile.TemporaryDirectory(dir=Path(output_file).parent) as tmp_dir:
        rgb_file = f"{tmp_dir}/rgb.tif"
        # gdalwarp picks the tile zoom level matching `res`, which a WarpedVRT would not do
        run_command(
            ["gdalwarp", "-t_srs", crs, "-te", *bounds, "-tr", res, res, "-tap", "-r", "bilinear",
             ESRI_WORLD_IMAGERY, rgb_file]
        )
        with rasterio.open(rgb_file) as src:
            gray = np.average(src.read(), axis=0, weights=[0.299, 0.587, 0.114])
            profile = src.profile

    # The gdalwarp output is striped, with blocks as wide as the image, which tiling rejects
    profile.update(
        count=1, nodata=0, tiled=True, blockxsize=256, blockysize=256, compress="deflate", photometric="minisblack"
    )
    with rasterio.open(output_file, "w", **profile) as dst:
        dst.write(gray.round().astype("uint8"), 1)
