"""Step 3 under random match draws: the recipe with and without the match filter, and the two parts of the cleaning.

Usage: python run.py {draw INDEX | run INDEX | report | figures}. See README.md.
Existing outputs are skipped, so a failed job can simply be resubmitted.
"""

import logging
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.transform import rowcol

from kh9pc_stereo.bundle import bundle_adjust, read_pointmap
from kh9pc_stereo.evaluation import camera_summary, check_cameras, quick_measure, sample_dem
from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.gcp import read_gcp, remove_unstable_gcps
from kh9pc_stereo.matches import filter_matches_on_ground, read_match_file
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.plotting import dem_figure, save_figure
from kh9pc_stereo.shell import log_commands_to

CONFIG = PipelineConfig.from_toml(Path(__file__).resolve().parents[2] / "configs/iceland_D3C1216-200533.toml")
OUTPUT_DIR = Path("/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/step3_matches")

# Draw 0 uses the deterministic kmeans matcher, like the frozen matches of ba_test; the others use the default,
# which switches to the non-deterministic kdtree above 25,000 interest points per image
N_DRAWS = 9
FROZEN_DRAW = 0
VARIANTS = ["recipe", "filtered", "masked_heights", "stable_gcps"]
RUNS = [(variant, draw) for draw in range(N_DRAWS) for variant in VARIANTS]
MATCH_THREADS, ADJUST_THREADS = 16, 8

# A pair passes the quick measure under both
MAX_NMAD_M, MAX_P95_M = 20, 100
# Ranges of the successful Iceland solutions: a check only
VELOCITY_RANGE, MCF_RANGE = (3000, 6000), (0.008, 0.025)
# The figures grid the triangulated dense matches on the reference DEM grid coarsened by this factor
FIGURE_COARSENING = 10

IDS = CONFIG.entity_ids
IMAGES = {e: CONFIG.path("init", "image", entity_id=e) for e in IDS}
INITIAL_CAMERAS = [CONFIG.path("camera-init", "camera", entity_id=e) for e in IDS]
INITIAL_MAPS = {e: CONFIG.path("camera-init", "map_image", entity_id=e) for e in IDS}
OVERLAP_LIST = CONFIG.path("bundle-adjust", "overlap_list")


def draw(index: int) -> None:
    """Match all the overlapping images on their initial mapprojected images, then filter these matches.

    :param index: index of the draw; draw FROZEN_DRAW is deterministic
    """
    draw_dir = OUTPUT_DIR / f"draws/draw_{index}"
    filtered_dir = OUTPUT_DIR / f"filtered/draw_{index}"

    if not skip_existing(draw_dir, False):
        with atomic_output(draw_dir) as tmp:
            bundle_adjust(
                list(IMAGES.values()),
                INITIAL_CAMERAS,
                tmp,
                options=[
                    "--mapprojected-data", " ".join(map(str, INITIAL_MAPS.values())),
                    "--overlap-list", OVERLAP_LIST,
                    *CONFIG.bundle_adjust.match_options,
                    *(["--flann-method", "kmeans"] if index == FROZEN_DRAW else []),
                    "--num-iterations", "0",
                    "--num-passes", "1",
                    "--threads", MATCH_THREADS,
                ],
                bin_dir=CONFIG.asp_bin_dir,
            )

    if not skip_existing(filtered_dir, False):
        with atomic_output(filtered_dir) as tmp:
            tmp.mkdir()
            stats = {}
            for map_match in sorted(draw_dir.glob("run-*.map__*.map.match")):
                left, right = map_match.name.removeprefix("run-").removesuffix(".map.match").split(".map__")
                name = f"run-{left}__{right}.match"
                stats[name] = filter_matches_on_ground(
                    map_match, draw_dir / name, INITIAL_MAPS[left], INITIAL_MAPS[right], tmp / name
                )
            pd.DataFrame.from_dict(stats, orient="index").to_csv(tmp / "stats.csv")


