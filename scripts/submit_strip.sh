#!/bin/bash
# Run the reference pipeline on one strip as five chained Slurm jobs, the stereo steps as one array task per pair,
# so that no job holds more than one parallel_stereo:
#   0-3 (strip) -> 4 --pair (array) -> 5 6 (strip) -> 7 --pair (array) -> 8 (strip)
# Run it on the login node, not with sbatch: it submits the jobs itself.
#
# Usage: scripts/submit_strip.sh STRIP_TOML [LOG_DIR]    (LOG_DIR defaults to logs/ beside STRIP_TOML)
# Every strip of a project: for f in <output_dir>/strip_*/strip.toml; do scripts/submit_strip.sh "$f"; done
#
# The resources are a starting point: size them from resources.jsonl of an earlier run. More than 78G of memory
# needs --qos=largemem. Existing outputs are skipped, so resubmitting after a failure redoes only what is missing.
set -euo pipefail

config=$(realpath "$1")
log_dir=$(realpath -m "${2:-$(dirname "$config")/logs}")
mkdir -p "$log_dir"

pipeline="micromamba run -n kh9pc_stereo kh9pc-stereo $config --threads \$SLURM_CPUS_PER_TASK"
n_pairs=$(micromamba run -n kh9pc_stereo kh9pc-stereo-pairs "$config" | wc -l)
name=$(basename "$(dirname "$config")")

common=(
    --parsable
    --account=cryodyn --partition=calcul
    --export=ALL,MPLBACKEND=Agg,PYTHONUNBUFFERED=1
    --kill-on-invalid-dep=yes
    --cpus-per-task=16 --mem=64G --time=48:00:00
)
# Add %<n> to an array range to run at most <n> pairs at the same time
strip=$(sbatch "${common[@]}" -J "${name}_0-3" --output="$log_dir/%x-%j.out" --wrap="$pipeline 0 1 2 3")
stereo=$(sbatch "${common[@]}" -J "${name}_4" --output="$log_dir/%x-%A_%a.out" --dependency=afterok:"$strip" \
    --array=0-$((n_pairs - 1)) --wrap="$pipeline 4 --pair \$SLURM_ARRAY_TASK_ID")
refine=$(sbatch "${common[@]}" -J "${name}_5-6" --output="$log_dir/%x-%j.out" --dependency=afterok:"$stereo" \
    --wrap="$pipeline 5 6")
refine_stereo=$(sbatch "${common[@]}" -J "${name}_7" --output="$log_dir/%x-%A_%a.out" --dependency=afterok:"$refine" \
    --array=0-$((n_pairs - 1)) --wrap="$pipeline 7 --pair \$SLURM_ARRAY_TASK_ID")
final=$(sbatch "${common[@]}" -J "${name}_8" --output="$log_dir/%x-%j.out" --dependency=afterok:"$refine_stereo" \
    --wrap="$pipeline 8")

echo "$name: 0-3 $strip -> 4 $stereo ($n_pairs pairs) -> 5-6 $refine -> 7 $refine_stereo ($n_pairs pairs) -> 8 $final"
