#!/bin/bash
# Process one strip of a project with its pairs in parallel. Five jobs are chained:
#   init (steps 0-3) -> stereo (step 4, one array task per pair) -> refine (steps 5-6)
#     -> refine_stereo (step 7, one array task per pair) -> mosaic (step 8)
# Run it on the login node, not with sbatch: it submits the jobs itself, once prepare-stereo is done.
#
# Usage: submit_strip.sh STRIP    (strip id, or its index in the strips of strips.gpkg)
#
# The resources of each job are a starting point, adjust them from the resources.jsonl of an earlier run. More than
# 78G of memory needs --qos=largemem. Existing outputs are skipped, so resubmitting after a failure redoes only what
# is missing.

# Per-user environment (modules, Python env), sourced before `set -u` which it may not support
if [ -f ~/.config/kh9pc/env.sh ]; then source ~/.config/kh9pc/env.sh; fi
set -euo pipefail

config="{{ config_file }}"
log_dir="{{ log_dir }}"
strip="$1"
export MPLBACKEND=Agg PYTHONUNBUFFERED=1

# Uncomment and fill if your cluster requires them: they apply to every job
options=(
    # --account=<account>
    # --partition=<partition>
)

# --wrap runs with sh, the per-user environment is sourced in bash
process="bash -c '[ ! -f ~/.config/kh9pc/env.sh ] || . ~/.config/kh9pc/env.sh; exec \"\$@\"' bash kh9pc stereo --config $config --strip $strip"

n_pairs=$(kh9pc pairs --config "$config" --strip "$strip" | wc -l)
mkdir -p "$log_dir"

init=$(sbatch "${options[@]}" \
    --parsable \
    --job-name="kh9pc_init_$strip" \
    --output="$log_dir/%x-%j.out" \
    --ntasks=1 \
    --cpus-per-task=16 \
    --mem=64G \
    --time=48:00:00 \
    --wrap="$process --threads \$SLURM_CPUS_PER_TASK 0 1 2 3")

# Add %<n> to the array range to run at most <n> pairs at the same time
stereo=$(sbatch "${options[@]}" \
    --parsable \
    --job-name="kh9pc_stereo_$strip" \
    --output="$log_dir/%x-%A_%a.out" \
    --dependency=afterok:"$init" \
    --kill-on-invalid-dep=yes \
    --array=0-$((n_pairs - 1)) \
    --ntasks=1 \
    --cpus-per-task=16 \
    --mem=64G \
    --time=48:00:00 \
    --wrap="$process --threads \$SLURM_CPUS_PER_TASK 4 --pair \$SLURM_ARRAY_TASK_ID")

refine=$(sbatch "${options[@]}" \
    --parsable \
    --job-name="kh9pc_refine_$strip" \
    --output="$log_dir/%x-%j.out" \
    --dependency=afterok:"$stereo" \
    --kill-on-invalid-dep=yes \
    --ntasks=1 \
    --cpus-per-task=16 \
    --mem=64G \
    --time=48:00:00 \
    --wrap="$process --threads \$SLURM_CPUS_PER_TASK 5 6")

# Add %<n> to the array range to run at most <n> pairs at the same time
refine_stereo=$(sbatch "${options[@]}" \
    --parsable \
    --job-name="kh9pc_refine_stereo_$strip" \
    --output="$log_dir/%x-%A_%a.out" \
    --dependency=afterok:"$refine" \
    --kill-on-invalid-dep=yes \
    --array=0-$((n_pairs - 1)) \
    --ntasks=1 \
    --cpus-per-task=16 \
    --mem=64G \
    --time=48:00:00 \
    --wrap="$process --threads \$SLURM_CPUS_PER_TASK 7 --pair \$SLURM_ARRAY_TASK_ID")

mosaic=$(sbatch "${options[@]}" \
    --parsable \
    --job-name="kh9pc_mosaic_$strip" \
    --output="$log_dir/%x-%j.out" \
    --dependency=afterok:"$refine_stereo" \
    --kill-on-invalid-dep=yes \
    --ntasks=1 \
    --cpus-per-task=16 \
    --mem=64G \
    --time=48:00:00 \
    --wrap="$process --threads \$SLURM_CPUS_PER_TASK 8")

echo "$strip: init $init -> stereo $stereo ($n_pairs tasks) -> refine $refine -> refine_stereo $refine_stereo ($n_pairs tasks) -> mosaic $mosaic"
