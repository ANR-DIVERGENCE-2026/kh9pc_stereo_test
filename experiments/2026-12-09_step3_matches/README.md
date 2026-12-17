# Step 3 under random match draws

Created on 9 December 2026. Iceland strip `D3C1216-200533`, images 014 to 016 (6 images, 5 F/A pairs), sub16, ASP 3.8 (`asp_bin_dir` of the configuration). Follows `ba_test` ([step 3 robustness](../../docs/reports/2026-12-09_step3_robustness.md), §6).

Outputs: `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/step3_matches/`.

Results: [docs/reports/2026-12-10_step3_matches.md](../../docs/reports/2026-12-10_step3_matches.md). The filter has been in step 3 of the pipeline since; `run.py` now reads the matching options from `BundleAdjustSettings.match_options`, with the same values.
The pipeline outputs this campaign read (steps 3 and 4, before the filter) were moved on 10 December to `kh9pc_stereo/sub16/archive_pre_filter/` when the pipeline was rerun with the filter: rerunning `run` now would measure on other dense matches.

## Questions

1. **Does the step 3 recipe survive the random draw of the matches?** In `ba_test`, with one frozen draw, it passed 25 runs out of 25. In `step3_test`, where every run drew its own matches, it failed 1 run out of 3.
2. **Does the match filter against the seed DEM (V7 of `ba_test`) make it more robust?**
3. **Which part of the cleaning broke the adjustment in `ba_test` (V1, 1 run out of 25)**: the heights from `masked_ref_dem`, or the removal of the GCPs on unstable terrain or at height 0?

## Inputs

Outputs of the reference pipeline (`/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/kh9pc_stereo/sub16/strip.toml`), read in place through `PipelineConfig.path`:

- steps 0 to 2: images, initial cameras and their mapprojected images, `ref_dem`, `masked_ref_dem`, GCPs;
- step 3: only its overlap list;
- step 4: the dense matches of each pair (`04_stereo_dem/<pair>/stereo/run-disp-<forward>__<aft>.match`, 40,000 per pair), provided every pair DEM passes the quick measure thresholds against `masked_ref_dem` (`05_mosaic/dem_stats.csv`, `04_stereo_dem/dem_stats.csv` before the mosaic became step 5: NMAD ≤ 20 m and p95 ≤ 100 m). The step 3 `pair_checks.csv` does not tell: it measures the sparse tie points, outliers below 1000 px included, whose p95 reaches several hundred metres on a successful adjustment. These are the common points of the quick measure, as the dense matches of a successful adjustment were in `ba_test`.

## Protocol

**Match draws.** Each draw matches all the overlapping images once, on the initial mapprojected images, with the recipe options (`--ip-per-image 100000 --ip-inlier-factor 1000`) and `--num-iterations 0`.
- Draw 0: `--flann-method kmeans`, deterministic, as the frozen matches of `ba_test`.
- Draws 1 to 8: the default method, which switches to the non-deterministic `kdtree` above 25,000 points per image. Only the matching is random: interest point detection is deterministic. The report gives the share of each draw identical to draw 0, to confirm that the draws differ.

**Match filter** (`kh9pc_stereo.matches.filter_matches_on_ground`), applied to each draw. In the images mapprojected onto the seed DEM, a match is removed if its ground offset departs from the median offset of its 30 neighbours by more than 5 × 1.4826 × the median departure. It needs no adjusted camera. The raw match file is filtered with the selection made on the mapprojected one; the function checks that both list the same matches in the same order (same interest values and descriptors, only the positions differ). On the frozen matches of `ba_test` it gives byte for byte the V7 match files.

**Variants.** Every adjustment starts from the initial cameras and uses the step 3 options of the pipeline (`BundleAdjustSettings.options`), with `--threads 8`.

