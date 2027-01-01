#!/usr/bin/env bash
# Post-process completed full-generalized-v1 RQ1 data. Does not rerun exp1.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"
RESULTS_DIR="results/full-generalized-v1"
if [ "$#" -gt 0 ]; then RESULTS_DIR="$1"; fi
PYTHON_BIN="${PYTHON:-python3}"

echo "[1/2] Validate inputs and generate reports, tables, CSV, aggregate JSON and hashes"
"$PYTHON_BIN" process_full_generalized.py --in-dir "$RESULTS_DIR"

echo "[2/2] Generate vector SVG figures"
"$PYTHON_BIN" plot_full_generalized.py --results-dir "$RESULTS_DIR"

echo "Completed post-processing: $RESULTS_DIR"
