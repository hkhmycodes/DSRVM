#!/usr/bin/env bash
# Run each (topology, seed, track, engine, FEC threshold) in a fresh Python
# process so sampled RSS is not contaminated by earlier sweep configurations.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

PYTHON="${PYTHON:-python3}"
BATCH_SIZE="${BATCH_SIZE:-4}"
OUTPUT_DIR="${OUTPUT_DIR:-output/fec-hybrid-isolated}"
K_VALUES="${K_VALUES:-4 8 16}"
SEEDS="${SEEDS:-1 2 3 4 5}"
FEC_THRESHOLDS="${FEC_THRESHOLDS:-0.0 0.1 0.2 0.3 0.4 0.5}"
WARMUPS="${WARMUPS:-1}"
REPEATS="${REPEATS:-5}"

read -r -a ks <<< "$K_VALUES"
read -r -a seeds <<< "$SEEDS"
read -r -a thresholds <<< "$FEC_THRESHOLDS"

mkdir -p "$OUTPUT_DIR/workloads"

run_one() {
  local k="$1" seed="$2" track="$3" engine="$4" label="$5" threshold="$6"
  local stem="fat-tree-k${k}-b${BATCH_SIZE}-s${seed}"
  local temp_dir destination
  temp_dir="$(mktemp -d "$OUTPUT_DIR/.tmp-${stem}-${track}-${label}.XXXXXX")"
  destination="$OUTPUT_DIR/k${k}-s${seed}/${track}/${label}"
  mkdir -p "$destination"

  echo "=== k=$k seed=$seed track=$track engine=$engine threshold=$threshold ==="
  "$PYTHON" run_rq2.py \
    --k "$k" \
    --seed "$seed" \
    --batch-size "$BATCH_SIZE" \
    --workers 1 \
    --engines "$engine" \
    --tracks "$track" \
    --warmups "$WARMUPS" \
    --repeats "$REPEATS" \
    --fec-min-savings "$threshold" \
    --out-dir "$temp_dir"

  mv "$temp_dir/$stem.results.json" "$destination/"
  mv "$temp_dir/$stem.summary.md" "$destination/"
  if [[ ! -f "$OUTPUT_DIR/workloads/$stem.workload.json" ]]; then
    mv "$temp_dir/$stem.workload.json" "$OUTPUT_DIR/workloads/"
  else
    rm -f "$temp_dir/$stem.workload.json"
  fi
  rmdir "$temp_dir"
}

for k in "${ks[@]}"; do
  for seed in "${seeds[@]}"; do
    for track in reach loop; do
      # Baseline is measured in its own fresh process for this track.
      run_one "$k" "$seed" "$track" incremental-fec-cached cached 0.20
      for threshold in "${thresholds[@]}"; do
        label="threshold-$threshold"
        run_one "$k" "$seed" "$track" incremental-fec "$label" "$threshold"
      done
    done
  done
done

echo "Isolated matrix complete. Results: $OUTPUT_DIR"
echo "Generate the matched-seed comparison with:"
echo "  $PYTHON summarize_fec_isolated.py --input-dir \"$OUTPUT_DIR\""
