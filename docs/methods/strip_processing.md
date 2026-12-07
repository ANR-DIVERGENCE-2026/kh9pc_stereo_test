# KH-9 PC strip processing: joint adjustment, pairwise stereo, DEM mosaic

> **Note (3 December 2026):** the status line below is outdated. The method has since been tested in the `strip_test/` campaign, see [../README.md](../README.md).

Status on 2026-12-02: **proposed method, not implemented and not tested.**

## Idea

Process a whole strip instead of independent pairs:

1. use both F(N)/A(N+1) and F(N)/A(N) as stereo pairs,
2. adjust all cameras of the strip together, so that each image has exactly one camera,
3. run stereo pair by pair,
4. blend the pair DEMs with `dem_mosaic`.

Stitching all F frames into one image (and all A frames into another) is ruled out: each frame has its own position, attitude and panoramic geometry, so no single OpticalBar camera describes the stitched image.

## Main risk

In [2026-12-01_bundle_adjust.md](../reports/2026-12-01_bundle_adjust.md), when each pair is adjusted on its own, **all three F(N)/A(N) pairs (57 % overlap) failed** in the latest run, while both F(N)/A(N+1) pairs (75 %) converged. A014_F014 did succeed in some other tests, and results vary between identical runs.

The hope is that a joint adjustment anchors these weaker pairs through the images they share with the good ones. This is a hypothesis. The opposite can also happen: a wrong solution of a weak pair may degrade the cameras of the good pairs. Hence the staged tests below.

## Why add the F(N)/A(N) pairs

### All footprints in `kh9pc_metadata.gpkg`

Overlap is the intersection area over the F footprint area, within one strip.

| Pair type | Pairs | Median overlap | 10–90 % range |
|---|---|---|---|
| F(N)/A(N+1) | 801 | 64.8 % | 53–76 |
| F(N)/A(N) | 796 | 50.7 % | 41–58 |
| F(N)/A(N+2) | 201 | 7.8 % | 5–10 |
| F(N)/A(N−1) | 45 | 1.1 % | 1.0–1.2 |
| F(N)/F(N+1) | 1123 | 18.5 % | 8–33 |
| A(N)/A(N+1) | 1434 | 18.5 % | 8–33 |

Median share of the strip's F/A common area covered in stereo (132 strips with at least 3 F and 3 A scenes):

| F(N)/A(N+1) only | F(N)/A(N) only | Both |
|---|---|---|
| 71 % | 56 % | 100 % |

The file holds exactly 5000 scenes, which looks like an export limit, so some strips may be incomplete. Overlaps come from the approximate USGS corner coordinates.

### Iceland strip `D3C1216-200533`, frames 014–016

| | A014 | A015 | A016 |
|---|---|---|---|
| **F014** | **57 %** | **75 %** | 9 % |
| **F015** | 1 % | **57 %** | **75 %** |
| **F016** | 0 % | 1 % | **57 %** |

F(N)/F(N+1) and A(N)/A(N+1) overlap by 33 %.

| Pairs | Area in stereo | Share of the F/A common area (18 790 km²) |
|---|---|---|
| A015_F014, A016_F015 | 13 930 km² | 74 % |
| All 5 pairs | 18 790 km² | 100 % |

## Pipeline

| Step | Content |
|---|---|
| `init`, `camera-init` | 6 images, unchanged |
| `bundle-adjust` | **one run**: 6 images, 6 cameras, 9 matched image pairs |
| `stereo-dem` | 5 DEMs |
| `dem2gcp` | 5 GCP files |
| `bundle-adjust-gcp` | **one run**: 6 cameras, 5 dense match files, 5 GCP files |
| `final-dem` | 5 DEMs, 1 mosaic |

Image pairs matched in `bundle-adjust` (IDs without the `D3C1216-200533` prefix):

| Role | Pairs |
|---|---|
| Stereo and tie points | A014/F014, A015/F014, A015/F015, A016/F015, A016/F016 |
| Tie points only | F014/F015, F015/F016, A014/A015, A015/A016 |

