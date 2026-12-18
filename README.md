# kh9pc_stereo_test

Build DEMs from KH-9 Hexagon panoramic camera images with the [Ames Stereo Pipeline](https://stereopipeline.readthedocs.io/en/latest/examples/historical.html#declassified-satellite-images-kh-9) (ASP). The goal is a robust stereo chain that works on any strip, not only in Iceland.

The repository holds:

- `src/kh9pc_stereo/`: the **toolbox**, functions taking paths and options, with no global configuration. Test campaigns call them instead of reimplementing them.
- `src/kh9pc_stereo/pipeline/`: the **reference pipeline**, which chains these tools on a strip described by a TOML file.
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

To use the package without cloning the repository (Python 3.11 or later):

```bash
pip install git+https://github.com/ANR-DIVERGENCE-2026/kh9pc_stereo_test.git
```

`pip` does not install the GDAL command-line tools the pipeline calls (`gdal_translate`, `gdalwarp`, `gdaldem`): they must be on the `PATH`, e.g. from conda-forge (`gdal`) or a system package.

### Ames Stereo Pipeline

ASP is not a Python dependency. Download a release or a daily build from the [StereoPipeline releases](https://github.com/NeoGeographyToolkit/StereoPipeline/releases), extract it, and set `asp_bin_dir` in the configuration to its `bin/` directory. Without `asp_bin_dir`, the ASP tools found on the `PATH` are used.

Prefer `asp_bin_dir` to putting ASP on the `PATH`: ASP ships its own Python and GDAL, which would then shadow those of the environment.

The current recipe needs ASP 3.8 (development build of 2 December 2026 or later): ASP 3.7.0 leaves the OpticalBar `velocity` and `motion_compensation_factor` frozen at zero (see `docs/reports/2026-12-02_bundle_adjust_settings.md`).

## Reference pipeline

A configuration is not versioned in this repository: keep it in the output directory it describes, as `<output_dir>/strip.toml`. `kh9pc create <strip.toml>` writes one to fill in (add its `entity_id_file`, a text file with one entity id per line, or leave it out to process every image of `images_dir`).

```bash
kh9pc stereo -c <output_dir>/strip.toml          # all steps
kh9pc stereo -c <output_dir>/strip.toml 0 1 2    # init, camera-init, gcp
kh9pc stereo -c <output_dir>/strip.toml 4 --overwrite
kh9pc stereo -c <output_dir>/strip.toml 4 --pair pair_D3C1216-200533_F014-A015   # one pair, by id
kh9pc stereo -c <output_dir>/strip.toml 4 -p 1      # or by index
kh9pc stereo -c <output_dir>/strip.toml --threads 16   # threads of each ASP tool
```

Without `-c`/`--config`, `stereo`, `pairs`, `prepare-stereo` and `add-hpc` take the only `.toml` of the current directory, and fail if there is none or several.

| Step | Content |
|---|---|
| 0 `init` | every pair of overlapping images (`pairs.geojson`, filtered by the later steps), reference DEM cropped, blurred ("seed") and masked; orthoimage averaged to the GCP resolution (`gcp.res`, 12 m) and plotted with the footprints; downsampled images |
| 1 `camera-init` | initial OpticalBar cameras from the image corners (`cam_gen`), mapprojection |
| 2 `gcp` | mapprojected images averaged to the GCP resolution, local contrast equalization, `gcp_gen` with OBALoG and SIFT merged; GCPs in pixels of the images |
| 3 `bundle-adjust` | joint adjustment of the whole strip; summary per image and quick measure per pair |
| 4 `stereo-dem` | per pair: stereo and DEM |
| 5 `mosaic` | mosaic of the pair DEMs, statistics of all the DEMs on stable terrain |
| 6 `refine` | `dem2gcp` per pair, joint adjustment with the dense GCPs, mapprojection |
| 7 `refine-stereo-dem` | per pair: stereo and DEM again, with the refined cameras |
| 8 `refine-mosaic` | mosaic and statistics again |

Each step writes to its own directory, `04_stereo_dem/` and so on. Steps 4 and 7 process each stereo pair on its own: `-p`/`--pair` restricts them to one pair, given by id or by index, so that each `parallel_stereo` can be a job of its own, e.g. a Slurm array task. `kh9pc pairs -c <strip.toml>` prints the stereo pairs of a strip, one per line, in the order of the indices. The pairs come from the footprints (`00_init/pairs.geojson` is only a copy for inspection), so the list is known before step 0.

The orthoimage for the GCPs (`ortho_file`) is an input like the reference DEM: the pipeline does not download anything. Any recent orthoimage works, in any CRS (its first band is used), as long as it covers the images. It is averaged to the GCP resolution (`gcp.res`, 12 m by default, never finer than the images), so one ortho at that resolution serves every `sub_res`. To download ESRI World Imagery over the extent of a reference DEM, in its CRS (which must be projected), at the default GCP resolution:

```bash
kh9pc ortho <ref_dem.tif> <esri_ortho.tif>
kh9pc ortho <ref_dem.tif> <esri_ortho.tif> --res 6    # another pixel size (m)
```

Without `--threads` (or with 0), each ASP tool uses every core of the machine, whatever Slurm allocated: under Slurm, pass `--threads $SLURM_CPUS_PER_TASK`. Step 2 needs at least 24 GB of memory (SIFT on the orthoimage).

Existing outputs are skipped unless `--overwrite` is given. Each output is written to a temporary file, renamed only on success.

### Slurm

A whole strip can exceed the 48 h limit of a Slurm job at high resolution. `kh9pc add-hpc slurm` writes `slurm/submit_strip.sh` beside a project configuration (see below). Run on the login node, once `prepare-stereo` is done, this script submits one strip of the project, given by id or index, as five chained jobs, with steps 4 and 7 as one array task per pair, and their logs in `slurm/logs/`:

Each user can put their environment in `~/.config/kh9pc/env.sh`, which the script and each of its jobs source if it exists. It applies to all projects and is not replaced by `add-hpc --overwrite`. It is a bash script (`~/.bashrc` is not sourced, aliases are not available), for example:

```bash
eval "$(micromamba shell hook --shell bash)"
micromamba activate kh9pc_stereo
```

Without this file, activate the environment in the shell before running the script: by default, the jobs inherit it (not with `SBATCH_EXPORT=NONE`, where the file is required).

```bash
kh9pc add-hpc slurm -c <output_dir>/project.toml    # --overwrite replaces the script, and your edits to it
<output_dir>/slurm/submit_strip.sh 0                # the strip 0
```

```
0 1 2 3  ->  4 --pair <id> (array)  ->  5 6  ->  7 --pair <id> (array)  ->  8
```

The script holds the absolute path of the configuration, so write it again if the project moves. Edit it for your cluster: the account and partition in `options`, and the resources of each job (16 CPU, 64 GB, 48 h each as a starting point, to size from `resources.jsonl`; more than 78 GB needs `--qos=largemem`).

### Logs

Every command run (ASP and GDAL) is logged. It is also appended, with its start time, to `commands.sh` in the output directory: one section per run, starting with the `kh9pc stereo` command and the ASP version used. The commands there show the temporary (`.tmp-…`) names of the outputs, which are renamed afterwards. Processing done in Python (DEM cropping and blurring, masking, contrast equalization, figures) does not appear there.

The resources of each command go to `resources.jsonl` beside `commands.sh`, one JSON line per command: wall and CPU time (s), and peak resident memory summed over all its processes (GB, polled every second). Each run starts with a `session` record: host, cores and memory, Slurm job and allocation, steps, full configuration and raw image sizes in pixels. Records carry the id of their session, since several jobs may append to the same file. They are meant to size the Slurm requests (`--mem`, `--time`) from the number and size of the images, `sub_res` and the options.

### Projects of several strips

A project configuration is a strip configuration without `entity_id_file` (or with a text file of the scenes to consider; all those of `scenes_metadata_file` by default), whose `output_dir` is the project directory (kept there as `project.toml`). `kh9pc prepare-stereo` groups the scenes that have an image in `images_dir` into strips and writes a configuration per strip, then each strip is run on its own, either with its `strip.toml` or with the project configuration and `-s`/`--strip`, given the strip id or its index in the `strips` layer of `strips.gpkg` (both read `strip.toml`). `kh9pc create <project.toml>` writes such a file with every default setting and the input paths left empty:

```bash
kh9pc create <output_dir>/project.toml                  # then fill in the paths
kh9pc prepare-stereo -c <output_dir>/project.toml               # existing strip.toml are kept
kh9pc prepare-stereo -c <output_dir>/project.toml --overwrite   # rewrite them
kh9pc stereo -c <output_dir>/project.toml -s strip_D3C1216-200533_014-016    # a strip of the project, by id
kh9pc stereo -c <output_dir>/project.toml -s 0 4 -p 1                        # or by index
kh9pc stereo -c <output_dir>/strip_D3C1216-200533_014-016/strip.toml            # or by its own configuration
```

A strip holds scenes of one pass (`entity_id[:-4]`) that belong to a forward/aft stereo pair (overlap > `pair_min_overlap`), linked by overlaps over `bundle_adjust.match_min_overlap`, whatever the camera: a missing scene splits a pass only when nothing links the two sides anymore. `<output_dir>/strips.gpkg` lists the strips (layer `strips`) and the scenes left out with the reason (layer `excluded`: `no image` or `no stereo pair`). Each strip gets `<output_dir>/<strip_id>/strip.toml`, with every setting (those of the project and the defaults, each commented) and its scenes and output directory: edit it to tune that strip only. Later changes of the project or of the defaults only reach it with `--overwrite`, which drops those edits. Without `ortho_file` in the project, each strip expects its own `esri_ortho.tif` in its directory (e.g. from `kh9pc ortho`).

## Test campaigns

See `experiments/README.md`.
