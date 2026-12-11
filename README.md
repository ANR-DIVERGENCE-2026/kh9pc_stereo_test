# kh9pc_stereo_test

Build DEMs from KH-9 Hexagon panoramic camera images with the [Ames Stereo Pipeline](https://stereopipeline.readthedocs.io/en/latest/examples/historical.html#declassified-satellite-images-kh-9) (ASP). The goal is a robust stereo chain that works on any strip, not only in Iceland.

The repository holds:

- `src/kh9pc_stereo/`: the **toolbox**, functions taking paths and options, with no global configuration. Test campaigns call them instead of reimplementing them.
- `src/kh9pc_stereo/pipeline/`: the **reference pipeline**, which chains these tools on a strip described by a TOML file.
- `configs/`: one TOML file per processed strip.
- `experiments/`: the **test campaigns**, one per folder.
- `docs/`: reports, methods and literature notes (see `docs/README.md`).

## Installation

### Python environment

```bash
git clone https://github.com/ANR-DIVERGENCE-2026/kh9pc_stereo_test.git
cd kh9pc_stereo_test
mamba env create -f environment.yml    # or conda / micromamba
mamba activate kh9pc_stereo
```

`environment.yml` installs the dependencies from conda-forge, including GDAL and its command-line tools, then the package itself in editable mode. In an existing environment that already has these dependencies, `pip install -e .` is enough.

### Ames Stereo Pipeline

ASP is not a Python dependency. Download a release or a daily build from the [StereoPipeline releases](https://github.com/NeoGeographyToolkit/StereoPipeline/releases), extract it, and set `asp_bin_dir` in the configuration to its `bin/` directory. Without `asp_bin_dir`, the ASP tools found on the `PATH` are used.

Prefer `asp_bin_dir` to putting ASP on the `PATH`: ASP ships its own Python and GDAL, which would then shadow those of the environment.

The current recipe needs ASP 3.8 (development build of 2 December 2026 or later): ASP 3.7.0 leaves the OpticalBar `velocity` and `motion_compensation_factor` frozen at zero (see `docs/reports/2026-12-02_bundle_adjust_settings.md`).

## Reference pipeline

```bash
kh9pc-stereo configs/iceland_D3C1216-200533.toml          # all steps
kh9pc-stereo configs/iceland_D3C1216-200533.toml 0 1 2    # init, camera-init, gcp
kh9pc-stereo configs/iceland_D3C1216-200533.toml 4 --overwrite
kh9pc-stereo configs/iceland_D3C1216-200533.toml --threads 16   # threads of each ASP tool
```

| Step | Content |
|---|---|
| 0 `init` | every pair of overlapping images (`pairs.geojson`, filtered by the later steps), reference DEM cropped, blurred ("seed") and masked; orthoimage averaged to the GCP resolution (`gcp.res`, 12 m); downsampled images |
| 1 `camera-init` | initial OpticalBar cameras from the image corners (`cam_gen`), mapprojection |
| 2 `gcp` | mapprojected images averaged to the GCP resolution, local contrast equalization, `gcp_gen` with OBALoG and SIFT merged; GCPs in pixels of the images |
| 3 `bundle-adjust` | joint adjustment of the whole strip; summary per image and quick measure per pair |
| 4 `stereo-dem` | stereo and DEM per pair, mosaic, statistics on stable terrain |
| 5 `refine` | optional: `dem2gcp`, joint adjustment with the dense GCPs, then stereo and mosaic again |

The orthoimage for the GCPs (`ortho_file`) is an input like the reference DEM: the pipeline does not download anything. Any recent orthoimage works, in any CRS (its first band is used), as long as it covers the images. It is averaged to the GCP resolution (`gcp.res`, 12 m by default, never finer than the images), so one ortho at that resolution serves every `sub_res`. To download ESRI World Imagery over the footprints of a configuration, at its GCP resolution, into its `ortho_file`:

```bash
kh9pc-esri-ortho configs/iceland_D3C1216-200533.toml
kh9pc-esri-ortho configs/iceland_D3C1216-200533.toml --res 6    # another pixel size (m)
```

Without `--threads` (or with 0), each ASP tool uses every core of the machine, whatever Slurm allocated: under Slurm, pass `--threads $SLURM_CPUS_PER_TASK`. Step 2 needs at least 24 GB of memory (SIFT on the orthoimage).

Existing outputs are skipped unless `--overwrite` is given. Each output is written to a temporary file, renamed only on success.

Every command run (ASP and GDAL) is logged. It is also appended, with its start time, to `commands.sh` in the output directory: one section per run, starting with the `kh9pc-stereo` command and the ASP version used. The commands there show the temporary (`.tmp-…`) names of the outputs, which are renamed afterwards. Processing done in Python (DEM cropping and blurring, masking, contrast equalization, figures) does not appear there.

The resources of each command go to `resources.jsonl` beside `commands.sh`, one JSON line per command: wall and CPU time (s), and peak resident memory summed over all its processes (GB, polled every second). Each run starts with a `session` record: host, cores and memory, Slurm job and allocation, steps, full configuration and raw image sizes in pixels. Records carry the id of their session, since several jobs may append to the same file. They are meant to size the Slurm requests (`--mem`, `--time`) from the number and size of the images, `sub_res` and the options.

### Projects of several strips

A project configuration is a strip configuration without `entity_ids` (or with the scenes to consider; all those of `scenes_metadata_file` by default), whose `output_dir` is the project directory (example: `configs/iceland_project.toml`). `kh9pc-prepare-strips` groups the scenes that have an image in `images_dir` into strips and writes a configuration per strip, then each strip is run on its own:

```bash
kh9pc-prepare-strips configs/iceland_project.toml               # existing strip.toml are kept
kh9pc-prepare-strips configs/iceland_project.toml --overwrite   # rewrite them
kh9pc-esri-ortho <output_dir>/strip_D3C1216-200533_014-016/strip.toml
kh9pc-stereo <output_dir>/strip_D3C1216-200533_014-016/strip.toml
```

A strip holds scenes of one pass (`entity_id[:-4]`) that belong to a forward/aft stereo pair (overlap > `pair_min_overlap`), linked by overlaps over `bundle_adjust.match_min_overlap`, whatever the camera: a missing scene splits a pass only when nothing links the two sides anymore. `<output_dir>/strips.gpkg` lists the strips (layer `strips`) and the scenes left out with the reason (layer `excluded`: `no image` or `no stereo pair`). Each strip gets `<output_dir>/<strip_id>/strip.toml`, a copy of the project configuration (comments included) with its scenes and output directory: edit it to tune that strip only. Without `ortho_file` in the project, each strip expects its own `esri_ortho.tif` in its directory.

## Test campaigns

See `experiments/README.md`.
