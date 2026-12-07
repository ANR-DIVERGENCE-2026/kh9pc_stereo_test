# KH-9 PC → DEM: preliminary test report

Status on 2 December 2026, 17:45. The campaign is ongoing: the conclusions may still change.

## 1. Summary

- The current pipeline DEMs are unusable (NMAD of about 500 m at steps 4 and 7).
- At step 6 (bundle adjustment with dense GCPs), **an NMAD of 4 to 6 m** is reached in two ways:
  - **ASP 3.8 alpha**, with the current pipeline settings (confirmed by a full stereo: 4.2 m);
  - **ASP 3.7.0**, initializing `velocity` and `motion_compensation_factor` (`mcf`) to non-zero values (confirmed by a full stereo: 4.2 m).
- The main cause identified: in 3.7.0, these two parameters of the OpticalBar model stay frozen if they start from zero, which is the case in the pipeline.
- Changing only the weights (GCP sigma, uncertainty on the DEM) is not enough.
- Everything rests on **a single pair** and on a **non-independent** evaluation (see the limits, section 6).

## 2. Protocol

- Pair `D3C1216-200533A015_F014` (left F014, right A015), images downsampled by 16.
- Inputs taken from the existing pipeline (`.../iceland-pc/stereo2`, unchanged).
- Everything is in `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/stereo_test/`, run through Slurm (16 CPUs, 78 GB per job).
- Versions: ASP 3.7.0 (installed) and ASP 3.8.0-alpha of 2 December 2026 (build 75b961463, installed in `stereo_test/tools/asp38`).

Two measures are used, both on stable terrain (difference to the masked reference DEM):

| Measure | Principle | Use |
|---|---|---|
| Quick | triangulation of about 25,000 matched points with the tested cameras, without reoptimization (ASP 3.7.0 in all cases) | all runs |
| Full stereo | mapprojection, `parallel_stereo`, `point2dem` at 48 m, `geodiff` | confirmation of a few runs |

`NMAD` measures the robust spread. `p95` is the value below which 95 % of the absolute errors lie: it reveals the parts of the strip that diverge.

## 3. Results

### 3.1 References

| Run | Cameras | NMAD (m) | Median (m) | p95 (m) |
|---|---|---|---|---|
| `e00_init` | initial (step 2) | 25,443 | 120,394 | 140,125 |
| `e01_ba` | pipeline step 3 | 478 | 82 | 1072 |
| `e02_gcpba` | pipeline step 6 | 441 | −217 | 1458 |

Full stereos of the pipeline: 531 m NMAD at step 4, 501 m at step 7.

### 3.2 Step 3 (corner GCPs)

Same settings as the pipeline, with the sparse matches reused. The seeding gives an along-track velocity (in m per scan) and the same `mcf` to both cameras.

| Run | ASP | Seeding (velocity; mcf) | NMAD (m) | p95 (m) |
|---|---|---|---|---|
| `a00` | 3.7 | none | 424 | 1083 |
| `a10` | 3.7 | 7000; 0 | 574 | 1295 |
| `a11` | 3.7 | 0; +0.02 | 832 | 1662 |
| `a12` | 3.7 | 0; −0.02 | 474 | 881 |
| `a13` | 3.7 | 7000; +0.02 | 2033 | 22,611 |
| `a14` | 3.7 | 7000; −0.02 | 2717 | 21,936 |
| `a15` | 3.7 | −7000; +0.02 | 313 | 805 |
| `a16` | 3.7 | 1; 0.0001 | 353 | 739 |
| `a01` | 3.8 | none | 184 | 520 |
| `a17` | 3.8 | 7000; −0.02 | 96 | 415 |
| `a18` | 3.8 | 7000; +0.02 | **67** | 390 |

Full stereo of `a18`: NMAD 85 m, p95 493 m.

- 3.8 is clearly better, but step 3 alone does not give a usable DEM.
- In 3.7, seeding is unstable at this step and can make the adjustment diverge.
- The velocities obtained (from 13 to over 100 km when they move) are hardly plausible: the corner GCPs seem to constrain them poorly.

### 3.3 Step 6 (dense GCPs)

Starting point: the cameras of pipeline step 3 and the `dem2gcp` GCPs. "σ" is the GCP sigma, "h" the uncertainty of `--heights-from-dem`. The pipeline uses σ = 5 m and h = 10 m.

