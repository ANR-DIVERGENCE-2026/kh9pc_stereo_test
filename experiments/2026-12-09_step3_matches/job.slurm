#!/bin/bash
#SBATCH --account=cryodyn --partition=calcul
# Usage, from this directory: sbatch [resources] job.slurm {draw | run | report | figures}
# draw and run take their index from the array task; resources are in README.md
cd "$SLURM_SUBMIT_DIR"
export MPLBACKEND=Agg PYTHONUNBUFFERED=1
micromamba run -n kh9pc_stereo python run.py "$1" $SLURM_ARRAY_TASK_ID
