"""Step 2: GCPs from a recent orthoimage."""

from pathlib import Path

import pandas as pd
import rasterio

from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.gcp import covered_tenths, gcp_gen, merge_gcp_files, read_gcp
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.raster import equalize_local_contrast, warp_to_bounds

# gcp_gen numbers the GCPs of each file from 0, so each image gets its own range of ids
IDS_PER_IMAGE = 100000


def run(config: PipelineConfig) -> None:
    """Generate GCPs for each image by matching it, mapprojected with its initial camera, to the orthoimage.

    The mapprojected image is averaged to the GCP resolution, as the orthoimage was in step 0. Both are then
    equalized to the same local contrast, the orthoimage cropped around the image.

    :param config: pipeline configuration
    """
    overwrite, bin_dir, threads, settings = config.overwrite, config.asp_bin_dir, config.threads, config.gcp
    gcp_gen_options = [
        *settings.gcp_gen_options, "--inlier-threshold", str(round(settings.inlier_threshold_m / config.gcp_res))
    ]
    ref_dem = config.path("init", "ref_dem")
    ortho = config.path("init", "ortho")
    summary = config.path("gcp", "summary")
    initial_maps = {e: config.path("camera-init", "map_image", entity_id=e) for e in config.entity_ids}
    bounds = {e: _expanded_bounds(map_image, settings.ortho_margin) for e, map_image in initial_maps.items()}

    for i, entity_id in enumerate(config.entity_ids):
        image = config.path("init", "image", entity_id=entity_id)
        ortho_crop = config.path("gcp", "ortho_crop", entity_id=entity_id)
        map_image = config.path("gcp", "map_image", entity_id=entity_id)
        gcp_file = config.path("gcp", "gcp", entity_id=entity_id)
        coarse_map = config.path("gcp", "coarse_map_image", entity_id=entity_id)

        if not skip_existing(ortho_crop, overwrite):
            with atomic_output(ortho_crop) as tmp:
                equalize_local_contrast(ortho, tmp, bounds[entity_id])

        # gcp_gen goes back from the mapprojected image to the raw image through the camera and DEM named in its
        # tags, which gdalwarp keeps: the GCPs are in pixels of the raw image, at sub_res
        if config.gcp_res == config.gsd:
            coarse_map = initial_maps[entity_id]
        elif not skip_existing(coarse_map, overwrite):
            with atomic_output(coarse_map) as tmp:
                map_bounds = _expanded_bounds(initial_maps[entity_id], 0)
                warp_to_bounds(initial_maps[entity_id], tmp, config.crs.to_string(), map_bounds, config.gcp_res)

        if not skip_existing(map_image, overwrite):
            with atomic_output(map_image) as tmp:
                equalize_local_contrast(coarse_map, tmp)

        detections = []
        for detector, options in settings.detectors.items():
            detection = config.path("gcp", "detection", detector=detector, entity_id=entity_id)
            detections.append(detection)
            if not skip_existing(detection.parent, overwrite):
                with atomic_output(detection.parent) as tmp:
                    gcp_gen(image, ortho_crop, map_image, ref_dem, tmp, [*gcp_gen_options, *options], bin_dir, threads)

        if not skip_existing(gcp_file, overwrite):
            with atomic_output(gcp_file) as tmp:
                merge_gcp_files(detections, tmp, settings.sigma, first_id=i * IDS_PER_IMAGE)

    if not skip_existing(summary, overwrite):
        with atomic_output(summary) as tmp:
            _summary(config).to_csv(tmp, index=False)


def _expanded_bounds(raster_file: Path, margin: float) -> tuple[float, float, float, float]:
    """Bounds of a raster, expanded by `margin` on each side."""
    with rasterio.open(raster_file) as src:
        left, bottom, right, top = src.bounds
    return left - margin, bottom - margin, right + margin, top + margin


def _summary(config: PipelineConfig) -> pd.DataFrame:
    """Number of GCPs of each image and how many tenths of its width they cover."""
    rows = []
    for entity_id in config.entity_ids:
        gcps = read_gcp(config.path("gcp", "gcp", entity_id=entity_id))
        with rasterio.open(config.path("init", "image", entity_id=entity_id)) as src:
            width = src.width
        rows.append({"entity_id": entity_id, "gcps": len(gcps), "covered_tenths": covered_tenths(gcps, width)})
    return pd.DataFrame(rows)
