"""Step 3: joint bundle adjustment of the whole strip."""

import pandas as pd

from kh9pc_stereo.bundle import bundle_adjust
from kh9pc_stereo.evaluation import camera_summary, quick_measure
from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.gcp import read_gcp
from kh9pc_stereo.matches import filter_matches_on_ground
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.plotting import bundle_adjust_figure, matches_figure, orthos_figure, save_figure
from kh9pc_stereo.scenes import find_overlapping_pairs
from kh9pc_stereo.stereo import mapproject


def run(config: PipelineConfig) -> None:
    """Adjust the cameras of all the images together from tie points, the orthoimage GCPs and the reference DEM.

    The tie points are matched on the initial mapprojected images, then filtered on the ground before the adjustment.
    Writes a summary per image and a quick measure per stereo pair, to check the adjustment before stereo.

    :param config: pipeline configuration
    """
    overwrite, bin_dir, threads = config.overwrite, config.asp_bin_dir, config.threads
    ids = config.entity_ids
    images = {e: config.path("init", "image", entity_id=e) for e in ids}
    initial_cameras = [config.path("camera-init", "camera", entity_id=e) for e in ids]
    initial_maps = {e: config.path("camera-init", "map_image", entity_id=e) for e in ids}
    cameras = {e: config.path("bundle-adjust", "camera", entity_id=e) for e in ids}
    ba_dir = cameras[ids[0]].parent
    overlap_list = config.path("bundle-adjust", "overlap_list")
    summary = config.path("bundle-adjust", "camera_summary")
    pair_checks = config.path("bundle-adjust", "pair_checks")
    match_dir = config.path("bundle-adjust", "matches")
    filtered_dir = config.path("bundle-adjust", "filtered_matches")
    seed_dem = config.path("init", "seed_ref_dem")

    if not skip_existing(overlap_list, overwrite):
        overlaps = find_overlapping_pairs(config.footprints, config.bundle_adjust.match_min_overlap)
        with atomic_output(overlap_list) as tmp:
            tmp.write_text("".join(f"{images[l]} {images[r]}\n" for l, r in zip(overlaps["left"], overlaps["right"])))

    if not skip_existing(match_dir, overwrite):
        with atomic_output(match_dir) as tmp:
            bundle_adjust(
                list(images.values()),
                initial_cameras,
                tmp,
                options=[
                    # bundle_adjust reads the DEM they were mapprojected onto from their geoheaders
                    "--mapprojected-data", " ".join(map(str, initial_maps.values())),
                    "--overlap-list", overlap_list,
                    *config.bundle_adjust.match_options,
                    "--num-iterations", "0",
                    "--num-passes", "1",
                ],
                bin_dir=bin_dir,
                threads=threads,
            )

    if not skip_existing(filtered_dir, overwrite):
        with atomic_output(filtered_dir) as tmp:
            tmp.mkdir()
            stats = {}
            # The matches on the mapprojected images give the ground offsets; the raw ones, in the same order, are kept
            for map_match in sorted(match_dir.glob("run-*.map__*.map.match")):
                left, right = map_match.name.removeprefix("run-").removesuffix(".map.match").split(".map__")
                name = f"run-{left}__{right}.match"
                stats[name] = filter_matches_on_ground(
                    map_match, match_dir / name, initial_maps[left], initial_maps[right], tmp / name
                )
            pd.DataFrame.from_dict(stats, orient="index").to_csv(tmp / "stats.csv")

    for map_match in sorted(match_dir.glob("run-*.map__*.map.match")):
        left, right = map_match.name.removeprefix("run-").removesuffix(".map.match").split(".map__")
        match_plot = config.path("bundle-adjust", "match_plot", left_id=left, right_id=right)
        if not skip_existing(match_plot, overwrite):
            name = f"run-{left}__{right}.match"
            title = f"{left}__{right} matches on the initial orthoimages, filtered on the ground"
            with atomic_output(match_plot) as tmp:
                fig = matches_figure(
                    map_match, match_dir / name, filtered_dir / name, initial_maps[left], initial_maps[right], title
                )
                save_figure(fig, tmp)

    if not skip_existing(ba_dir, overwrite):
        # An image without GCPs is still adjusted, from its tie points
        gcps = [f for f in (config.path("gcp", "gcp", entity_id=e) for e in ids) if read_gcp(f)]
        with atomic_output(ba_dir) as tmp:
            bundle_adjust(
                list(images.values()),
                initial_cameras,
                tmp,
                gcps,
                [
                    "--match-files-prefix", filtered_dir / "run",
                    "--overlap-list", overlap_list,
                    "--heights-from-dem", config.path("init", "ref_dem"),
                    # Writes whole cameras named run-<input camera>.tsai, which the layout expects
                    "--inline-adjustments",
                    *config.bundle_adjust.options,
                ],
                bin_dir,
                threads,
            )

    # Same DEM as for the initial cameras, so that the orthoimages compare only the cameras
    for e in ids:
        map_image = config.path("bundle-adjust", "map_image", entity_id=e)
        if not skip_existing(map_image, overwrite):
            with atomic_output(map_image) as tmp:
                mapproject(images[e], cameras[e], seed_dem, config.gsd, tmp, bin_dir, threads)

    residuals_plot = config.path("bundle-adjust", "residuals_plot")
    if not skip_existing(residuals_plot, overwrite):
        title = f"Final residuals of the bundle adjustment (sub{config.sub_res})"
        with atomic_output(residuals_plot) as tmp:
            save_figure(bundle_adjust_figure(ba_dir / "run", config.path("init", "masked_ref_dem"), config.crs, title), tmp)

    if not skip_existing(summary, overwrite):
        with atomic_output(summary) as tmp:
            camera_summary(ba_dir / "run", cameras).to_csv(tmp)

    if not skip_existing(pair_checks, overwrite):
        checks = {
            pair_id: quick_measure(
                [images[forward], images[aft]],
                [cameras[forward], cameras[aft]],
                config.path("bundle-adjust", "clean_match", forward_id=forward, aft_id=aft),
                config.path("init", "masked_ref_dem"),
                config.path("bundle-adjust", "pair_check", pair_id=pair_id),
                bin_dir,
                threads,
            )
            for pair_id, (forward, aft) in config.pair_images.items()
        }
        with atomic_output(pair_checks) as tmp:
            pd.DataFrame.from_dict(checks, orient="index").to_csv(tmp)

    for pair_id, pair in config.pair_images.items():
        pair_plot = config.path("bundle-adjust", "pair_plot", pair_id=pair_id)
        if not skip_existing(pair_plot, overwrite):
            map_images = [config.path("bundle-adjust", "map_image", entity_id=e) for e in pair]
            title = f"{pair_id} orthoimages (bundle adjusted cameras, sub{config.sub_res})"
            with atomic_output(pair_plot) as tmp:
                save_figure(orthos_figure(map_images, title), tmp)
