# KH-9 PC: robustness of the step 3 adjustment

Campaign `ba_test` of 7 and 8 December 2026, under `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/ba_test/` (code, README and generated report in French there). Iceland strip `D3C1216-200533`, images 014 to 016 (6 images, 5 F/A pairs), sub16, ASP 3.8 (build of 2 December). It follows `step3_test`, where the current recipe (setting C) failed in 1 run out of 3. The plan came from [methods/generic_chain.md](../methods/generic_chain.md) §5 and §6.

The last section gives the full-chain results of `step3_test` phase 3, run at the same time.

## 1. Summary

- **The current recipe (one bundle adjustment with `other_intrinsics`) passes 25 runs out of 25** once the matches are frozen, including half of the GCPs removed, an edge image left with 25 GCPs and initial cameras shifted by 5 km. The `step3_test` failure was probably a bad random draw of matches. Robustness to the draw itself is not tested yet.
- **Constraining heights with the masked reference DEM and dropping the GCPs on unstable terrain breaks the adjustment**: 1 run out of 25 passes, with velocities of 10 to 70 km/s. Step 3 must use `ref_dem`, as the pipeline already does.
- **Sharing one velocity across the 6 images is wrong**: 11 to 12 runs out of 25. In the successful solutions, the forward images get a velocity about 5 % higher than the aft images.
- **Two passes (extrinsics, then intrinsics) improve the NMAD of the hardest pair but lengthen the tail** (p95 up to 220 m). Three passes diverge outright.
- **Filtering the matches against the seed DEM before the adjustment** removes 12 to 42 % of the matches. It matches the recipe here (25/25) with a slightly shorter tail on the 5 km shift; the perturbations were not hard enough to separate the two.
- **The reference-free check catches every gross failure, with no false alarm, but misses 14 moderate ones** (good NMAD, p95 above 100 m).
- **Full chain**: from the step 3 of `step3_test`, the refine step brings the mosaic from NMAD 6.4–6.7 m to 4.3 m (p95 18–19 m to 13.4 m) on 74 % of the F/A area, identically for the two step 3 runs. Refine is still needed.

## 2. Protocol

**Shared inputs.**
- **GCPs**: the `eq_union` set of `step3_test` (`gcp_gen` on the ESRI ortho), σ 30 m, 2,125 to 5,809 per image.
- **Initial cameras**: `camera-init` of `strip_test`.
- **Common settings**: height uncertainty 150 m, `--gcp-robust-threshold 3`, 250 iterations.
- **Frozen matches**: matches computed once on the initial mapprojected images (`--flann-method kmeans`, `--ip-per-image 100000`, `--ip-inlier-factor 1000`) and read by every run, with no subsampling. With 100,000 points, ASP's default `auto` method switches to the non-deterministic `kdtree`, so in `step3_test` every run had its own matches. This removes that source of variation between runs.

**Variants.**

| Variant | Content |
|---|---|
| V0 | current recipe: one adjustment, `--intrinsics-to-float other_intrinsics`, heights from `ref_dem`, all GCPs |
| V1 | V0 with "cleaned" inputs: heights from `masked_ref_dem`, GCPs on unstable terrain or at height 0 removed |
| V2 | 2 passes: extrinsics only (outliers above 1000 px), then `velocity motion_compensation_factor final_pose` from the outlier-filtered matches of pass 1, `--remove-outliers-params '75 3 5 20'` |
| V3 | V2 + `--intrinsics-to-share velocity` |
| V4 | V2 + `--camera-position-uncertainty 5000,5000` |
| V5 | V3 + V4 |
| V6 | V0 + `--lon-lat-limit` (footprints + 12 km) and `--elevation-limit` (reference DEM heights ± 500 m) |
| V7 | V0 with the matches filtered against the seed DEM (below) |

**Changes made during the campaign.**
- **Three passes dropped**: V2 to V5 first had 3 passes. Pass 2 freed `velocity` and `mcf` with `final_pose` fixed, and diverged on all 6 images (13 to 62 km/s, |mcf| 0.15 to 0.32). Pass 3 brought back 5 images out of 6. These runs were set aside, and V2 to V5 were rerun with 2 passes.
- **Cleaning removed from V2 to V5**: they were rerun without cleaning once V1 showed that cleaning alone breaks the adjustment.
- **V6 and V7 added**: they test, separately on top of V0, two ideas taken from the `aspy` pipeline for the KH-9 mapping camera.

**V7 match filter.**
- **Principle**: in the images mapprojected onto the seed DEM, a correct match has the ground offset of its 30 neighbours. That offset is the smooth error of the initial cameras plus a parallax proportional to its height error.
- **Rule**: matches whose offset departs from the median of their neighbours by more than 5 NMAD are removed. The threshold is 220 to 490 m depending on the pair.
- **Cameras**: no adjusted camera is needed. The mapprojected and raw match files list the matches in the same order.

**Perturbations.**

| Perturbation | Content |
|---|---|
| full | all inputs |
| half_a, half_b | a random half of each image's GCPs (two draws) |
| edge | A014, at the strip end, keeps only the sparser half of its width: 25 GCPs instead of 2,125 |
| shift | initial camera centres moved 5 km horizontally in a random direction |

