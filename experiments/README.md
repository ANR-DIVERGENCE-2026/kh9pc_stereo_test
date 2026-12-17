# Test campaigns

A campaign answers one question about the chain: which setting, is it repeatable, does it withstand degraded inputs, does it generalize to other strips. The campaigns run before this repository (`stereo_test`, `strip_test`, `recipe_test`, `test_gcp_gen`, `step3_test`) are summarized in `docs/`; their code was not carried over.

## Layout

```
experiments/YYYY-MM-DD_topic/
├── README.md     # question, protocol, decision criteria, launch command
├── run.py        # campaign stages, calling kh9pc_stereo
└── job.slurm     # Slurm submission
```

- The code is versioned here. Outputs go to `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/<region>/<campaign>/`.
- `run.py` only calls `kh9pc_stereo`. What the toolbox lacks is added to it, not copied into the campaign.
- The ASP options a campaign varies go through the `options` argument of the functions, or through a configuration derived from `PipelineConfig`. A function is never copied to change one option.
- To start from outputs of the reference pipeline, read their paths with `PipelineConfig.path`.
- `run.py` calls `kh9pc_stereo.run_log.start(<output directory>, title, bin_dir)` at startup, as the pipeline does: the commands run go to `commands.sh` there, their time and memory to `resources.jsonl`. Its `context` argument (what the run processes) goes into the `session` record of the latter.
- Results are summarized in a report `docs/reports/YYYY-MM-DD_topic.md`, listed in `docs/README.md`.

## Slurm

Account `cryodyn`, partition `calcul`. CPUs and memory are sized to the job: at most 78 GB, much less for a short job.

```bash
#!/bin/bash
#SBATCH --account=cryodyn --partition=calcul
#SBATCH --cpus-per-task=16 --mem=78G --time=12:00:00
export MPLBACKEND=Agg PYTHONUNBUFFERED=1
micromamba run -n kh9pc_stereo python run.py "$@"
```
