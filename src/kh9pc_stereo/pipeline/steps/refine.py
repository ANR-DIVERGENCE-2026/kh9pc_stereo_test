"""Step 5 (optional): refinement of the cameras with dense GCPs from dem2gcp, then stereo again."""

from kh9pc_stereo.bundle import bundle_adjust, link_matches
from kh9pc_stereo.evaluation import camera_summary
from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.gcp import dem2gcp, merge_gcp_files
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.steps.stereo_dem import stereo_and_mosaic
from kh9pc_stereo.plotting import bundle_adjust_figure, save_figure
from kh9pc_stereo.raster import hillshade, mask_where, warp_to_grid
from kh9pc_stereo.stereo import correlate, mapproject

# dem2gcp numbers the GCPs of each file from 0, so each pair gets its own range of ids
IDS_PER_PAIR = 100000


def run(config: PipelineConfig) -> None:
    """Turn the distortion of each pair DEM into dense GCPs, adjust all the cameras with them, then redo stereo.

    dem2gcp correlates hillshades, so it needs relief: it may fail on flat terrain.

    :param config: pipeline configuration
    """
    overwrite, bin_dir, threads, settings = config.overwrite, config.asp_bin_dir, config.threads, config.refine
    ids = [e for e in config.entity_ids if any(e in pair for pair in config.pair_images.values())]
    images = {e: config.path("init", "image", entity_id=e) for e in ids}
    ba_cameras = {e: config.path("bundle-adjust", "camera", entity_id=e) for e in ids}
    ref_dem = config.path("init", "ref_dem")
    masked_dem = config.path("init", "masked_ref_dem")
    seed_dem = config.path("init", "seed_ref_dem")

    gcps, dense_matches = [], {}
    for i, (pair_id, (forward, aft)) in enumerate(config.pair_images.items()):
        dem = config.path("stereo-dem", "dem", pair_id=pair_id)
        match = config.path("stereo-dem", "dense_match", pair_id=pair_id, forward_id=forward, aft_id=aft)
        dense_matches[images[forward], images[aft]] = match
        dem_hillshade = config.path("refine", "hillshade", pair_id=pair_id)
        ref_warp = config.path("refine", "ref_dem_warp", pair_id=pair_id)
        ref_hillshade = config.path("refine", "ref_hillshade", pair_id=pair_id)
        disparity = config.path("refine", "disparity", pair_id=pair_id)
        ref_masked = config.path("refine", "ref_dem_masked", pair_id=pair_id)
        dense_gcp = config.path("refine", "dense_gcp", pair_id=pair_id)
        gcps.append(config.path("refine", "gcp", pair_id=pair_id))

        if not skip_existing(dem_hillshade, overwrite):
            with atomic_output(dem_hillshade) as tmp:
                hillshade(dem, tmp)

        # The correlator compares pixels without georeferencing, so the reference must share the grid of the DEM
        if not skip_existing(ref_warp, overwrite):
            with atomic_output(ref_warp) as tmp:
                warp_to_grid(ref_dem, dem, tmp)

        if not skip_existing(ref_hillshade, overwrite):
            with atomic_output(ref_hillshade) as tmp:
                hillshade(ref_warp, tmp)

        if not skip_existing(disparity.parent, overwrite):
            with atomic_output(disparity.parent) as tmp:
                correlate(dem_hillshade, ref_hillshade, tmp, settings.correlator_options, bin_dir, threads)

        # Unstable terrain is only removed here, so that the correlation keeps all the texture
        if not skip_existing(ref_masked, overwrite):
            with atomic_output(ref_masked) as tmp:
                mask_where(ref_warp, config.unstable_mask_file, tmp)

        if not skip_existing(dense_gcp, overwrite):
            with atomic_output(dense_gcp) as tmp:
                dem2gcp(
                    dem,
                    ref_masked,
                    disparity,
                    images[forward],
                    images[aft],
                    ba_cameras[forward],
                    ba_cameras[aft],
                    match,
                    tmp,
                    settings.dem2gcp_options,
                    bin_dir,
                    threads,
                )

        if not skip_existing(gcps[-1], overwrite):
            with atomic_output(gcps[-1]) as tmp:
                merge_gcp_files([dense_gcp], tmp, settings.gcp_sigma, first_id=i * IDS_PER_PAIR)

    match_prefix = config.path("refine", "match_prefix")
    overlap_list = config.path("refine", "overlap_list")
    cameras = {e: config.path("refine", "camera", entity_id=e) for e in ids}
    ba_dir = cameras[ids[0]].parent
    summary = config.path("refine", "camera_summary")

    if not skip_existing(overlap_list, overwrite):
        with atomic_output(overlap_list) as tmp:
            tmp.write_text("".join(f"{left} {right}\n" for left, right in dense_matches))

    if not skip_existing(ba_dir, overwrite):
        link_matches(match_prefix, dense_matches)
        with atomic_output(ba_dir) as tmp:
            bundle_adjust(
                list(images.values()),
                list(ba_cameras.values()),
                tmp,
                gcps,
                [
                    "--match-files-prefix", match_prefix,
                    "--overlap-list", overlap_list,
                    # Unlike in the first adjustment, the height constraint is too tight to include unstable terrain
                    "--heights-from-dem", masked_dem,
                    "--inline-adjustments",
                    *settings.bundle_adjust_options,
                ],
                bin_dir,
                threads,
            )

    if not skip_existing(summary, overwrite):
        with atomic_output(summary) as tmp:
            camera_summary(ba_dir / "run", cameras).to_csv(tmp)

    residuals_plot = config.path("refine", "residuals_plot")
    if not skip_existing(residuals_plot, overwrite):
        title = f"Final residuals of the refine bundle adjustment (sub{config.sub_res})"
        with atomic_output(residuals_plot) as tmp:
            save_figure(bundle_adjust_figure(ba_dir / "run", masked_dem, config.crs, title), tmp)

    map_images = {e: config.path("refine", "map_image", entity_id=e) for e in ids}
    for e in ids:
        if not skip_existing(map_images[e], overwrite):
            with atomic_output(map_images[e]) as tmp:
                mapproject(images[e], cameras[e], seed_dem, config.gsd, tmp, bin_dir, threads)

    stereo_and_mosaic(config, "refine", cameras, map_images)