V0 on `full` was run twice, to check repeatability.

**Evaluation.**
- **Quick measure**: the dense matches common to all runs are triangulated with the adjusted cameras and compared with the masked reference DEM. A pair passes if its NMAD ≤ 20 m and its p95 ≤ 100 m.
- **Reference-free check, per image**: median residual ≤ 1 px; velocity between 3 and 6 km/s and within 20 % of the strip median; `mcf` of the expected sign (F negative, A positive) with |mcf| between 0.008 and 0.025. These ranges come from Iceland.

## 3. Results

**Pairs passing (out of 5).**

| Variant | full | half_a | half_b | edge | shift | Total | Worst NMAD of passing pairs | Worst p95 of passing pairs |
|---|---|---|---|---|---|---|---|---|
| **V7** | 5 | 5 | 5 | 5 | 5 | **25/25** | 10.3 m | 31 m |
| **V0** | 5 | 5 | 5 | 5 | 5 | **25/25** | 10.4 m | 33 m |
| V4 | 5 | 5 | 5 | 5 | 4 | 24/25 | 7.8 m | 92 m |
| V6 | 5 | 5 | 5 | 5 | 4 | 24/25 | 10.1 m | 41 m |
| V2 | 5 | 5 | 5 | 3 | 4 | 22/25 | 10.6 m | 88 m |
| V5 | 1 | 4 | 4 | 2 | 1 | 12/25 | | |
| V3 | 1 | 4 | 4 | 1 | 1 | 11/25 | | |
| V1 | 0 | 0 | 1 | 0 | 0 | 1/25 | | |

**NMAD / p95 (m) per pair, for the leading variants.**

| Run | A014_F014 | A015_F015 | A015_F014 | A016_F016 | A016_F015 |
|---|---|---|---|---|---|
| V0 full | 6.0 / 16 | 5.0 / 19 | 7.0 / 24 | 7.7 / 18 | 10.4 / 21 |
| V0 edge | 6.1 / 18 | 4.8 / 18 | 6.7 / 20 | 7.5 / 18 | 8.7 / 19 |
| V0 shift | 5.9 / 22 | 5.3 / 23 | 6.0 / 33 | 6.8 / 17 | 6.1 / 19 |
| V7 full | 5.7 / 16 | 4.8 / 16 | 7.3 / 21 | 7.7 / 19 | 9.6 / 21 |
| V7 shift | 5.6 / 18 | 4.8 / 18 | 6.5 / 23 | 7.4 / 18 | 8.1 / 18 |
| V2 full | 6.7 / 41 | 5.4 / 29 | 6.6 / 88 | 7.0 / 22 | 6.7 / 61 |
| V2 edge | 10.6 / 87 | 9.3 / 88 | 10.1 / 218 | 8.6 / 23 | 11.3 / 183 |
| V4 edge | 6.2 / 19 | 4.9 / 19 | 5.5 / 27 | 6.7 / 17 | 5.7 / 18 |
| V4 shift | 6.7 / 48 | 5.2 / 24 | 6.3 / 92 | 7.8 / 23 | 7.9 / 152 |
| V3 full | 21.6 / 1044 | 18.8 / 660 | 21.7 / 2480 | 9.0 / 34 | 8.7 / 286 |

The full table of every run and pair is in `ba_test/report/rapport.md`.

## 4. Findings

### 4.1 The current recipe holds with frozen matches

V0 passes all 25 runs, including the repetition, with NMAD 5 to 10 m and p95 at most 33 m. None of the three perturbations moves it:
- removing half of the GCPs;
- leaving 25 GCPs on one edge of A014;
- starting 5 km off.

The same settings lost A014 in 1 run out of 3 in `step3_test`, where each run drew its own matches. The likely cause of that failure is the match draw. This campaign used a single draw, so whether the recipe survives other draws is the main open question.

### 4.2 Cleaning the inputs breaks the adjustment

V1 passes 1 run out of 25, with every image flagged (velocities of 10 to 70 km/s). It differs from V0 in two ways:
- **Height constraint**: heights come from `masked_ref_dem`, which leaves 37 % of the land without a height constraint, mostly the ice caps.
- **GCPs**: those on unstable terrain or at height 0 are removed, only about 8 % of them (2,125 → 1,953 on A014).

The height constraint is the more likely cause, but the two are not separated. The height constraint holds the scan parameters even on ice whose elevation has changed since the images were taken. The pipeline already uses `ref_dem` for step 3 and keeps every GCP.

### 4.3 One velocity for the whole strip is wrong

V3 and V5 fail in more than half of the runs, and fail silently: no image is flagged.

In the V0 solutions, the forward images converge to 4.55–4.65 km/s and the aft images to 4.25–4.45 km/s. The OpticalBar `velocity` therefore absorbs a camera-specific effect on top of the satellite speed, and a single value for both cameras forces a wrong compromise. Sharing one velocity per camera, forward and aft separately (per-sensor image lists in ASP 3.8), remains a candidate.

### 4.4 Passes: better core, longer tail