## Code changes

### `scripts/stereo/pairs.py`

A 40 % threshold selects exactly the 5 stereo pairs (the current threshold is 70 %):

```python
def find_stereo_pairs(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Select the forward/aft scene pairs overlapping by more than 40 %."""
    pairs = find_overlapping_pairs(gdf)
    return pairs[(pairs["overlap_percent"] > 40) & ~pairs["same_strip_type"]]
```

### `scripts/stereo/config.py`

Cameras and orthoimages of `bundle-adjust` no longer depend on a pair:

```python
"bundle-adjust": {
    "overlap_list": "{stereo_dir}/03_bundle_adjust/overlap_list.txt",
    "tsai": "{stereo_dir}/03_bundle_adjust/ba/run-{entity_id}_sub{sub_res}.tsai",
    "map_file": "{stereo_dir}/03_bundle_adjust/map_files/{entity_id}_sub{sub_res}.map.tif",
    "pair_plot": "{stereo_dir}/03_bundle_adjust/plots/{pair_id}_sub{sub_res}.png",
},
```

Expose the scene footprints and reuse them in `pairs`:

```python
@cached_property
def scenes(self) -> gpd.GeoDataFrame:
    """Metadata of the `entity_ids` scenes, indexed by entity id."""
    return gpd.read_file(self.scenes_metadata_file).set_index("entity_id").loc[self.entity_ids]

@cached_property
def pairs(self) -> gpd.GeoDataFrame:
    """Stereo pairs among `entity_ids`, one row per pair."""
    return find_stereo_pairs(self.scenes)
```

### `scripts/stereo/steps/bundle_adjust.py`

Give `run_bundle_adjust` an `overlap_list_file` argument (and document it), and add to the command:

```python
"--overlap-list", str(overlap_list_file),
```

Replace the per-pair loop with one run. The 20 % threshold keeps the 9 image pairs above and drops those at 9 % and 1 %.

```python
def bundle_adjust(config: StereoConfig) -> None:
    """Refine the cameras of the whole strip together from tie points, corner GCPs and the reference DEM."""
    seed_ref_dem = config.path("init", "seed_ref_dem")
    ref_dem = config.path("init", "ref_dem")
    overlap_list = config.path("bundle-adjust", "overlap_list")

    ids = config.entity_ids
    sub_images = {e: config.path("init", "sub_image", entity_id=e) for e in ids}
    initial_tsais = [config.path("camera-init", "tsai", entity_id=e) for e in ids]
    gcps = [config.path("camera-init", "gcp", entity_id=e) for e in ids]
    initial_map_files = [config.path("camera-init", "map_file", entity_id=e) for e in ids]
    tsais = {e: config.path("bundle-adjust", "tsai", entity_id=e) for e in ids}
    map_files = {e: config.path("bundle-adjust", "map_file", entity_id=e) for e in ids}

    if not skip_existing(overlap_list, config.overwrite):
        overlaps = find_overlapping_pairs(config.scenes)
        overlaps = overlaps[overlaps["overlap_percent"] > 20]
        with atomic_output(overlap_list) as file:
            Path(file).write_text("".join(f"{sub_images[l]} {sub_images[r]}\n" for l, r in overlaps["entity_ids"]))

    run_bundle_adjust(
        list(sub_images.values()),
        initial_tsais,
        gcps,
        initial_map_files,
        ref_dem,
        overlap_list,
        Path(tsais[ids[0]]).parent,
        config.overwrite,
    )

    # Same DEM as in camera_init so that the orthoimages compare only the cameras
    for e in ids:
        mapproject_image(sub_images[e], tsais[e], seed_ref_dem, config.sub_res, map_files[e], config.overwrite)

    for pair_id, pair_ids in config.pair_entity_ids.items():
        pair_plot = config.path("bundle-adjust", "pair_plot", pair_id=pair_id)
        if not skip_existing(pair_plot, config.overwrite):
            fig, ax = plt.subplots(figsize=(12, 6))
            title = f"{pair_id} orthoimages (bundle adjusted cameras, sub{config.sub_res})"
            plot_orthos_on_satellite_ax(ax, [map_files[e] for e in pair_ids], title)
            with atomic_output(pair_plot) as file:
                fig.savefig(file, dpi=150, bbox_inches="tight")
            plt.close(fig)
```