| Run | ASP | Settings | Seeding | NMAD (m) | p95 (m) |
|---|---|---|---|---|---|
| `c00` | 3.7 | pipeline | no | 476 | 980 |
| `c01` | 3.7 | σ50 h150 | no | 80 | 4106 |
| `c02` | 3.7 | σ12 h250 | no | 161 | 2791 |
| `c03` | 3.7 | σ5 h250 | no | 667 | 1103 |
| `c04` | 3.7 | σ50 h150, fixed GCPs | no | 35 | 3381 |
| `c05` | 3.7 | σ50 h150, fixed GCPs, robust threshold 10 | no | 140 | 333 |
| `c06` | 3.7 | σ50 h150, robust threshold 10 | no | 76 | 4162 |
| `c07` | 3.7 | σ50 h150, `other_intrinsics` | no | 89 | 3908 |
| `c08` | 3.7 | σ50 h150 | 7000; −0.02 | **5.7** | 18 |
| `c09` | 3.7 | σ50 h150 | 7000; +0.02 | **4.6** | 15 |
| `c10` | 3.7 | σ50 h150, fixed GCPs, robust threshold 10 | 7000; −0.02 | 10.5 | 23 |
| `c11` | 3.7 | as `c10` | 7000; +0.02 | 10.5 | 23 |
| `c12` | 3.7 | pipeline (σ5 h10) | 7000; +0.02 | 9.3 | 35 |
| `c13` | 3.7 | σ50 h150, fixed optical center | 7000; +0.02 | **4.5** | 15 |
| `c14` | 3.7 | σ50 h150, `other_intrinsics` (fixed focal length and center) | 7000; +0.02 | **4.6** | 15 |
| `c15` | 3.7 | σ50 h150 | 7000; −0.02 (F), +0.02 (A) | 4.6 | 14 |
| `c16` | 3.7 | σ50 h150 | 7000; 0 | 30 | 131 |
| `c17` | 3.7 | σ50 h150 | 0; +0.02 | 367 | 1028 |
| `c18` | 3.7 | σ50 h150 | 1; 0.0001 | **4.6** | 15 |
| `c19` | 3.7 | pipeline (σ5 h10), `other_intrinsics` | 1; 0.0001 | 25 | 127 |
| `c24` | 3.7 | σ50 h150, `other_intrinsics` (recommended combination) | 1; 0.0001 | **4.5** | 15 |
| `c20` | 3.8 | pipeline | no | **4.5** | 14 |
| `c21` | 3.8 | σ50 h150 | no | **4.5** | 14 |
| `c22` | 3.8 | σ50 h150, `--gcp-robust-threshold 3` | no | 5.7 | 16 |
| `c23` | 3.8 | σ50 h150, `--gcp-robust-threshold 100` | no | 5.8 | 16 |

Full stereos, over 1.09 million pixels:

| Run | NMAD (m) | Median (m) | p95 (m) |
|---|---|---|---|
| `d01` (cameras of `c20`, 3.8) | **4.2** | 0.0 | 16 |
| `d03` (cameras of `c09`, seeded 3.7) | **4.2** | −0.3 | 16 |
| `d04` (cameras of `c14`, seeded 3.7, fixed focal length and center) | **4.3** | 0.0 | 17 |

Seeding is enough to unblock step 6 even with the pipeline weights (`c12`), but the relaxed weights (`c09`) give a result about twice as good.

### 3.4 Camera parameters obtained

| Run | velocity F / A (m) | mcf F / A | f F / A | optical center column F / A (nominal: 10,695) |
|---|---|---|---|---|
| `c08` (3.7) | 5430 / 4251 | −0.0131 / +0.0156 | 1.532 / 1.529 | 11,460 / 11,108 |
| `c09` (3.7) | 4812 / 4242 | −0.0135 / +0.0154 | 1.527 / 1.527 | 12,290 / 10,310 |
| `c10` (3.7) | 8957 / 8703 | −0.0133 / +0.0152 | 1.563 / 1.565 | 10,008 / 6967 |
| `c20` (3.8) | 4848 / 4520 | −0.0140 / +0.0149 | 1.531 / 1.533 | 11,785 / 10,131 |
| `c21` (3.8) | 4827 / 4246 | −0.0135 / +0.0153 | 1.529 / 1.528 | 11,437 / 10,514 |
| `c22` (3.8) | 7920 / 7569 | −0.0141 / +0.0153 | 1.559 / 1.561 | 11,684 / 8498 |
| `c13` (3.7) | 4435 / 4426 | −0.0137 / +0.0150 | 1.523 / 1.526 | fixed |
| `c14` (3.7) | 4290 / 4572 | −0.0138 / +0.0151 | fixed at 1.52 | fixed |

