# KH-9 PC: towards a generic chain and a robust adjustment

Status on 7 December 2026. **Proposed method.** It builds on the `stereo_test`, `strip_test`, `recipe_test`, `test_gcp_gen` and `step3_test` campaigns (Iceland strip `D3C1216-200533`, images 014 to 016, sub16). The reference pipeline of this repository implements the target chain of §2 with setting C of `step3_test`; of the robustness measures of §5, only the ground match filter is implemented (step 3, since 10 December: [step 3 matches](../reports/2026-12-10_step3_matches.md)); the others were rejected by `ba_test` ([step 3 robustness](../reports/2026-12-09_step3_robustness.md)).

## 1. What is established

| Finding | Evidence |
|---|---|
| The USGS corner GCPs are the main cause of the instability of step 3 | NMAD from 67 m to 28 km depending on the run, never reliable on the strip ([settings](../reports/2026-12-02_bundle_adjust_settings.md), `strip_test`) |
| `gcp_gen` GCPs on a recent ortho are accurate | median error 0.5 px with ESRI, 1.7 to 2 px with Sentinel-2 ([gcp_gen](../reports/2026-12-03_gcp_gen.md), `step3_test`) |
| With these GCPs, step 3 on the whole strip succeeds in ASP 3.8 | setting C of `step3_test`: 14 pairs out of 15 below the thresholds, NMAD 4.8 to 8.6 m, p95 15 to 20 m (except one complete failure) |
| Seeded 3.7.0 fails on the strip, even with these GCPs | settings A and B: 0 pairs out of 30 |
| Successful solutions all have the same `velocity` and `mcf` | 4.1 to 4.8 km and ±0.013 to 0.016 (opposite signs for F and A), in all campaigns |
| The joint adjustment of the strip doubles the coverage and makes the 57 % pairs usable | 74 % against 39 % of the F/A area, NMAD 4.3 m ([recipe](../reports/2026-12-03_recipe.md)) |

Consequence: step 3 with `gcp_gen` almost reaches the final accuracy (5 to 7 m in quick measure, against 4.3 to 4.6 m after step 6). The intermediate stereo and `dem2gcp` would become an optional refinement, which matters for generalizing, since `dem2gcp` correlates DEM hillshades and will fail on flat terrain. **This still has to be confirmed by a full stereo** (test 1, §6).

## 2. Target chain

| Step | Content |
|---|---|
| 0 `init` | pairs chosen by F/A overlap (> 40 %), reference DEM and unstable terrain mask obtained automatically |
| 1 `camera-init` | `cam_gen` from the corners, as a starting approximation only |
| 2 `gcp` | ortho (ESRI, Sentinel-2 as fallback), local contrast equalized, `gcp_gen` with dense OBALoG and SIFT; check of the set per image |
| 3 `bundle-adjust` | whole strip, frozen ASP 3.8, setting C made robust (§5), automatic check and recovery |
| 4 `stereo-dem` | per pair |
| 5 (optional) | `dem2gcp` then joint adjustment, only if the check of step 4 calls for it |
| 6 `mosaic` | `dem_mosaic`, offsets between pairs, final check |

Abandoned: 3.7.0 and the seeding of `velocity` and `mcf`, corner GCPs in the adjustment, `jitter_solve` (no gain in the only run).

## 3. What is specific to Iceland today

| Item | Today | For any strip |
|---|---|---|
| Reference DEM | GLODEM Iceland | Copernicus GLO-30 |
| Unstable terrain mask | made by hand | RGI 7 (glaciers), WorldCover water, forests (canopy changed in 50 years), possibly snow |
| Pair threshold | 40 % in this repository (70 % in `lab`) | the median F(N)/A(N+1) overlap in `kh9pc_metadata.gpkg` is 65 %: a 70 % threshold drops half of the pairs |
| Landscape | contrasted, little vegetation | flat relief, forests, snow, sea and clouds, for `gcp_gen` as for stereo |
| Initial camera | corners right to within a few km | if the corners are further off, `gcp_gen` on the mapprojected image may fail; plan a coarse low-resolution registration |
| `velocity`, `mcf` | a single strip | probably depend on altitude, pass direction and mission |
| ESRI ortho | bulk download | terms of use to check; Sentinel-2 as fallback |
| Resolution | sub16 (48 m DEM) | stereo in sub4 or sub8 never tested |

## 4. The step 3 failures in `step3_test`

Two kinds of failures, which show differently in the `bundle_adjust` outputs:

| Kind | Runs | Median image residual | `velocity`, `mcf` | Vertical camera displacement |
|---|---|---|---|---|
| One image breaks away | C_2 (A014), D_1 (A016), B_1 (F016, A014) | **1,000 to 6,200 px** against 0.1 px | aberrant (133 to 688 km) | 24 km and 93 km against 8 to 12 km |
| Consistent but wrong solution | A_1 to A_3, B_2, B_3 | normal (0.01 to 0.4 px) | **aberrant**: 7 to 137 km, mcf up to 0.23; B_2 has 67 km everywhere | normal or 40 to 53 km |
| Accuracy degraded in places | D_3 (p95 160 to 180 m on two pairs) | normal | normal | normal |

The GCP residuals (`run-gcp-report.csv`) are identical for D_2 and D_3: the defect of D_3 lies between the GCPs. Hypothesis: the areas without GCPs (F014 and F015 only have them on half of their width in the `raw` sets, F016 on 4 tenths).

What these observations imply:

