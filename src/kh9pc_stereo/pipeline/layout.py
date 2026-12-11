"""Output paths of the reference pipeline, as templates relative to its output directory."""

from typing import Literal

Step = Literal["init", "camera-init", "gcp", "bundle-adjust", "stereo-dem", "refine"]


def _stereo_outputs(step_dir: str) -> dict[str, str]:
    """Outputs of a stereo stage: point cloud, dense matches and DEM of each pair, then their mosaic."""
    return {
        "point_cloud": step_dir + "/{pair_id}/stereo/run-PC.tif",
        "dense_match": step_dir + "/{pair_id}/stereo/run-disp-{forward_id}__{aft_id}.match",
        "dem": step_dir + "/{pair_id}/dem/run-DEM.tif",
        "dem_diff": step_dir + "/{pair_id}/dem/run-diff.tif",
        "dem_plot": step_dir + "/plots/{pair_id}.png",
        "mosaic": step_dir + "/mosaic/run-DEM.tif",
        "mosaic_diff": step_dir + "/mosaic/run-diff.tif",
        "mosaic_plot": step_dir + "/plots/mosaic.png",
        "dem_stats": step_dir + "/dem_stats.csv",
    }


OUTPUTS: dict[Step, dict[str, str]] = {
    "init": {
        "pairs": "00_init/pairs.geojson",
        "ref_dem": "00_init/ref_dem.tif",
        "seed_ref_dem": "00_init/seed_ref_dem.tif",
        "masked_ref_dem": "00_init/masked_ref_dem.tif",
        "ref_dem_plot": "00_init/plots/ref_dems.png",
        "ortho": "00_init/ortho.tif",
        "image": "00_init/images/{entity_id}.tif",
    },
    "camera-init": {
        "sample_tsai": "01_camera_init/sample.tsai",
        "camera": "01_camera_init/cameras/{entity_id}.tsai",
        "map_image": "01_camera_init/map/{entity_id}.map.tif",
        "strip_plot": "01_camera_init/plots/{strip}_strip.png",
    },
    "gcp": {
        "ortho_crop": "02_gcp/inputs/{entity_id}_ortho.tif",
        "coarse_map_image": "02_gcp/coarse/{entity_id}.map.tif",
        "map_image": "02_gcp/inputs/{entity_id}.map.tif",
        "detection": "02_gcp/{detector}/{entity_id}/run.gcp",
        "gcp": "02_gcp/gcp/{entity_id}.gcp",
        "summary": "02_gcp/summary.csv",
    },
    "bundle-adjust": {
        "overlap_list": "03_bundle_adjust/overlap_list.txt",
        "matches": "03_bundle_adjust/matches",
        "filtered_matches": "03_bundle_adjust/filtered_matches",
        "camera": "03_bundle_adjust/ba/run-{entity_id}.tsai",
        "clean_match": "03_bundle_adjust/ba/run-{forward_id}__{aft_id}-clean.match",
        "map_image": "03_bundle_adjust/map/{entity_id}.map.tif",
        "camera_summary": "03_bundle_adjust/cameras.csv",
        "pair_check": "03_bundle_adjust/pair_checks/{pair_id}",
        "pair_checks": "03_bundle_adjust/pair_checks.csv",
        "pair_plot": "03_bundle_adjust/plots/{pair_id}.png",
        "residuals_plot": "03_bundle_adjust/plots/residuals.png",
        "match_plot": "03_bundle_adjust/plots/matches/{left_id}__{right_id}.png",
    },
    "stereo-dem": _stereo_outputs("04_stereo_dem"),
    "refine": {
        "hillshade": "05_refine/dem2gcp/{pair_id}/dem-hs.tif",
        "ref_dem_warp": "05_refine/dem2gcp/{pair_id}/ref_dem.tif",
        "ref_hillshade": "05_refine/dem2gcp/{pair_id}/ref_dem-hs.tif",
        "disparity": "05_refine/dem2gcp/{pair_id}/correlation/run-F.tif",
        "ref_dem_masked": "05_refine/dem2gcp/{pair_id}/ref_dem_masked.tif",
        "dense_gcp": "05_refine/dem2gcp/{pair_id}/dense.gcp",
        "gcp": "05_refine/gcp/{pair_id}.gcp",
        "match_prefix": "05_refine/matches/run",
        "overlap_list": "05_refine/overlap_list.txt",
        "camera": "05_refine/ba/run-run-{entity_id}.tsai",
        "camera_summary": "05_refine/cameras.csv",
        "residuals_plot": "05_refine/plots/residuals.png",
        "map_image": "05_refine/map/{entity_id}.map.tif",
        **_stereo_outputs("05_refine"),
    },
}
