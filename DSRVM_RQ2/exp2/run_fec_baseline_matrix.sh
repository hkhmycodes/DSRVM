#!/usr/bin/env bash
# Run all semantically matched RQ2 execution baselines in isolated processes.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

PYTHON="${PYTHON:-python3}"
OUTPUT_ROOT="${OUTPUT_ROOT:-output/fec-baseline-matrix}"
K_VALUES="${K_VALUES:-4 8 16}"
SEEDS="${SEEDS:-1 2 3 4 5}"
TRACKS="${TRACKS:-reach loop}"
ENGINES="${ENGINES:-rebuild incremental-interval incremental-safe-set incremental-fec-cached incremental-fec}"
BATCH_SIZE="${BATCH_SIZE:-4}"
PREFIXES_PER_EDGE="${PREFIXES_PER_EDGE:-1}"
WARMUPS="${WARMUPS:-1}"
REPEATS="${REPEATS:-5}"
FEC_MIN_SAVINGS="${FEC_MIN_SAVINGS:-0.20}"

read -r -a ks <<< "$K_VALUES"
read -r -a seeds <<< "$SEEDS"
read -r -a tracks <<< "$TRACKS"
read -r -a engines <<< "$ENGINES"

if [[ "${#ks[@]}" -eq 0 || "${#seeds[@]}" -eq 0 || "${#tracks[@]}" -eq 0 || "${#engines[@]}" -eq 0 ]]; then
  echo "K_VALUES, SEEDS, TRACKS, and ENGINES must be non-empty" >&2
  exit 2
fi

OUTPUT_DIR="$OUTPUT_ROOT/classes-${PREFIXES_PER_EDGE}-batch-${BATCH_SIZE}"
WORKLOAD_DIR="$OUTPUT_DIR/workloads"
mkdir -p "$WORKLOAD_DIR"

run_one() {
  local k="$1" seed="$2" track="$3" engine="$4"
  local stem="fat-tree-k${k}-b${BATCH_SIZE}-s${seed}"
  local canonical="$WORKLOAD_DIR/${stem}.workload.json"
  local temp_dir destination

  if [[ ! -f "$canonical" ]]; then
    "$PYTHON" fec_stress_workload.py \
      --k "$k" --seed "$seed" --batch-size "$BATCH_SIZE" \
      --prefixes-per-edge "$PREFIXES_PER_EDGE" --output "$canonical"
  fi

  temp_dir="$(mktemp -d "$OUTPUT_DIR/.tmp-${stem}-${track}-${engine}.XXXXXX")"
  destination="$OUTPUT_DIR/k${k}-s${seed}/${track}/${engine}"
  mkdir -p "$destination"

  echo "=== k=$k seed=$seed track=$track engine=$engine classes-per-edge=$PREFIXES_PER_EDGE ==="
  "$PYTHON" run_rq2.py \
    --k "$k" --seed "$seed" --batch-size "$BATCH_SIZE" \
    --workers 1 --engines "$engine" --tracks "$track" \
    --warmups "$WARMUPS" --repeats "$REPEATS" \
    --fec-min-savings "$FEC_MIN_SAVINGS" --no-audit-metrics \
    --workload-json "$canonical" --out-dir "$temp_dir"

  # Enforce byte-identical workload input before retaining the measurement.
  if ! cmp -s "$canonical" "$temp_dir/$stem.workload.json"; then
    echo "Workload changed during run: k=$k seed=$seed" >&2
    rm -rf "$temp_dir"
    exit 1
  fi

  mv "$temp_dir/$stem.results.json" "$destination/"
  mv "$temp_dir/$stem.summary.md" "$destination/"
  rm -rf "$temp_dir"
}

for k in "${ks[@]}"; do
  for seed in "${seeds[@]}"; do
    for track in "${tracks[@]}"; do
      for engine in "${engines[@]}"; do
        run_one "$k" "$seed" "$track" "$engine"
      done
    done
  done
done

echo "Baseline matrix complete: $OUTPUT_DIR"
echo "Summarize and validate it with:"
echo "  $PYTHON summarize_fec_baseline_matrix.py --input-dir \"$OUTPUT_DIR\" --expected-seeds \"${#seeds[@]}\""