| Variant | Matches | Heights from | GCPs | Draws | Question |
|---|---|---|---|---|---|
| `recipe` | raw | `ref_dem` | all | 0 to 8 | 1 |
| `filtered` | filtered, from the same draw | `ref_dem` | all | 0 to 8 | 2 |
| `masked_heights` | raw | `masked_ref_dem` | all | 0 to 8 | 3 |
| `stable_gcps` | raw | `ref_dem` | without those on unstable terrain or at height 0 | 0 to 8 | 3 |

36 runs in all. The four variants read the same draw, so on each draw they differ only by what the table names.

**Evaluation**, as in `ba_test`:
- **Quick measure per pair** (`evaluation.quick_measure`): the step 4 dense matches, triangulated with the adjusted cameras, compared with `masked_ref_dem`. A pair passes if NMAD ≤ 20 m and p95 ≤ 100 m. A run **succeeds** if its 5 pairs pass.
- **Reference-free check per image** (`evaluation.check_cameras`): median residual ≤ 1 px; velocity between 3 and 6 km/s and within 20 % of the median of the strip; `mcf` negative for F, positive for A, |mcf| between 0.008 and 0.025. Iceland ranges: a check only, reported next to the verdict, never a verdict.

`bundle_adjust` is not bit-reproducible with several threads (velocity ±4 % between two repetitions, DEM measures within 1 m): the cameras are not compared, only the measures.

## Decision criteria

Fixed before the runs.

**Question 1, the recipe.**
- **Robust to the draw** if `recipe` succeeds on all 9 draws. With 8 random draws, a failure rate of 1 in 3, as in `step3_test`, would show at least one failure with a probability of 96 %.
- **Not robust** otherwise; the report gives the failure rate and the pairs and images involved.

**Question 2, the filter.**
- **Rejected** if `filtered` fails on a draw where `recipe` succeeds.
- **Adopted in step 3 of the pipeline** if it is not rejected and succeeds on at least one draw where `recipe` fails.
- **If both succeed on every draw**: adopted only if the worst p95 of the 5 pairs is lower with the filter on at least 7 draws out of 9 (one-sided sign test, p ≈ 0.09). Otherwise it stays in the toolbox, out of the pipeline.

**Question 3, the cleaning.** Each part is read against `recipe` on the same draw, only on the draws where `recipe` succeeds.
- A part **breaks the adjustment** if it fails on at least 2 of these draws. A single failure is reported but left open: it is within what the draw alone may cause.
- A part is **harmless** if it fails on none of them.
- Differences within 1 m of NMAD between a part and `recipe` are the noise of multi-threading, not a gain or a loss.
- Whatever the outcome, step 3 keeps `ref_dem` and all the GCPs: a harmless part is cleared for a later test, not adopted.

## Launch

Prerequisites: the `kh9pc_stereo` environment, with the package installed by `pip install -e .`. The campaign needs steps 0 to 5 of the reference pipeline, with pair DEMs that pass (see Inputs). The `run` stage checks the latter and stops otherwise, so the pipeline is chained in front of the campaign: steps 0 to 3 first, then steps 4 and 5 at the same time as the draws, which do not need it.

From this directory:

```bash
OUT=/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/step3_matches
PIPELINE="micromamba run -n kh9pc_stereo kh9pc-stereo /mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/kh9pc_stereo/sub16/strip.toml"
WRAP="--account=cryodyn --partition=calcul --export=ALL,MPLBACKEND=Agg,PYTHONUNBUFFERED=1"
mkdir -p $OUT/logs
p3=$(sbatch --parsable -J sm_pipeline_0-3 $WRAP --cpus-per-task=16 --mem=40G --time=06:00:00 \
     --output=$OUT/logs/%x-%j.out --wrap "$PIPELINE 0 1 2 3")
p4=$(sbatch --parsable -J sm_pipeline_4 $WRAP --dependency=afterok:$p3 --cpus-per-task=16 --mem=40G --time=04:00:00 \
     --output=$OUT/logs/%x-%j.out --wrap "$PIPELINE 4 5")
d=$(sbatch --parsable -J sm_draw --array=0-8%12 --dependency=afterok:$p3 --cpus-per-task=16 --mem=24G --time=01:00:00 \
    --output=$OUT/logs/%x-%A_%a.out job.slurm draw)
r=$(sbatch --parsable -J sm_run --array=0-35%12 --dependency=afterok:$d:$p4 --cpus-per-task=8 --mem=12G \
    --time=02:30:00 --output=$OUT/logs/%x-%A_%a.out job.slurm run)
sbatch -J sm_report --dependency=afterany:$r --cpus-per-task=1 --mem=4G --time=00:20:00 \
    --output=$OUT/logs/%x-%j.out job.slurm report
sbatch -J sm_figures --dependency=afterany:$r --cpus-per-task=1 --mem=8G --time=00:30:00 \
    --output=$OUT/logs/%x-%j.out job.slurm figures
```