def run(index: int) -> None:
    """Adjust the strip with one variant on one draw, then measure each stereo pair and check each camera.

    :param index: index of the run in RUNS
    """
    variant, draw_index = RUNS[index]
    # The dense matches of the quick measure come from the stereo on the step 3 cameras of the pipeline,
    # so that stereo must have succeeded; the step 3 pair checks use sparse matches with outliers and do not tell
    stats = pd.read_csv(CONFIG.path("stereo-dem", "dem_stats"), index_col=0).loc[list(CONFIG.pair_images)]
    if not ((stats["nmad"] <= MAX_NMAD_M) & (stats["p95"] <= MAX_P95_M)).all():
        raise RuntimeError(f"the pair DEMs of the pipeline fail the quick measure thresholds:\n{stats}")
    run_dir = OUTPUT_DIR / f"runs/{variant}_draw{draw_index}"
    ba_dir = run_dir / "ba"
    cameras = {e: ba_dir / f"run-{e}.tsai" for e in IDS}
    cameras_csv = run_dir / "cameras.csv"
    pairs_csv = run_dir / "pairs.csv"

    gcps = {e: CONFIG.path("gcp", "gcp", entity_id=e) for e in IDS}
    if variant == "stable_gcps":
        stable = {e: run_dir / f"gcp/{e}.gcp" for e in IDS}
        for e in IDS:
            if not skip_existing(stable[e], False):
                with atomic_output(stable[e]) as tmp:
                    remove_unstable_gcps(gcps[e], CONFIG.unstable_mask_file, tmp)
        gcps = stable
    match_prefix = OUTPUT_DIR / ("filtered" if variant == "filtered" else "draws") / f"draw_{draw_index}/run"
    heights = CONFIG.path("init", "masked_ref_dem" if variant == "masked_heights" else "ref_dem")

    if not skip_existing(ba_dir, False):
        with atomic_output(ba_dir) as tmp:
            bundle_adjust(
                list(IMAGES.values()),
                INITIAL_CAMERAS,
                tmp,
                # An image without GCPs is still adjusted, from its tie points
                [f for f in gcps.values() if read_gcp(f)],
                [
                    "--match-files-prefix", match_prefix,
                    "--overlap-list", OVERLAP_LIST,
                    "--heights-from-dem", heights,
                    "--inline-adjustments",
                    *CONFIG.bundle_adjust.options,
                    "--threads", ADJUST_THREADS,
                ],
                CONFIG.asp_bin_dir,
            )

    if not skip_existing(cameras_csv, False):
        summary = camera_summary(ba_dir / "run", cameras)
        summary["gcps"] = [len(read_gcp(gcps[e])) for e in summary.index]
        summary["flags"] = check_cameras(summary, VELOCITY_RANGE, MCF_RANGE)
        with atomic_output(cameras_csv) as tmp:
            summary.to_csv(tmp)

    if not skip_existing(pairs_csv, False):
        measures = {}
        for pair_id, (forward, aft) in CONFIG.pair_images.items():
            try:
                measures[pair_id] = quick_measure(
                    [IMAGES[forward], IMAGES[aft]],
                    [cameras[forward], cameras[aft]],
                    CONFIG.path("stereo-dem", "dense_match", pair_id=pair_id, forward_id=forward, aft_id=aft),
                    CONFIG.path("init", "masked_ref_dem"),
                    run_dir / f"quick/{pair_id}",
                    CONFIG.asp_bin_dir,
                )
            # Cameras that ran away may triangulate nothing
            except subprocess.CalledProcessError:
                measures[pair_id] = {"n": 0}
        with atomic_output(pairs_csv) as tmp:
            pd.DataFrame.from_dict(measures, orient="index").to_csv(tmp)


def report() -> None:
    """Write report/report.md from the outputs of all the draws and runs found."""
    run_dirs = {(v, d): OUTPUT_DIR / f"runs/{v}_draw{d}" for v, d in RUNS}
    run_dirs = {key: run_dir for key, run_dir in run_dirs.items() if (run_dir / "pairs.csv").exists()}
    names = ["variant", "draw"]
    pairs = pd.concat(
        {k: pd.read_csv(d / "pairs.csv", index_col=0) for k, d in run_dirs.items()}, names=[*names, "pair"]
    )
    cameras = pd.concat(
        {k: pd.read_csv(d / "cameras.csv", index_col=0) for k, d in run_dirs.items()}, names=[*names, "image"]
    )
    pairs["passes"] = (pairs["nmad"] <= MAX_NMAD_M) & (pairs["p95"] <= MAX_P95_M)
    cameras["flags"] = cameras["flags"].fillna("")

    by_pair = pairs.groupby(level=names)
    runs = pd.DataFrame({
        "passing_pairs": by_pair["passes"].sum().astype(str) + "/" + by_pair.size().astype(str),
        "worst_nmad_m": by_pair["nmad"].max().round(1),
        "worst_p95_m": by_pair["p95"].max().round(0),
        "flagged_images": cameras.groupby(level=names)["flags"].apply(
            lambda flags: ", ".join(f"{index[-1][-4:]} ({f})" for index, f in flags.items() if f)
        ),
    }).reindex(list(run_dirs))
    succeeded = by_pair["passes"].all()
    verdicts = pd.crosstab(
        succeeded.map({True: "all pairs pass", False: "a pair fails"}).rename("quick measure"),
        (runs["flagged_images"] != "").map({True: "an image flagged", False: "no image flagged"}).rename("check"),
    )

    lines = [
        "# Step 3 under random match draws: results",
        "",
        f"Generated by `run.py report` on {datetime.now():%Y-%m-%d %H:%M}. Protocol: README.md of the campaign.",
        f"A pair passes if NMAD <= {MAX_NMAD_M} m and p95 <= {MAX_P95_M} m",
        "(quick measure on the common dense matches); a run succeeds if all its pairs pass.",
        "",
        "## Draws",
        "",
        _draw_stats().to_markdown(),
        "",
        "## Passing pairs per variant and draw",
        "",
        runs["passing_pairs"].unstack("draw").fillna("").to_markdown(),
        "",
        "## Runs",
        "",
        runs.to_markdown(),
        "",
        "## Reference-free check against the quick measure",
        "",
        verdicts.to_markdown(),
        "",
        "## Pairs",
        "",
        pairs.round(1).to_markdown(),
        "",
        "## Cameras",
        "",
        cameras.round({"median_px": 2, "horizontal_m": 0, "vertical_m": 0, "velocity": 0, "mcf": 4}).to_markdown(),
    ]
    report_file = OUTPUT_DIR / "report/report.md"
    report_file.parent.mkdir(exist_ok=True)
    report_file.write_text("\n".join(lines) + "\n")


