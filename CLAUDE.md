# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A toolbox and a reference pipeline to build DEMs from declassified KH-9 panoramic camera (PC) images with the Ames Stereo Pipeline (ASP), plus the test campaigns that call them. The goal is a stereo chain that works on any strip, not only on the Iceland test strip. It succeeds the `~/github/lab` workspace, whose docs were copied into `docs/`.

Reference documentation (KH-9 section): https://stereopipeline.readthedocs.io/en/latest/examples/historical.html#declassified-satellite-images-kh-9

Everything in this repository is in English: code, comments, docs, READMEs, reports. (The reports of the older campaigns on `/mnt/summer` are in French; they are only referenced.)

No unit tests in this repository (the user's choice): the code is checked by running the pipeline and the campaigns.

## Running

The README documents the install (`environment.yml`, micromamba environment `kh9pc_stereo`, package installed by `pip install -e .`); the user works in that environment. The default `python` on PATH is the one bundled with ASP and lacks the dependencies.

```bash
micromamba run -n kh9pc_stereo kh9pc stereo -c <output_dir>/strip.toml          # all steps
micromamba run -n kh9pc_stereo kh9pc stereo -c <output_dir>/strip.toml 3 4 --overwrite
micromamba run -n kh9pc_stereo kh9pc stereo -c <output_dir>/strip.toml 4 -p pair_D3C1216-200533_F014-A015
micromamba run -n kh9pc_stereo kh9pc prepare-stereo -c <project.toml>          # one strip.toml per strip
```

Steps: 0 `init`, 1 `camera-init`, 2 `gcp`, 3 `bundle-adjust`, 4 `stereo-dem`, 5 `mosaic`, 6 `refine`, 7 `refine-stereo-dem`, 8 `refine-mosaic`, always run in that order, each in its own directory `0N_<step>`. A step works either per pair (4 and 7, which accept `--pair`, an id or an index, so that each `parallel_stereo` fits in a Slurm job) or on the whole strip, never both. The script written by `kh9pc add-hpc slurm` (template in `pipeline/templates/slurm/`) chains them as Slurm jobs, with an array over the pairs listed by `kh9pc pairs`. Do not run pipeline steps, ASP tools or campaigns unless asked: the user runs them, through Slurm.

Configurations are not versioned here: each lives in the output directory it describes, as `strip.toml` or `project.toml` (the Iceland ones are under `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/kh9pc_stereo/`).

## Architecture

Two layers:

- **Toolbox** (`src/kh9pc_stereo/*.py`): functions taking explicit input and output paths, `options` (extra command-line options), `bin_dir` (ASP binaries) and `threads` (threads of the tool). No configuration object, no output registry. ASP output readers (`bundle.py`) and accuracy measures (`evaluation.py`) live here so that campaigns never rewrite them.
- **Pipeline** (`src/kh9pc_stereo/pipeline/`): `PipelineConfig` (pydantic, from TOML, unknown keys rejected), `OUTPUTS` in `layout.py`, the registry of all output paths as templates relative to `output_dir`, and one module per step in `steps/`, each with `run(config)`. Steps never build paths by hand: `config.path(step, name, **wildcards)`, and a missing wildcard raises `KeyError`. One configuration is one strip. A project (`project.py`, `kh9pc prepare-stereo`; `kh9pc create` writes an empty one) is a strip configuration without its scenes: it groups its scenes into strips (`scenes.find_strips`), lists them in `<output_dir>/strips.gpkg` with the scenes left out, and writes `<output_dir>/<strip_id>/strip.toml` for each, with every setting written out (`toml_writer.py`, comments from the attribute docstrings of the configuration models); strips never interact, and an existing `strip.toml` is kept since it may have been edited.

Conventions:

- Each output is guarded by `skip_existing` and written through `atomic_output`, which yields a temporary sibling renamed only on success (written out at each output: the user found a generic `build(output, lambda)` helper harder to read). ASP tools that write many files under one prefix (`bundle_adjust`, `parallel_stereo`, `point2dem`, `gcp_gen`) get a whole directory as their unit, with prefix `<dir>/run`.
- Every external command (ASP and GDAL) goes through `shell.run_command`, which logs it on the console, runs it and measures it; `asp.run` puts the binaries of `bin_dir` first. `run_log.py` alone knows what is recorded and where: after `run_log.start(<output directory>, title, bin_dir, context)`, each command is appended to `commands.sh` there, a readable shell script, and its wall time, CPU time and peak memory (summed over the process tree, with `psutil`) to `resources.jsonl`, after a `session` record holding the host, the Slurm allocation and `context` (the CLI passes the configuration and the raw image sizes). The CLI calls it with `output_dir`; campaigns should do the same. These files are written directly, not through `logging`. ASP logs stay beside the outputs (`<prefix>-log-*` in an output directory, `<file>-log-*` beside a single-file output, which `atomic_output` renames with it). Every ASP wrapper takes `threads` (0, the ASP default, uses every core of the machine whatever the Slurm allocation) and writes it in its own command: `--threads`, with `--processes 1` for `mapproject`; `--processes` and `--threads-*` for `parallel_stereo`. `asp.run` knows nothing of threads. The pipeline passes `config.threads`, set by the `--threads` option of the CLI.
- The defaults of the ASP options in `pipeline/config.py` are the current recipe; a TOML file holds only the inputs and what it changes. Nothing region-specific belongs in the code: outputs are in the UTM zone of the footprints.
- The pipeline downloads nothing: the orthoimage for the GCPs is an input (`ortho_file`), which step 0 averages to the GCP resolution over the footprints plus `gcp.ortho_margin`. `kh9pc ortho` downloads ESRI World Imagery over the extent of a reference DEM, outside the pipeline and independent of any configuration.

## Invariants

- `config.entity_ids`, read from `entity_id_file` (every image of `images_dir` if unset), are sorted forward first: ASP names the match file of an image pair after the order of the images, and the layout expects `<forward>__<aft>`.
- An entity id is pass (`entity_id[:-4]`, mission and operation number) + camera letter (`entity_id[-4]`, `F` forward or `A` aft) + frame. A pair id is `pair_<pass>_<left>-<right>`, e.g. `pair_D3C1216-200533_F014-A015`; a strip id is `strip_<pass>_<first frame>-<last frame>`, e.g. `strip_D3C1216-200533_014-016`. The runs `sub16` and `sub8` on `/mnt/summer` predate these names (`D3C1216-200533F014_A015`) and are archives.
- A strip holds the scenes of one pass (the configuration rejects several) that belong to a stereo pair, linked by overlaps over `match_min_overlap`: missing scenes can split a pass into several strips.
- `config.pairs` lists every pair of intersecting footprints, unfiltered and sorted by pair id, with the image that comes first in `entity_ids` on the left (forward first) and its overlap in percent of the left footprint. It is computed from the footprints, so it is known before step 0, which writes it to `00_init/pairs.geojson` for inspection only. Steps filter it: stereo pairs (`config.pair_images`) are forward/aft over `pair_min_overlap` (40 %); the step 3 overlap list keeps the pairs over `bundle_adjust.match_min_overlap` (20 %); the refine overlap list follows the stereo pairs. `--pair` takes a pair id or an index in `config.pair_images`, the order `kh9pc pairs` prints.
- `seed_ref_dem` (blurred, sea at 0, nodata -9999) is used by `cam_gen` and every mapprojection, so that orthoimages of successive steps compare only the cameras. `ref_dem` constrains the heights of the step 3 adjustment; `masked_ref_dem` (unstable terrain set to nodata) is what DEMs are compared with and what constrains the refine adjustment.
- `bundle_adjust` runs with `--inline-adjustments`, so adjusted cameras are named `run-<input camera stem>.tsai` (`run-run-...` after refine).
- `gcp_gen` reads the camera and DEM of the mapprojected image from its tags, which `gdalwarp` and `equalize_local_contrast` keep, and goes back to the raw image through them. So it matches at `gcp_res` (`gcp.res`, 12 m, never finer than the images) on averaged mapprojected images and ortho, and still writes GCPs in pixels of the `sub_res` images.
- `dem2gcp` correlates hillshades without georeferencing, so the reference DEM is warped onto the DEM grid first, and unstable terrain is masked only after the correlation.
- Images are downsampled by `sub_res` (default 16); ground sample distance 0.75 m × `sub_res`, DEMs at `dem_res_factor` (4) times that.

## Status

The recipe (ASP 3.8, GCPs from an ESRI ortho, joint adjustment of the strip with `other_intrinsics` and `--gcp-robust-threshold 3`) comes from the `step3_test` campaign of `lab` (setting C). Step 3 matches on its own, filters the matches on the ground (`matches.filter_matches_on_ground`), then adjusts. The `step3_matches` campaign showed it robust to the random match draw (9 draws out of 9) and adopted the filter (`docs/reports/2026-12-10_step3_matches.md`); `refine` still improves the mosaic (6.4 to 4.3 m NMAD). Sub8 is being tested.

## Documentation

`docs/README.md` indexes the reports, methods and literature notes and summarizes the current state. Reports go in `docs/reports/YYYY-MM-DD_topic.md`, methods in `docs/methods/`, literature notes in `docs/literature/`. Campaigns go in `experiments/` (see its README).
