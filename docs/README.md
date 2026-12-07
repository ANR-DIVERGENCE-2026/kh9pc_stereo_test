# KH-9 PC: documentation and test tracking

Status on 7 December 2026.

This documentation comes from the `lab` workspace. The `scripts/stereo/...` paths cited in the documents refer to its code; the chain of this repository is in `src/kh9pc_stereo/`. Step numbers in the reports are those of the `lab` pipeline (3 = first bundle adjustment, 4 = stereo, 5 = `dem2gcp`, 6 = adjustment with dense GCPs, 7 = final stereo).

## Where we stand

| Topic | Status | Details |
|---|---|---|
| Adjustment with dense GCPs (step 6) | unblocked in 3.7.0 by seeding `velocity` and `mcf`: NMAD 4 to 5 m on the 75 % pairs | [settings](reports/2026-12-02_bundle_adjust_settings.md) |
| Initial adjustment (step 3) with corner GCPs | unusable on its own (478 m on A015/F014), diverges on the 57 % pairs | [settings](reports/2026-12-02_bundle_adjust_settings.md) |
| Step 3 with `gcp_gen` GCPs on Sentinel-2 | 5.5 to 7 m on A015/F014 for the best runs | [gcp_gen](reports/2026-12-03_gcp_gen.md) |
| Step 3 on the whole strip with `gcp_gen` GCPs on ESRI | in 3.8 (`other_intrinsics`, `--gcp-robust-threshold 3`), 2 runs out of 3 succeed (NMAD 5 to 9 m, quick measure); the third loses one image; in seeded 3.7.0, all runs fail | `step3_test/report/rapport.md`, [method](methods/generic_chain.md) |
| Strip processing | in 3.8, 35 to 74 % coverage, but offsets between pairs up to 26 m; in 3.7.0, no pair accepted at step 3 | [method](methods/strip_processing.md), `strip_test/report/rapport.md` |
| CSM and `jitter_solve` | one run, no gain (4.8 m before, 7.4 m after) | [published pipelines](literature/pipelines_kh9pc.md) |
| Joint adjustment of the strip at step 6 | best result: 73.7 % coverage, NMAD 4.3 m; obtained once, from a step 3 in 3.8 | [recipe](reports/2026-12-03_recipe.md) |
| Per-pair chain | repeatable on the 75 % pairs (4.3 to 4.5 m) | [recipe](reports/2026-12-03_recipe.md) |

All measures use the reference DEM, which also serves in the adjustment: they are probably optimistic.

## To do

Detailed plan in [methods/generic_chain.md](methods/generic_chain.md) (§6).

1. Full chain from the "strip" step 3 of `step3_test` (C_1, C_3): is step 6 still useful? Prepared, phase 3 of `step3_test/README.md`.
2. Make the step 3 adjustment robust: frozen matches, solving in passes, bounds on `velocity` and `mcf`, automatic checks and recovery.
3. Integrate what is confirmed into the pipeline, then test other strips.

## Documents

| Date | Document | Content |
|---|---|---|
| 01/12/2026 | [reports/2026-12-01_bundle_adjust.md](reports/2026-12-01_bundle_adjust.md) | first per-pair adjustments (superseded) |
| 02/12/2026 | [reports/2026-12-02_bundle_adjust_settings.md](reports/2026-12-02_bundle_adjust_settings.md) | settings that unblock the adjustment |
| 03/12/2026 | [reports/2026-12-03_gcp_gen.md](reports/2026-12-03_gcp_gen.md) | automatic GCPs with `gcp_gen` |
| 03/12/2026 | [reports/2026-12-03_recipe.md](reports/2026-12-03_recipe.md) | recipe, repeatability and joint adjustment of the strip |
| 02/12/2026 | [methods/strip_processing.md](methods/strip_processing.md) | method to process a whole strip |
| 03/12/2026 | [literature/pipelines_kh9pc.md](literature/pipelines_kh9pc.md) | published KH-9 PC pipelines and comparison |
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
| `step3_test/` | do ortho GCPs make step 3 of the whole strip reliable? | `report/rapport.md` |

## Filing a new document

- Test results: `reports/YYYY-MM-DD_topic.md`.
- Proposed or adopted method: `methods/`.
- Literature: `literature/`.
- Add a row to the tables above and update "Where we stand".
