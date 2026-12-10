# KH-9 PC: step 3 under random match draws

Campaign `step3_matches` of 9 December 2026: code and protocol in [experiments/2026-12-09_step3_matches/](../../experiments/2026-12-09_step3_matches/README.md), outputs and generated report (`report/report.md`, `figures/`) under `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/step3_matches/`. Iceland strip `D3C1216-200533`, images 014 to 016 (6 images, 5 F/A pairs), sub16, ASP 3.8. It answers the questions left open by [step 3 robustness](2026-12-09_step3_robustness.md) §6; the third one (one velocity per camera) was dropped, because ASP can only share the velocity across all the images.

## 1. Summary

- **The step 3 recipe is robust to the random draw of the matches**: it succeeds on 9 draws out of 9, 8 of them random. Across draws the worst pair stays at NMAD 8.7 to 9.1 m and p95 19.6 to 21.8 m. The `step3_test` failure (1 run out of 3) is not reproduced.
- **The match filter is adopted in step 3**: it never fails, and it lowers the worst p95 on 8 draws out of 9 (criterion: 7). The gain is small: 1 to 2 m on the worst p95, 0.05 m on the mean NMAD.
- **Heights from `masked_ref_dem` break the adjustment on their own**: 9 failures out of 9, velocities from 2 to 78 km/s. Step 3 keeps the unmasked `ref_dem`.
- **Removing the GCPs on unstable terrain or at height 0 is harmless and useless**: 9 successes, measures within 0.1 m of the recipe.
- **The reference-free check agrees with the quick measure on all 36 runs**: every failed run has a flagged image, no successful run has one.

## 2. Protocol

Full protocol and decision criteria, fixed before the runs: campaign [README](../../experiments/2026-12-09_step3_matches/README.md).

- **Inputs**: steps 0 to 2 of the reference pipeline (`configs/iceland_D3C1216-200533.toml`), and the dense matches of its step 4 for the quick measure.
- **Match draws**: all the overlapping images are matched once per draw on the initial mapprojected images (`--ip-per-image 100000 --ip-inlier-factor 1000`). Draw 0 uses the deterministic `kmeans` matcher; draws 1 to 8 the default, which switches to the non-deterministic `kdtree` above 25,000 points. The random draws share 72 % of their matches with draw 0 (about 29,000 matches in 9 match files per draw).
- **Match filter** (`matches.filter_matches_on_ground`, V7 of `ba_test`): in the images mapprojected onto the seed DEM, a match is removed if its ground offset departs from the median offset of its 30 neighbours by more than 5 NMAD. It keeps 78 % of draw 0 and 69 to 70 % of the random draws: 73 to 87 % on the F/A pairs, 51 to 66 % on the F/F and A/A pairs. Its threshold is 700 m in median (281 m to 32 km).
- **Variants**, each adjusted on every draw from the initial cameras with the step 3 options of the pipeline:

| Variant | Matches | Heights from | GCPs |
|---|---|---|---|
| `recipe` | raw | `ref_dem` | all |
| `filtered` | filtered | `ref_dem` | all |
| `masked_heights` | raw | `masked_ref_dem` | all |
| `stable_gcps` | raw | `ref_dem` | without those on unstable terrain or at height 0 |

- **Evaluation**: the step 4 dense matches of each pair, triangulated with the adjusted cameras, against `masked_ref_dem`. A pair passes if NMAD ≤ 20 m and p95 ≤ 100 m; a run succeeds if its 5 pairs pass. Next to it, the reference-free check per image (median residual, velocity, `mcf`).

## 3. Results

Passing pairs out of 5:

| Variant | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| `recipe` | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| `filtered` | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| `stable_gcps` | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| `masked_heights` | 0 | 2 | 1 | 2 | 3 | 0 | 1 | 0 | 2 |

Median over the 9 draws, per pair (NMAD / p95, m):

| Pair | `recipe` | `filtered` | `stable_gcps` | `masked_heights` |
|---|---|---|---|---|
| F014_A014 | 4.8 / 16.3 | 4.7 / 15.5 | 4.7 / 15.5 | 9.4 / 69 |
| F014_A015 | 5.2 / 18.2 | 5.3 / 17.7 | 5.2 / 17.5 | 9.7 / 231 |
| F015_A015 | 5.9 / 21.3 | 5.7 / 19.5 | 5.8 / 20.7 | 29 / 624 |
| F015_A016 | 8.8 / 19.6 | 8.6 / 19.2 | 8.6 / 19.2 | 207 / 901 |
| F016_A016 | 5.8 / 17.0 | 6.0 / 17.2 | 5.9 / 16.9 | 69 / 921 |

