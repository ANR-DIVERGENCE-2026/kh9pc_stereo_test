# KH-9 PC bundle adjustment: results so far

> **Note (3 December 2026):** superseded. These results predate the finding that `velocity` and `motion_compensation_factor` stay frozen at zero in ASP 3.7.0, see [2026-12-02_bundle_adjust_settings.md](2026-12-02_bundle_adjust_settings.md). Current state: [../README.md](../README.md).

Status on 2026-12-01: **bundle adjustment is not yet reliable.** In the latest pipeline run, one pair is good, one is usable but suspicious, and three failed.

## Setup

- Mission D3C1216-200533, Iceland: forward (F) and aft (A) frames 014–016, downsampled by 16.
- Ames Stereo Pipeline 3.7.0, build 2026-06-08.
- Each stereo pair is adjusted on its own (pairs: F/A footprint overlap above 50 %).
- Outputs: `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/stereo2/03_bundle_adjust/{pair_id}/`
- The `bundle_adjust` options follow the ASP KH-9 example. The height constraint is the **unmasked** `ref_dem` (`--heights-from-dem`, uncertainty 10000 m).

## Latest pipeline run

| Pair | Overlap | Convergence (median) | Median residual (px) | Corner GCP residual, median / max (px) | Observations kept | Verdict |
|---|---|---|---|---|---|---|
| A015_F014 | 75 % | 21.5° | 0.12 | 33 / 60 | 2975 / 3601 | Good |
| A016_F015 | 75 % | 21.2° | 0.12 | 92 / 169 | 2975 / 3558 | To be checked |
| A014_F014 | 57 % | 15.5° | 0.37 | 1012 / 1722 | 1168 / 4040 | Failed |
| A015_F015 | 57 % | 29.9° | 0.44–0.55 | 1386 / 3043 | 774 / 3737 | Failed |
| A016_F016 | 57 % | 14.5° | 0.36–0.44 | 551 / 1700 | 1685 / 3563 | Failed |

One sub16 pixel is about 12 m on the ground.

Camera displacement from the initial `cam_gen` position (forward / aft camera, km):

| Pair | Horizontal | Vertical |
|---|---|---|
| A015_F014 | 34.7 / 38.7 | 0.2 / 3.1 |
| A016_F015 | 6.8 / 69.9 | 2.6 / 13.7 |
| A014_F014 | 84.9 / 33.1 | 128.4 / 106.9 |
| A015_F015 | 250.8 / 67.8 | 245.1 / 152.8 |
| A016_F016 | 53.8 / 24.3 | 70.6 / 16.2 |

## How to judge a run

Empirical values from a small number of runs on this dataset:

| Check | Good runs | File in `ba/` |
|---|---|---|
| Corner GCP residual, median (**most telling**) | 25–44 px (A016_F015: 92) | `run-final_residuals_pointmap.csv`, lines ending `# GCP`, 4th column |
| Vertical camera displacement | below 4 km | `run-camera_offsets.txt` |
| Median residual | about 0.12 px | `run-final_residuals_stats.txt` |
| Median convergence angle | 16–22° | `run-convergence_angles.txt` |

- The convergence angle alone is not enough: failed runs can show plausible values (A014_F014: 15.5°).
- The mean residual (about 20–30 px) is high even in good runs.
- The overlay plot (`plots/pair_sub16.png`) is too coarse to show errors of a few hundred metres.

## Caveats on the two 75 % pairs

**A015_F014**

- Its statistics match an earlier manual run of the same pair (2026-11-02: 21.6°, 0.12 px, corners 44 px).
- The forward and aft orthoimages on the blurred DEM differ by about 160 m (median of 42 windows). The share due to DEM blur is unknown.

**A016_F015**