It also needs `from scripts.stereo.pairs import find_overlapping_pairs`.

### Later steps

| File | Change |
|---|---|
| `steps/stereo_dem.py` | Drop `pair_id=` when reading the `bundle-adjust` `map_file` and `tsai` |
| `steps/dem2gcp.py` | Drop `pair_id=` when reading the `bundle-adjust` `tsai` |
| `steps/bundle_adjust_gcp.py` | `cameras = {e: config.path("bundle-adjust", "tsai", entity_id=e) for e in config.entity_ids}` |
| `steps/final_dem.py` | None |

The `bundle_adjust_gcp.py` change is required: with shared images, the current dictionary silently keeps only the last pair's camera.

Update `CLAUDE.md` once the method is adopted (pair threshold, number of pairs, per-pair adjustment).

## Test plan

Use a new `stereo_dir` for each test (for example `iceland-pc/stereo3`) and keep `stereo2` as the baseline. `init` crops the reference DEM to the pair footprints, so its extent changes with the pair list.

| Test | Setup | Question |
|---|---|---|
| 1 | A014, A015, F014 only (pairs A015_F014 and A014_F014), `bundle-adjust` | Does the good pair anchor the weak one without being degraded? |
| 2 | 6 images, `bundle-adjust`, repeated 3 times | Does the strip adjustment converge, and consistently? |
| 3 | As test 2 with `--camera-position-uncertainty 100000,5000` | Does limiting the camera positions remove the failures? |
| 4 | Best setup, `stereo-dem` | Do the DEMs agree where they overlap? |
| 5 | Best setup, all steps | Is the final mosaic better than the baseline? |

For tests 1 and 2, change `entity_ids` or the stereo directory in `TEST_CONFIG`. Results vary between identical runs, so a single success or failure proves little.

Run from the repository root, through Slurm:

```bash
# steps 0 to 2: init, camera-init, bundle-adjust
sbatch --account=cryodyn --partition=calcul --mem=78G \
    --wrap "micromamba run -n aspy python -m scripts.stereo.cli 0 1 2"
```

## Acceptance checks

### Bundle adjustment

Thresholds from [2026-12-01_bundle_adjust.md](../reports/2026-12-01_bundle_adjust.md). They were established on single pairs, so check them per camera and per image pair in the joint run.

| Check | Expected for a good run | File in `ba/` |
|---|---|---|
| Corner GCP residual, median per image | 25–44 px (up to 92 px seen, to be checked) | `run-final_residuals_pointmap.csv`, lines ending `# GCP`, 4th column |
| Vertical camera displacement | below 4 km | `run-camera_offsets.txt` |
| Median residual | about 0.12 px | `run-final_residuals_stats.txt` |
| Median convergence angle, stereo pairs | 16–22° for the 75 % pairs; not established for the 57 % pairs | `run-convergence_angles.txt` |

Also check that all 9 image pairs have matches.

### DEMs

- `geodiff` between overlapping pair DEMs, for example A014_F014 and A015_F014: look for offsets, tilts and steps.
- Median and NMAD of the difference to the reference DEM on stable terrain, per pair and for the mosaic, against the baseline.
- Valid DEM area of the mosaic against the baseline.

## If the weak pairs still fail

- Keep all 6 images in the joint adjustment, but run stereo only on the pairs that pass the checks.
- Try `--flann-method kmeans` to reduce run-to-run variation.
- Improve the initial cameras (`cam_gen --camera-center-llh` and `--cam-ctr-weight`).

## Cross-strip pairs

F/A pairs across strips can exceed 70 % overlap (133 within a mission, median gap 78 days; 409 across missions, median gap 626 days). They are outside this method: surface changes may hurt correlation, and their stereo angle has not been checked.
