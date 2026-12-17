# KH-9 PC: documentation and test tracking

Status on 10 December 2026.

This documentation comes from the `lab` workspace. The `scripts/stereo/...` paths cited in the documents refer to its code; the chain of this repository is in `src/kh9pc_stereo/`. Step numbers in the reports are those of the `lab` pipeline (3 = first bundle adjustment, 4 = stereo, 5 = `dem2gcp`, 6 = adjustment with dense GCPs, 7 = final stereo).

## Where we stand

| Topic | Status | Details |
|---|---|---|
| Adjustment with dense GCPs (step 6) | unblocked in 3.7.0 by seeding `velocity` and `mcf`: NMAD 4 to 5 m on the 75 % pairs | [settings](reports/2026-12-02_bundle_adjust_settings.md) |
| Initial adjustment (step 3) with corner GCPs | unusable on its own (478 m on A015/F014), diverges on the 57 % pairs | [settings](reports/2026-12-02_bundle_adjust_settings.md) |
| Step 3 with `gcp_gen` GCPs on Sentinel-2 | 5.5 to 7 m on A015/F014 for the best runs | [gcp_gen](reports/2026-12-03_gcp_gen.md) |
| Step 3 on the whole strip with `gcp_gen` GCPs on ESRI | in 3.8 (`other_intrinsics`, `--gcp-robust-threshold 3`), 2 runs out of 3 succeed (NMAD 5 to 9 m, quick measure); the third loses one image; in seeded 3.7.0, all runs fail | `step3_test/report/rapport.md`, [method](methods/generic_chain.md) |
| Step 3 robustness (frozen matches) | the recipe (one adjustment, `other_intrinsics`, heights from `ref_dem`) passes 25 runs out of 25 under perturbed inputs; heights from `masked_ref_dem` break it (1/25); one shared velocity, staged passes and geographic limits do not help; filtering the matches against the seed DEM equals the recipe | [step 3 robustness](reports/2026-12-09_step3_robustness.md) |
| Step 3 under random match draws | the recipe succeeds on 9 draws out of 9 (8 random); the ground match filter is adopted in step 3 (worst p95 lower on 8 draws out of 9, a gain of 1 to 2 m); heights from `masked_ref_dem` alone break the adjustment (9/9 failures), removing the unstable GCPs is harmless | [step 3 matches](reports/2026-12-10_step3_matches.md) |
| Resolution of the GCP matching | `gcp_gen` matches at 12 m for a sub8 strip with both detectors, by averaging only the mapprojected image and the ortho; its GCPs, in sub8 pixels, agree with those of sub16 within 1 px; adopted as `gcp.res` = 12 m, to confirm on the next sub8 run | [GCP resolution](reports/2026-12-10_gcp_resolution.md) |
| Full chain from the strip step 3 | refine brings the mosaic from NMAD 6.4–6.7 m to 4.3 m (p95 13.4 m), 74 % of the F/A area, for two independent step 3 runs | [step 3 robustness](reports/2026-12-09_step3_robustness.md) §5 |
| Strip processing | in 3.8, 35 to 74 % coverage, but offsets between pairs up to 26 m; in 3.7.0, no pair accepted at step 3 | [method](methods/strip_processing.md), `strip_test/report/rapport.md` |
| CSM and `jitter_solve` | one run, no gain (4.8 m before, 7.4 m after) | [published pipelines](literature/pipelines_kh9pc.md) |
| Joint adjustment of the strip at step 6 | best result: 73.7 % coverage, NMAD 4.3 m; obtained once, from a step 3 in 3.8 | [recipe](reports/2026-12-03_recipe.md) |
| Per-pair chain | repeatable on the 75 % pairs (4.3 to 4.5 m) | [recipe](reports/2026-12-03_recipe.md) |

All measures use the reference DEM, which also serves in the adjustment: they are probably optimistic. No DEM from the 1970s is available for an independent evaluation, so DEMs are judged against the modern reference DEM on stable terrain only: the unstable mask must cover glaciers (ideally at their 1970s extent), water, forests and built-up areas.

## To do