- The relative geometry is good, but the cameras moved very differently: about 2 km (F) and 70 km (A) towards the top of the image, against 34 and 38 km for A015_F014. The whole pair seems shifted along the orbit.
- The two cameras differ by about 16 km in altitude, which is not realistic.
- Scatter of tie point heights against `ref_dem` is larger than for A015_F014 (NMAD about 820 m against 465 m). The median difference is −14 m (+42 m for A015_F014).

For both pairs, absolute position and height are not validated by a stereo DEM yet. `speed` and `motion_compensation_factor` stay at 0 in the solutions inspected, so scan distortion is probably not corrected.

## Tests on the failures

All the tests below were run outside the pipeline outputs; their files were not kept.

| Test | Result |
|---|---|
| Height constraint = masked DEM (earlier pipeline runs) | 3 of 3 pairs failed (A014_F014, A015_F014, A015_F015) |
| A014_F014, unmasked `ref_dem`, no position limit | 2 good out of 4 (including the pipeline run above) |
| A014_F014, DEM of the 2026-11-02 run | 1 good out of 1 |
| A014_F014, `--camera-position-uncertainty 100000,5000`, new tie points | 3 good out of 3 |
| A015_F014, same limit, new tie points | 1 good out of 1 |
| Same limit, reusing the tie points of failed runs (A014_F014, A015_F015) | 0 good out of 2 |
| `forward_tilt` = ±10° in the sample camera | `cam_gen` camera positions unchanged |

## What we understand

- **Results vary between runs with identical inputs.** The ASP help states that the default `kdtree` matcher, used above 25000 features, is not deterministic.
- **The ASP version and the zero intrinsics do not explain the failures:** the 2026-11-02 run succeeded with the same build and the same zero values.
- **The effect of the DEM mask is not established**, given the run-to-run variation.
- **Tie points are mostly coherent** (75–78 % agree with their neighbours within 300 m, pairs A014_F014 and A015_F015), but failures persisted when a failed run's tie points were reused.
- **Overlap seems to matter:** in the latest run both 75 % pairs converged and all three 57 % pairs failed. A014_F014 (57 %) can still succeed, so low overlap does not prevent success.
- **Working hypothesis (not proven):** the initial cameras are too far from the solution. In good solutions of A014_F014 and A015_F014, each camera moves 34–39 km from its `cam_gen` position, and convergence rises from about 6° to 16–22°. The solver may then fall into a wrong solution.

## Comparison with references

References: [ASP KH-9 example](https://stereopipeline.readthedocs.io/en/latest/examples/historical.html#declassified-satellite-images-kh-9) and `dev/shean_kh9pc.sh`.

- The `bundle_adjust` solver, matching and outlier options are the same as in the script.
- Both pair forward frame n with aft frame n+1 (documentation: F040/A041; script `bundle_adjust`: F012/A013). These correspond to our 75 % pairs. The script's stereo loop combines all F and A images.
- Neither sets or limits the initial camera position at this step. The documentation limits it only later, in `jitter_solve`.
- The script passes `$sample_tsai_fwd` to `cam_gen`, but its definition is commented out.
- The script declares a camera extrinsics file and never uses it.
- The script warns that a height uncertainty of 10000 m may leave strips with large vertical offsets.

## Next steps (none applied yet)

1. Rerun A016_F015 and compare the two solutions (keep the current folder under another name).
2. Raise the overlap threshold in `scripts/stereo/pairs.py` from 50 % to 70 %. With the current six images, only A015_F014 and A016_F015 remain, and A014 and F016 are no longer used.
3. Run stereo on the good pairs and difference the DEMs against the reference on stable terrain.
4. Test `--camera-position-uncertainty 100000,5000` and `--flann-method kmeans`.
5. Test a better initial position with `cam_gen --camera-center-llh` and `--cam-ctr-weight`.
6. Ask the script's author for the sample camera file, the extrinsics file, and whether they saw unstable results.

Note: the existing `ref_dem` was built before `init` started cropping it to the pair intersections. Rerunning `init` with overwrite would change its extent.
