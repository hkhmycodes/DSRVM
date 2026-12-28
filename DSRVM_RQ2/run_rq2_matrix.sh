#!/usr/bin/env bash
# Example full matrix driver. Adjust K_VALUES/BATCH_VALUES to available RAM/CPU.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"
OUT="${OUT:-exp2/output/rq2-matrix}"
SEEDS=(1 2 3 4 5)
K_VALUES=(4 8 12 16)
WORKERS=(1 2 4 8)

"$PYTHON" -m unittest discover -s exp2 -p 'test*.py' -v
mkdir -p "$OUT"
for k in "${K_VALUES[@]}"; do
  edge_count=$((k*k/2))
  for batch in 1 4 8 16; do
    if (( batch >= edge_count )); then continue; fi
    for seed in "${SEEDS[@]}"; do
      run_out="$OUT/k${k}-b${batch}-s${seed}"
      "$PYTHON" exp2/run_rq2.py \
        --k "$k" --batch-size "$batch" --seed "$seed" \
        --workers "${WORKERS[@]}" \
        --engines rebuild incremental-interval incremental-safe-set incremental-fec incremental-fec \
        --tracks reach loop --warmups 2 --repeats 10 \
        --out-dir "$run_out"
    done
  done
done