**Three passes.** `velocity`, `mcf` and `final_pose` describe the scan motion together. Freeing the first two with `final_pose` fixed diverges: this is the 3-pass result in §2.

**Two passes (V2 and V4).**
- **Better core**: they give the best NMAD on the hardest pair, A016_F015 (5.2 to 7.9 m outside V2 edge, against 6.1 to 10.4 m for V0).
- **Longer tail**: their p95 often reaches 50 to 220 m.
- **Likely cause**: the tight 5 px threshold of pass 2 leaves parts of the images without matches. This has not been checked on the spatial distribution of the points.
- **Camera position uncertainty**: it rescues the edge image (V4 5/5 against V2 3/5).

Neither variant beats V0 overall.

### 4.5 Match filtering

- **V7, filtered matches.** It is equal to V0 on these perturbations, with a slightly shorter tail on the 5 km shift (p95 at most 23 m, against 33 m).
  - **Why it could matter**: the raw matches contain 12 to 42 % outliers per image pair, 25 to 42 % between images of the same camera. The adjustment keeps most of them, since `--remove-outliers-params '75 3 1000 1000'` only drops errors above 1000 px (about 12 km on the ground at sub16), and the robust cost only damps them.
  - **Why it does not show here**: V0 already passes everything, so there is nothing left for the filter to rescue. Its effect should show with other match draws or harder strips.
- **V6, geographic limits.** It loses A014 on the 5 km shift (414 km/s, residual 8,460 px), which V0 survives. The limits probably reject points that are still badly triangulated at the start. Not worth adopting.

### 4.6 Repeatability

V0 run twice on identical inputs does not give identical cameras: the velocity differs by up to 172 m/s (about 4 %) and the `mcf` by about 2·10⁻⁴, because `bundle_adjust` is multi-threaded. The DEM measures stay within 1 m of NMAD.

The velocity is therefore weakly determined, trading off against the other parameters. A check based on narrow velocity ranges would be fragile.

### 4.7 Reference-free check

Over the 41 runs of this campaign and the 12 of `step3_test`, the check gives:
- **39 correct verdicts and no false alarm**. Every gross failure is caught: V1, `step3_test` A and B, C_2, D_1.
- **14 missed failures**: V3, V5, V2 edge and shift, V4 shift, and D_3. All have a reasonable NMAD and a p95 above 100 m: a local degradation that the adjustment outputs do not show.

It is a safeguard against runaway images, not a pass/fail verdict.

## 5. Full chain from the strip step 3 (`step3_test` phase 3)

Runs C_1 and C_3 of `step3_test` (the setting V0 reproduces) carried through stereo, `dem2gcp`, joint adjustment of the strip with the dense GCPs (σ 50 m, height 150 m) and final stereo. The table gives the mosaic, against the stable terrain of the reference DEM.

| Step 3 run | Chain | Share of the F/A area | Median (m) | NMAD (m) | p95 (m) |
|---|---|---|---|---|---|
| C_1 | direct (step 3 cameras) | 74.0 % | 0.5 | 6.4 | 18.0 |
| C_1 | refined | 73.9 % | 0.3 | 4.3 | 13.4 |
| C_3 | direct | 74.4 % | 0.4 | 6.7 | 18.9 |
| C_3 | refined | 73.8 % | 0.3 | 4.3 | 13.4 |

- **Every pair is kept, and refine improves all five**: NMAD 4.3 to 5.5 m after, against 5.0 to 9.0 m before.
- **Between neighbouring DEMs**, the refined chain mostly reduces the spread: large overlaps fall to an NMAD of 5.1 to 6.8 m with offsets of 1.6 m or less. The one exception is A015_F014 / A016_F015 (36,000 pixels), which stays offset by about 6 m.
- **Comparison with the recipe campaign**: the refined result equals the best chain of the [recipe campaign](2026-12-03_recipe.md) (73.7 %, 4.3 m, 13.3 m). That chain was obtained once, from a hand-picked step 3. Here it is reached from two independent step 3 runs.

## 6. Decisions and next steps

**Step 3 recipe.**
- **Keep**: V0, the current pipeline setting, with heights from `ref_dem` and all GCPs.
- **Do not adopt**:
  - staged passes;
  - one velocity shared by all images;
  - the cleaned inputs;
  - `--lon-lat-limit` and `--elevation-limit`.

**Refine.** It stays in the chain.

**Candidate addition.** The V7 match filter, pending the next campaign. It costs nothing and needs no adjusted camera, but this campaign could not show a gain.

**Next campaign, in `experiments/`, from the outputs of the reference pipeline.**
1. **Several random match draws** (default `--flann-method`), adjusted with V0 and with V7: the robustness test this campaign did not cover, and where V7 should show.
2. **The two parts of the cleaning, separately**: heights from `masked_ref_dem` alone, GCP removal alone.
3. **One velocity per camera** (forward and aft).

## 7. Limits

- **One strip, one ortho source, one match draw.**
- **Optimistic measures**: they use the reference DEM, which also constrains the adjustment.
- **Iceland-specific check**: the ranges of the reference-free check come from this strip.