def figures() -> None:
    """Map the heights of the quick measure points of each finished run, and their difference to the reference DEM.

    The points of all the pairs are gridded by median into figures/<variant>_draw<k>.png.
    """
    ref_dem = CONFIG.path("init", "masked_ref_dem")
    with rasterio.open(ref_dem) as src:
        profile = src.profile
    transform = profile["transform"] * profile["transform"].scale(FIGURE_COARSENING)
    shape = (-(-profile["height"] // FIGURE_COARSENING), -(-profile["width"] // FIGURE_COARSENING))
    profile.update(transform=transform, height=shape[0], width=shape[1], dtype="float32", nodata=np.nan)
    to_grid = Transformer.from_crs(4326, profile["crs"], always_xy=True)

    for variant, draw_index in RUNS:
        run_dir = OUTPUT_DIR / f"runs/{variant}_draw{draw_index}"
        figure_file = OUTPUT_DIR / f"figures/{variant}_draw{draw_index}.png"
        if not (run_dir / "pairs.csv").exists() or skip_existing(figure_file, False):
            continue
        pointmaps = sorted(run_dir.glob("quick/*/run-initial_residuals_pointmap.csv"))
        points = pd.concat(map(read_pointmap, pointmaps))
        points["ddem"] = points["height"] - sample_dem(ref_dem, points["lon"], points["lat"]).filled(np.nan)
        points["row"], points["col"] = rowcol(transform, *to_grid.transform(points["lon"], points["lat"]))
        points = points[points["row"].between(0, shape[0] - 1) & points["col"].between(0, shape[1] - 1)]
        cells = points.groupby(["row", "col"])[["height", "ddem"]].median()

        grid_dir = run_dir / "figure_grids"
        grid_dir.mkdir(exist_ok=True)
        for name in ("height", "ddem"):
            grid = np.full(shape, np.nan, dtype="float32")
            grid[cells.index.get_level_values("row"), cells.index.get_level_values("col")] = cells[name]
            with rasterio.open(grid_dir / f"{name}.tif", "w", **profile) as dst:
                dst.write(grid, 1)

        title = f"{variant}, draw {draw_index}: dense matches of {len(pointmaps)} pairs triangulated, gridded by median"
        with atomic_output(figure_file) as tmp:
            save_figure(dem_figure(grid_dir / "height.tif", grid_dir / "ddem.tif", title), tmp)


def _draw_stats() -> pd.DataFrame:
    """Per draw: number of matches, share identical to the frozen draw, share kept by the filter."""
    rows, frozen = {}, None
    for index in [FROZEN_DRAW, *(i for i in range(N_DRAWS) if i != FROZEN_DRAW)]:
        draw_dir = OUTPUT_DIR / f"draws/draw_{index}"
        filtered = pd.read_csv(OUTPUT_DIR / f"filtered/draw_{index}/stats.csv", index_col=0)
        matches = {name: set(zip(*read_match_file(draw_dir / name))) for name in filtered.index}
        frozen = frozen or matches
        n = sum(map(len, matches.values()))
        same = sum(len(m & frozen.get(name, set())) for name, m in matches.items())
        rows[index] = {
            "match_files": len(matches),
            "matches": n,
            f"same_as_draw_{FROZEN_DRAW}_percent": 100 * same / n,
            "kept_by_filter_percent": 100 * filtered["kept"].sum() / filtered["n"].sum(),
        }
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("draw").sort_index().round(1)


if __name__ == "__main__":
    stage, *args = sys.argv[1:]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    header = f"\n# ===== {datetime.now():%Y-%m-%d %H:%M:%S} run.py {shlex.join(sys.argv[1:])}\n"
    header += f"export PATH={shlex.quote(str(CONFIG.asp_bin_dir))}:$PATH\n"
    log_commands_to(OUTPUT_DIR / "commands.sh", header)
    {"draw": draw, "run": run, "report": report, "figures": figures}[stage](*map(int, args))