- The per-image residual and the plausibility of the parameters are **two complementary checks**. Neither is enough on its own.
- The parameter check must be **absolute** (a plausible range), not only relative to the median of the strip: B_2 is consistent but wrong.
- The images that break away are at the **ends of the strip** (A014, A016, F016), which have the fewest neighbours.
- Local degradations like D_3 only show at the DEM level (offsets between pairs).

## 5. Making the adjustment robust

In order of priority. The options cited exist in the 3.8 build of 2 December (checked in its help and documentation); their effect on our data is untested.

### 5.1 Remove randomness before measuring robustness

Today, each run recomputes the matches (`--ip-per-image 100000`, FLANN `kdtree`, non-deterministic by default) and `--max-pairwise-matches` (10,000 by default) draws a random subset. Three repetitions thus mix three sources of variation.

- Compute the matches once, with `--flann-method kmeans` (deterministic), then read them back with `--match-files-prefix`.
- Set `--max-pairwise-matches` above the number of matches, so that no subset is drawn.

Robustness is then measured by **perturbing the inputs on purpose** (GCP subsamples, shifted initial cameras) rather than hoping randomness does it.

### 5.2 Solve in passes

The ASP documentation recommends adjusting the extrinsics first, with fixed intrinsics. The 3.8 build can free `velocity`, `motion_compensation_factor` and `final_pose` separately.

| Pass | Freed | Start |
|---|---|---|
| 1 | extrinsics only, GCPs and height constraint | `cam_gen` cameras, `velocity` and `mcf` at prior values (≈ 4.4 km, ±0.014 depending on F/A) |
| 2 | + `velocity` and `motion_compensation_factor` | cameras of pass 1 |
| 3 | + `final_pose` (= full `other_intrinsics`) | cameras of pass 2 |

Pass 1 places the cameras without letting the scan parameters compensate for a position error. This is the order followed by `declass_stereo`.

### 5.3 Constrain poorly determined parameters

- `--intrinsics-limits`: in 3.8, these are **absolute bounds**. They would prevent the 67 to 688 km velocities. The order of the OpticalBar parameters in the list has to be checked.
- `--intrinsics-to-share velocity`: one velocity for the whole strip. The F and A velocities differ by 3 to 6 % in successful runs; this constraint would anchor the end images.
- `--camera-position-uncertainty` in passes 2 and 3, around the result of pass 1 (for instance 2 km). In `strip_test`, it did not help with corner GCPs (100 km and 5 km), but the starting point was wrong then.
- Sharing per sensor (`--image-list F.txt,A.txt`, `mcf` shared by all F and by all A): the 3.8 documentation describes it, but states that `mcf` cannot be shared for OpticalBar with a single list. To test only if 5.2 and 5.3 are not enough.

### 5.4 Clean the inputs

- Remove the GCPs on unstable terrain (8 to 10 % of the `eq` set), and use `masked_ref_dem` for `--heights-from-dem` (step 3 currently uses the unmasked `ref_dem`, glaciers included).
- Tighten the match filtering once the cameras are placed: with `75 3 1000 1000`, the mean residual is about 30 px for a median of 0.1 px, so wrong matches remain. In passes 2 and 3, read the `-clean.match` files back (`--clean-match-files-prefix`) with for instance `75 3 5 20`.
- `--max-gcp-reproj-err` to remove, between two passes, the GCPs that do not fit.
- Require GCP coverage over the whole width of each image (check of the `gcp` step), completing with a second detector or a second ortho if needed.

### 5.5 Automatic check and recovery

After each adjustment, for each image:

| Check | Proposed threshold (to be validated) |
|---|---|
| Median residual (`run-final_residuals_stats.txt`) | ≤ 1 px |
| `velocity` | within the plausible range, and within 20 % of the median of the strip |
| `mcf` | expected sign for F/A, absolute value within the plausible range |
| Camera displacement (`run-camera_offsets.txt`) | within twice the median of the strip |

If an image fails: reset it to the median values of the strip and rerun from the last successful pass, with `--camera-position-uncertainty`. After two failures, drop the image and report it. The pairs it formed are lost, but not the strip.

The plausible ranges of `velocity` and `mcf` are only known for Iceland. They must be established on other strips (§6, test 4) before being used as absolute bounds.

## 6. Proposed tests

| Test | Question | Content |
|---|---|---|
| 1. Full chain | is step 6 still useful? | from C_1 and C_3: direct stereo and mosaic, then `dem2gcp` and joint adjustment (3.8, σ 50 m, height 150 m) |
| 2. Robust adjustment | which measures of §5 remove the failures? | frozen matches; setting C, then passes (5.2), then bounds and shared velocity (5.3), then cleaning (5.4); each under 3 perturbations |
| 3. Stress tests | does the recipe withstand degraded inputs? | Sentinel-2 GCPs instead of ESRI; GCPs removed on half of an end image; initial cameras shifted by 5 km |
| 4. Other strips | does the chain generalize? | 3 or 4 strips from `kh9pc_metadata.gpkg`: strong glacial relief, plain, forest, another mission or pass direction; ICESat-2 validation |
| 5. Resolution | does stereo in sub4 or sub8 improve the DEM? | sub16 cameras, adjusted pixel size |

Test 1 is prepared in `step3_test/` (phase 3 of its README).

## 7. Limits

- Everything rests on a single strip, and the ranges of `velocity` and `mcf` were only observed there.
- ASP 3.8 is a pre-release (build of 2 December): this exact build must be kept.
- The measures use the reference DEM that also serves in the adjustment; only an ICESat-2 validation will tell whether the 4 to 6 m are real.
- The GCP error was measured with cameras adjusted on that same DEM.