1. Sub8: the full chain at 1/8 resolution on the Iceland strip (`/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/kh9pc_stereo/sub8/strip.toml`, running with GCPs matched at 6 m, OBALoG only), to compare with sub16; then a sub8 run with GCPs matched at 12 m (`gcp.res`), to compare with it.
2. Test other strips, starting with the Alps.

## Documents

| Date | Document | Content |
|---|---|---|
| 01/12/2026 | [reports/2026-12-01_bundle_adjust.md](reports/2026-12-01_bundle_adjust.md) | first per-pair adjustments (superseded) |
| 02/12/2026 | [reports/2026-12-02_bundle_adjust_settings.md](reports/2026-12-02_bundle_adjust_settings.md) | settings that unblock the adjustment |
| 03/12/2026 | [reports/2026-12-03_gcp_gen.md](reports/2026-12-03_gcp_gen.md) | automatic GCPs with `gcp_gen` |
| 03/12/2026 | [reports/2026-12-03_recipe.md](reports/2026-12-03_recipe.md) | recipe, repeatability and joint adjustment of the strip |
| 16/12/2026 | [methods/workflow.svg](methods/workflow.svg) | diagram of the pipeline: inputs, steps 0 to 8, tools and outputs |
| 02/12/2026 | [methods/strip_processing.md](methods/strip_processing.md) | method to process a whole strip |
| 03/12/2026 | [literature/pipelines_kh9pc.md](literature/pipelines_kh9pc.md) | published KH-9 PC pipelines and comparison |
| 09/12/2026 | [reports/2026-12-09_step3_robustness.md](reports/2026-12-09_step3_robustness.md) | robustness of the step 3 adjustment; full chain from the strip step 3 |
| 10/12/2026 | [reports/2026-12-10_step3_matches.md](reports/2026-12-10_step3_matches.md) | step 3 under random match draws, match filter, the two parts of the cleaning |
| 10/12/2026 | [reports/2026-12-10_gcp_resolution.md](reports/2026-12-10_gcp_resolution.md) | resolution of the GCP matching, independent of `sub_res` |
| 07/12/2026 | [methods/generic_chain.md](methods/generic_chain.md) | generic chain, robustness of the adjustment, upcoming tests |
| | [literature/shean_kh9pc.sh](literature/shean_kh9pc.sh) | David Shean's shell chain, a reference for ASP options (other data, macOS paths, not meant to be run) |

## Test campaigns

Folders under `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/`. Their own READMEs and reports are in French.

| Folder | Question | Report |
|---|---|---|
| `stereo2/` | reference outputs of the `lab` pipeline | |
| `stereo_test/` | which settings unblock the adjustment? | [settings](reports/2026-12-02_bundle_adjust_settings.md) |
| `strip_test/` | does processing the whole strip cover more ground at equal accuracy? | `report/rapport.md` |
| `recipe_test/` | which recipe to freeze, is it repeatable? | [recipe](reports/2026-12-03_recipe.md) |
| `test_gcp_gen/` | can `gcp_gen` replace the corner GCPs? | [gcp_gen](reports/2026-12-03_gcp_gen.md) |
| `step3_test/` | do ortho GCPs make step 3 of the whole strip reliable? | `report/rapport.md`; full chain: `report/chaine.md`, [summary](reports/2026-12-09_step3_robustness.md) §5 |
| `ba_test/` | which measures make step 3 reliable under perturbed inputs? | [step 3 robustness](reports/2026-12-09_step3_robustness.md) |
| `step3_matches/` | is step 3 robust to the random match draw, does the match filter help? (code in [experiments/](../experiments/2026-12-09_step3_matches/README.md), in English) | [step 3 matches](reports/2026-12-10_step3_matches.md) |

## Filing a new document

- Test results: `reports/YYYY-MM-DD_topic.md`.
- Proposed or adopted method: `methods/`.
- Literature: `literature/`.
- Time and memory of a run: `python scripts/summarize_resources.py <output_dir>/resources.jsonl` writes `resources/<strip_id>_sub<sub_res>.csv`, one row per step and tool.
- Add a row to the tables above and update "Where we stand".
