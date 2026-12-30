#!/usr/bin/env bash
set -euo pipefail

# Full external-baseline matrix driver. Run the k=4 smoke test first.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON_RUNNER="$(printenv PYTHON_RUNNER || echo python3)"
K_VALUES="$(printenv K_VALUES || echo '4 8 16')"
SEEDS="$(printenv SEEDS || echo '1 2 3 4 5')"
BATCH_SIZE="$(printenv BATCH_SIZE || echo 4)"
WARMUPS="$(printenv WARMUPS || echo 1)"
REPEATS="$(printenv REPEATS || echo 5)"
TOOLS="$(printenv TOOLS || echo 'flash tulkun apkeep')"
JAVA_HEAP="$(printenv JAVA_HEAP || echo 4g)"
TIMEOUT="$(printenv TIMEOUT || echo 3600)"

for k in $K_VALUES; do
  for seed in $SEEDS; do
    echo "=== external baselines: k=$k seed=$seed batch=$BATCH_SIZE ==="
    # shellcheck disable=SC2086
    "$PYTHON_RUNNER" external_baselines/run_external_baselines.py \
      --k "$k" \
      --seed "$seed" \
      --batch-size "$BATCH_SIZE" \
      --warmups "$WARMUPS" \
      --repeats "$REPEATS" \
      --java-heap "$JAVA_HEAP" \
      --timeout "$TIMEOUT" \
      --tools $TOOLS
  done
done