The array bounds are the indices of the draws (`N_DRAWS`) and of `RUNS` in `run.py`. Existing outputs are skipped: resubmitting a failed task is enough. Commands run are appended to `$OUT/commands.sh` (campaign) and to the `commands.sh` of the pipeline output directory.

## Resources

At most 12 jobs at once. The draws run with step 4 of the pipeline; the runs wait for both.

| Job | Tasks | Resources | Expected |
|---|---|---|---|
| pipeline, steps 0 to 3 | 1 | 16 CPU, 40 GB, 6 h | 1.5 to 2.5 h (step 2 never run in this repository yet) |
| pipeline, step 4 | 1 | 16 CPU, 40 GB, 4 h | 1 to 1.5 h for 5 pairs |
| `draw` | 9 | 16 CPU, 24 GB, 1 h | about 10 min each (`ba_test`); the filter adds under a minute |
| `run` | 36 | 8 CPU, 12 GB, 2 h 30 | adjustment 25 to 40 min and about 5 GB with 8 threads (`ba_test`), then 5 quick measures of a few minutes |
| `report` | 1 | 1 CPU, 4 GB, 20 min | a few minutes |
| `figures` | 1 | 1 CPU, 8 GB, 30 min | a few seconds per run |

About 5 h in all: 2 h for steps 0 to 3, 1 to 1.5 h for step 4 (the draws meanwhile), 2 h 30 for the runs (3 waves).

## Changes during the campaign

- 9 December, 10:10: the first pipeline job failed on writing the ESRI ortho (tiled GeoTIFF with the striped blocks of the gdalwarp output); fixed in `reference.download_esri_ortho`, chain resubmitted.
- 9 December, 11:30: the draws stopped on the guard against a failed step 3, which read `03_bundle_adjust/pair_checks.csv`. That check measures the sparse tie points with their outliers (p95 744 to 3,159 m on 3 pairs), while the adjustment had succeeded: residuals 0.10 to 0.11 px, velocities 4.38 to 4.62 km/s, `mcf` in range, camera offsets within 1.5 km of `ba_test` V0. The guard moved to the `run` stage, on the step 4 pair DEMs. Draws and runs resubmitted; nothing else changed.
- 9 December, 14:45: added the `figures` stage, a map per run of the quick measure points and of their difference to `masked_ref_dem`. The runs produce no stereo DEM, so the dense matches of the 5 pairs, triangulated by the quick measure, are gridded by median at 480 m (10 times the reference DEM grid). Display only: no criterion uses it.

## Outputs

```
step3_matches/
├── draws/draw_<k>/         # bundle_adjust matching output, run-<left>__<right>.match
├── filtered/draw_<k>/      # filtered raw match files, stats.csv (matches, kept, threshold per pair)
├── runs/<variant>_draw<k>/ # ba/, gcp/ (stable_gcps only), quick/<pair>/, figure_grids/, cameras.csv, pairs.csv
├── figures/<variant>_draw<k>.png
├── report/report.md
├── logs/
└── commands.sh
```
