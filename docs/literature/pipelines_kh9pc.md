# KH-9 PC: published pipelines and comparison with our tests

Status on 3 December 2026. The "recipe" campaign was still running.

## 1. Summary

- KH-9 PC stereo processing pipelines already exist. In the search carried out, none is public, complete and mature at once.
- The blocking observed with ASP 3.7.0 (`velocity` and `motion_compensation_factor` frozen at zero) matches a limit that the ASP release notes give as lifted in the development version.
- Our best DEMs (NMAD 4.1 to 4.5 m) are of the same order as the published figures, without being directly comparable.
- The most promising lead from the literature: replace the corner GCPs with GCPs from automatic matching with a recent satellite image.

## 2. Existing pipelines

| Pipeline | Content | Stated accuracy | Status |
|---|---|---|---|
| [ASP KH-9 example](https://stereopipeline.readthedocs.io/en/latest/examples/historical.html) (§ 8.34) | OpticalBar camera, `bundle_adjust`, stereo, `dem2gcp`, CSM conversion, `jitter_solve` | NMAD of about 7 m on stable terrain (120 to 150 m before CSM and jitter) | public, "experimental", needs the latest build |
| [Ghuffar et al. 2023](https://tc.copernicus.org/articles/17/1299/2023/) | panoramic model of [CoSP](https://arxiv.org/abs/2201.07756), automatic GCPs (SuperGlue on Landsat 7, AW3D30 heights), SGM, affine 3D registration by tiles | NMAD 3.4 to 3.5 m, 95 % within 16–20 m | no public code found |
| [Ramzan and Ghuffar 2026](https://tc.copernicus.org/articles/20/5993/2026/) | CoSP, GCPs by LightGlue on Sentinel-2, 7 pairs (Hindu Kush) | not noted | glaciological application |
| [uw-cryo/declass_stereo](https://github.com/uw-cryo/declass_stereo) | ASP chain: OpticalBar camera, 3D registration on a DEM, adjustment of the extrinsics then the intrinsics | no figures in the README | pilot study |
| [hipp](https://github.com/dshean/hipp) | preprocessing only: scan stitching, fiducial detection, spline rectification | not applicable | missions 1201 to 1219 |
| [sPyMicMac](https://github.com/iamdonovan/spymicmac) | processing of KH-9 and aerial images with MicMac | not noted | support of the panoramic camera not confirmed |

The ASPy chain of [Dehecq et al. 2020](https://www.frontiersin.org/journals/earth-science/articles/10.3389/feart.2020.566802/full) concerns the KH-9 mapping camera, not the panoramic camera.

## 3. Campaigns compared

All are on the Iceland strip `D3C1216-200533`, images 014 to 016, in sub16, under `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/`.

| Folder | Question | Details |
|---|---|---|
| `stereo_test/` | which settings unblock the adjustment? | [2026-12-02_bundle_adjust_settings.md](../reports/2026-12-02_bundle_adjust_settings.md) |
| `strip_test/` | does processing the whole strip cover more ground at equal accuracy? | `strip_test/report/rapport.md` |
| `recipe_test/` | which recipe to freeze, is it repeatable? | [2026-12-03_recipe.md](../reports/2026-12-03_recipe.md) |

## 4. Comparison

### 4.1 OpticalBar parameters frozen in 3.7.0

Finding of our tests: in 3.7.0, `velocity` and `mcf` stay frozen if they start from zero. Seeding them with a non-zero value, or switching to 3.8 alpha, unblocks step 6.

The [unreleased ASP release notes](https://stereopipeline.readthedocs.io/en/latest/news.html) state: "Intrinsics are now optimized directly, as the provided values, rather than as multiplicative factors, so a parameter seeded at zero, such as optical bar velocity or lens distortion, can be solved".

The `lab` pipeline (`scripts/stereo/steps/camera_init.py`) uses the camera file of the development documentation (`velocity = 0 0 0`), while it ran with 3.7.0. Seeding thus works around a limit fixed since.

Other changes of the development version that affect our chain:

- GCPs no longer inherit the robust cost function of `--heights-from-dem` when `--gcp-robust-threshold` is not given;
- fix of the joint rotation of the start and end scan poses;
- `velocity` can be shared by all cameras (`--intrinsics-to-share velocity`) and each OpticalBar parameter can be freed separately;
- new option `--ip-match-radius`;
- `dem2gcp` gets the GCP position by intersecting the rays with the DEM, and gains the `--gcp-vertical-sigma` option.

### 4.2 Recipe, step by step

| Step | ASP example | Our pipeline and tests |
|---|---|---|
| Initial camera | `f` = 1.52, pitch 7 µm × 16, `velocity` and `mcf` at zero | identical |
| First adjustment | corner GCPs, `other_intrinsics`, height uncertainty 10,000 m | settings taken over; frequent divergences, especially on the 57 % pairs |
| Adjustment with dense GCPs | all parameters free, none shared, `--gcp-robust-threshold` | σ 50 m and h 150 m in seeded 3.7.0; freezing focal length and optical center does not degrade |
| CSM and `jitter_solve` | GCP σ ≈ 50, h 150, anchors 75, position 2000 m; to iterate | one run (`j01_c24`) with these values, without iteration |
| Strip | dense matches of all overlapping pairs, including F/F and A/A, for `jitter_solve` | joint adjustment tested with `bundle_adjust` (`strip_test/`) |
| Resolution | sub16, then sub4 | sub16 only |

### 4.3 Accuracy

| Result | NMAD (m) | p95 (m) |
|---|---|---|
| Finished recipe runs (2 pairs at 75 %, 2 recipes, 6 DEMs) | 4.1 to 4.5 | 14 to 17 |
| Strip in 3.8, mosaic of 5 pairs | 7.8 | 35 |
| ASP example | ≈ 7 | not given |
| Ghuffar et al. 2023 | 3.4 to 3.5 | 16 to 20 |

The values of the recipe campaign are computed on the `run-diff.tif` files present in `recipe_test/t2` and `t3`; they predate the final report.

These figures **are not directly comparable**:

- our DEMs are at 48 m in sub16; Ghuffar produces DEMs at 5–10 m over Petrov and Passu;
- our reference (GLODEM) serves for the GCPs, the height constraint and the evaluation; Ghuffar evaluates against SPOT-6 and Pléiades DEMs, after registration on a reference DEM;
- the sites and images differ.

### 4.4 CSM and `jitter_solve`

ASP explains that the OpticalBar model leaves a long-wavelength distortion that `bundle_adjust` does not correct, and that `jitter_solve` brings the error from about 120–150 m down to about 7 m.

In our case, the adjustment with dense GCPs already reaches about 4.5 m. In `j01_c24` (3.8 alpha):

| DEM | NMAD (m) | p95 (m) |
|---|---|---|
| Stereo with the cameras converted to CSM | 4.8 | 15.9 |
| After `jitter_solve` | 7.4 | 24.0 |

This is a single run and a single pass: it does not allow a conclusion, but shows no gain.

### 4.5 Strip and mosaic

| | 3.8 control | 3.8 strip |
|---|---|---|
| Share of the F/A area covered (%) | 35 | 74 |
| NMAD of the mosaic (m) | 18.7 | 7.8 |

The strip fails on the criterion of offsets between pairs (up to 26 m in median). The 3.8 control is itself poor (9 m and 78 m NMAD per pair at step 7, against 4.4 m in seeded 3.7.0).

Ghuffar mosaics successive pairs and reports about 5.5 m NMAD against AW3D30 between −45° and 30° of scan angle, with an overlap between successive images of about 3 % at nadir.

## 5. To try, in order of priority

1. **Automatic GCPs** by matching with Sentinel-2 or Landsat, instead of the USGS corners. Targets the divergences of step 3.
2. **Full chain on a recent ASP build with `--gcp-robust-threshold`.** The change in GCP weighting may be related to the poor 3.8 controls (untested hypothesis). Runs `c22` and `c23` showed no gain, but started from cameras and GCPs produced in 3.7.0.
3. **`--intrinsics-to-share velocity`**: the velocities obtained vary a lot from run to run.
4. **Registration of each DEM before `dem_mosaic`**, against the offsets between pairs.
5. **Check of the preprocessing**: if the images are not rectified on the film fiducials, `hipp` offers it.

The CSM and `jitter_solve` steps (7 to 9 of the `lab` diagram) do not seem a priority in view of `j01_c24`.

## 6. Limits of this comparison

- Short search. No KH-9 PC work on Iceland, nor any study of repeatability or of joint adjustment of a strip, was found, which does not prove they do not exist.
- Read in full text: the KH-9 section of ASP, the beginning of the release notes and most of Ghuffar et al. 2023.
- Known from automatic summaries: Ramzan and Ghuffar 2026, `declass_stereo`, `hipp`, sPyMicMac.
- The full CoSP paper could not be loaded.
- The release notes cited describe an unreleased version, which may change.