### 3.1 The recipe (question 1)

**Robust**, by the criterion fixed beforehand (9 successes out of 9). With 8 random draws, a failure rate of 1 in 3 would have shown at least once with a probability of 96 %. The spread between draws is of the order of the multi-threading noise: mean NMAD of the 5 pairs 6.06 to 6.19 m, velocities 4.38 to 4.63 km/s, median residuals 0.10 to 0.12 px.

The `step3_test` failure is not explained by the draw alone, but the inputs changed since then: GCPs from the pipeline's own step 2 (obalog and SIFT on the equalized ESRI ortho), initial cameras from its step 1.

### 3.2 The filter (question 2)

Neither variant ever fails, so the decision rests on the worst p95 of the 5 pairs:

| Draw | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| `recipe` | 19.6 | 21.2 | 21.4 | 21.4 | 21.1 | 21.8 | 21.7 | 20.3 | 21.3 |
| `filtered` | 19.6 | 19.1 | 20.5 | 19.3 | 19.5 | 20.7 | 20.3 | 20.6 | 19.3 |

Lower on 8 draws out of 9 (equal on draw 0, 0.4 m higher on draw 7): **adopted**. The effect is a slightly shorter tail, mostly on F015_A015, not a better accuracy: the mean NMAD goes from 6.13 to 6.08 m, within the multi-threading noise. It costs under a minute per strip and needs no adjusted camera, which makes it a cheap safeguard on strips with more wrong matches than this one.

### 3.3 The cleaning (question 3)

- **`masked_heights` breaks the adjustment**: it fails on the 9 draws where `recipe` succeeds (criterion: 2). The velocities leave the 3–6 km/s range on 2 to 6 images per run (2.1 to 78 km/s), most often F015, F016 and A016, and the worst p95 reaches 212 m to 160 km. A likely cause, not checked: with `--heights-from-dem`, the tie points on masked terrain lose their height constraint, which frees enough of the geometry for the velocity to run away.
- **`stable_gcps` is harmless**: no failure, measures within 0.1 m of NMAD of `recipe`. Removing these GCPs (8 % on A014, as in `ba_test`) changes nothing, in either direction.

This settles V1 of `ba_test`: its failure came from the masked heights, not from the GCP removal.

### 3.4 Reference-free check

| Quick measure | an image flagged | no image flagged |
|---|---|---|
| a pair fails | 9 | 0 |
| all pairs pass | 0 | 27 |

All the failures here are gross (`masked_heights`), which the check already caught in `ba_test`; this campaign has no moderate failure to test its known blind spot (good NMAD, p95 above 100 m).

## 4. Decisions

- **Step 3 of the pipeline** now matches on its own (`bundle_adjust --num-iterations 0`, outputs in `03_bundle_adjust/matches/`), filters the matches (`03_bundle_adjust/filtered_matches/`, with `stats.csv`), then adjusts from the filtered matches (`--match-files-prefix`). The matching options moved to `BundleAdjustSettings.match_options`. The existing sub16 outputs predate this change.
- **Kept as is**: heights from `ref_dem` at step 3, all the GCPs, refine (which keeps `masked_ref_dem`: its dense GCPs hold the geometry).
- **Robustness to the match draw** is no longer an open question on this strip.

## 5. Limits

- **One strip.** Robustness to the draw is shown on 6 images with dense ortho GCPs; a strip with fewer GCPs (sea, cloud, snow) may be more sensitive.
- **Optimistic measures**: `masked_ref_dem` also constrains the adjustment; see the evaluation strategy in [docs/README.md](../README.md).
- **Iceland-specific check**: the ranges of velocity and `mcf` come from this strip.

## 6. Next steps

- **Sub8**: the full chain with this recipe at 1/8 resolution is running (`configs/iceland_D3C1216-200533_sub8.toml`). Its first attempt failed in `gcp_gen`: the homography inlier threshold of ASP is 200 px whatever the resolution, while it must absorb the error of the initial cameras, a ground distance. It is now set on the ground (`GcpSettings.inlier_threshold_m`, 2400 m, i.e. 200 px at sub16, 400 px at sub8). The second attempt showed that SIFT itself degrades at sub8: its share of homography inliers falls from 12–16 % at sub16 to under 2 % (RANSAC fails on F015), while obalog keeps 34–36 % (44–48 % at sub16) and gives about twice the sub16 GCPs on its own. The sub8 configuration uses obalog only.
- **Other strips**, starting with the Alps strip under preparation.
