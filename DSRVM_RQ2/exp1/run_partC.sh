#!/usr/bin/env bash
# Run the independent RQ1 Part C DFA-conformance workload for several seeds.
# Run from this directory: bash run_partC.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

SEEDS="${SEEDS:-1 2 3 4 5}"
PER_CLASS="${PER_CLASS:-25}"
INGRESS="${INGRESS:-1}"
MAX_MUTATION_ATTEMPTS="${MAX_MUTATION_ATTEMPTS:-40}"
GENERATION_ATTEMPT_FACTOR="${GENERATION_ATTEMPT_FACTOR:-200}"
OUTPUT_DIR="${OUTPUT_DIR:-output/partC}"
PYTHON="${PYTHON:-python}"

mkdir -p "$OUTPUT_DIR"
SOURCE_COMMIT="$(git rev-parse HEAD)"
export DSRVM_SOURCE_COMMIT="$SOURCE_COMMIT"

for seed in $SEEDS; do
    out="$OUTPUT_DIR/seed-$seed.json"
    if [[ -e "$out" && "${ALLOW_OVERWRITE:-0}" != "1" ]]; then
        echo "Refusing to overwrite existing result: $out" >&2
        echo "Set ALLOW_OVERWRITE=1 only when intentionally replacing this run." >&2
        exit 2
    fi

    echo "=== RQ1 Part C: seed=$seed per_class=$PER_CLASS ==="
    "$PYTHON" partC.py \
        --seed "$seed" \
        --per-class "$PER_CLASS" \
        --ingress "$INGRESS" \
        --max-mutation-attempts "$MAX_MUTATION_ATTEMPTS" \
        --generation-attempt-factor "$GENERATION_ATTEMPT_FACTOR" \
        --out "$out"
done

# shellcheck disable=SC2086
"$PYTHON" summarize_partC.py \
    --input-dir "$OUTPUT_DIR" \
    --seeds $SEEDS \
    --out-dir "$OUTPUT_DIR/summary"

echo "Part C outputs: $OUTPUT_DIR"
echo "Source commit:  $SOURCE_COMMIT"