- **Focal length and optical center can be frozen without loss** (`c14`): the parameters are then consistent between the two cameras.
- **`mcf` is stable** from run to run, with opposite signs for the forward and aft cameras, whatever the starting sign.
- The velocity (4 to 9 km) has the right order of magnitude, but **it varies with `f`**.
- **The optical center is not constrained**: it varies by several thousand pixels between runs with similar errors. These parameters probably compensate each other and must not be interpreted physically.

## 4. What works / what does not

| Idea tested | Verdict |
|---|---|
| Seed `velocity` and `mcf` before step 6 (3.7) | works, confirmed by full stereo |
| Switch to ASP 3.8 alpha at step 6 | works |
| Tiny seeding (velocity 1 m, `mcf` 0.0001) | works as well: only a non-zero value matters |
| Seed only one of the two parameters | not enough (velocity alone: 30 m; `mcf` alone: 367 m) |
| Freeze focal length and optical center (with seeding) | works |
| Relax only the weights in 3.7 (σ50, h150) | not enough: the east end of the strip stays several km off |
| Tight σ (5 m) with relaxed h | does not work |
| Fixed GCPs | not enough without seeding; with seeding, worse than free GCPs |
| Robust threshold at 10 | without seeding: no gain or a trade-off, never enough |
| `--gcp-robust-threshold` (3.8) | no gain |
| Seeding at step 3 (3.7) | unstable |

## 5. Figures

In `stereo_test/`:

- `report/figures/ddem_comparison_D3C1216-200533A015_F014.png`: pipeline steps 4 and 7 against the full stereos of the runs, common scale of ±50 m;
- `report/figures/dh_points_overview_D3C1216-200533A015_F014.png`: quick measure of all runs;
- `runs/d*/dem.png`: DEM and difference of each full stereo;
- `runs/<run>/dh_points.png`: map of the quick measure of one run.

The errors of the failed runs are structured (bands and arcs along the swath), which points to the camera model rather than correlation noise.

## 6. Limits

- **Non-independent evaluation**: the reference DEM serves for the GCPs, the height constraint and the evaluation. An NMAD of 4 m is probably optimistic.
- **Matches partly reused** in the quick measure, which says nothing about areas without matches.
- **A single pair and a single resolution** (sub16). The seeding values were not tested elsewhere.
- **Mixed chain**: the step 6 runs, including in 3.8, start from cameras and GCPs produced with 3.7.
- **Repeatability**: at step 3, two close runs differ by about 50 m (`e01` and `a00`). It was not measured at step 6.
- **ASP 3.8 is an alpha version**; if it is adopted, this archive must be kept.
- **Full DEM**: there are holes left in the DEM of `c20` (around 670–690 km and 735–750 km in easting), not analysed. Between 760 and 790 km, the difference is noisier.

## 7. Ongoing and to do

| Task | Status |
|---|---|
| `j01`: CSM conversion of the `c24` cameras, stereo, `dem2gcp`, `jitter_solve` (3.8), final stereo | ongoing |
| Full chain from step 3 in 3.8 (in 3.7, `d03` already starts from pipeline steps 3 to 5) | to do |

Not planned in this campaign: `gcp_gen` to replace the corner GCPs, the second pair, sub8.

## 8. Provisional recommendation

Keep ASP 3.7.0 and, before step 6, give `velocity` and `mcf` small non-zero values (1 m along track and 0.0001 are enough), with σ = 50 m, h = 150 m and `--intrinsics-to-float other_intrinsics`. This exact combination is validated in quick measure (`c24`); the very close variant `c14` is validated in full stereo (`d04`). The new weights are needed: with those of the pipeline, the same change gives 25 m and moves the GCPs by about 700 m (`c19`). Seeding did not solve step 3. Then validate on pair `A016_F015` before generalizing.

## 9. Reproduce

```bash
cd /mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/stereo_test
sbatch -J laneA code/job.slurm c09_s50_h150_v7000_mcf+   # one or more runs of code/experiments.py
python3 code/summary.py                                  # results table
sbatch -J plots code/plots.slurm                         # figures
```

Run names are shortened in this report (`c09` for `c09_s50_h150_v7000_mcf+`). The seeding is coded in `seed_cameras` (`code/exp.py`).
