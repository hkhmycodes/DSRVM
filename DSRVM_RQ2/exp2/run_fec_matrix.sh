#!/usr/bin/env bash
# Reproducible FEC policy matrix: k=4/8/16, five independent seeds,
# five measured repetitions per configuration.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

PYTHON="${PYTHON:-python3}"
echo "Using interpreter: $("$PYTHON" --version 2>&1) ($PYTHON)"
BATCH_SIZE="${BATCH_SIZE:-4}"
OUTPUT_DIR="${OUTPUT_DIR:-output/fec-hybrid-sweep}"
K_VALUES="${K_VALUES:-4 8 16}"
SEEDS="${SEEDS:-1 2 3 4 5}"
FEC_THRESHOLDS="${FEC_THRESHOLDS:-0.0 0.1 0.2 0.3 0.4 0.5}"
WARMUPS="${WARMUPS:-1}"
REPEATS="${REPEATS:-5}"

read -r -a ks <<< "$K_VALUES"
read -r -a seeds <<< "$SEEDS"
read -r -a thresholds <<< "$FEC_THRESHOLDS"

for k in "${ks[@]}"; do
  for seed in "${seeds[@]}"; do
    echo "=== FEC policy matrix: k=$k seed=$seed ==="
    "$PYTHON" run_rq2.py \
      --k "$k" \
      --seed "$seed" \
      --batch-size "$BATCH_SIZE" \
      --workers 1 \
      --engines incremental-fec-cached incremental-fec \
      --tracks reach loop \
      --warmups "$WARMUPS" \
      --repeats "$REPEATS" \
      --fec-min-savings "${thresholds[@]}" \
      --out-dir "$OUTPUT_DIR"
  done
done

echo "Matrix complete. Results are under $OUTPUT_DIR."
