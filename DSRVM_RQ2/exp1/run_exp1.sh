#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Experiment 1 orchestrator --- Semantic Consistency (RQ1)
#
#   ./run_exp1.sh --quick                 smoke run (about 1 minute)
#   ./run_exp1.sh                         full run (5 seeds)
#   ./run_exp1.sh --jobs 4                run seeds in parallel
#   ./run_exp1.sh --ovs                   also run the OVS cross-check (needs OVS)
#   ./run_exp1.sh --no-selftest           skip the injected-bug self-test
#   ./run_exp1.sh --dnf-prob 0 --rewrite-prob 0     conjunctive/identity only
#
# Exit status: 0 iff every check passed (see results/report.md).
# ---------------------------------------------------------------------------
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

SEEDS=(1 2 3 4 5)
OUT_DIR="results"
PART_A_PER_CLASS=25
PART_B_SCENARIOS=50
PART_B_EVENTS=20
INGRESS=1
QUICK=0
JOBS=1
OVS=0
SELFTEST=1
OVS_PER_CLASS=6
GEN_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --quick) QUICK=1; shift ;;
    --seeds) shift; SEEDS=()
      while [[ $# -gt 0 && ! "$1" =~ ^-- ]]; do SEEDS+=("$1"); shift; done ;;
    --out) OUT_DIR="$2"; shift 2 ;;
    --per-class) PART_A_PER_CLASS="$2"; shift 2 ;;
    --scenarios) PART_B_SCENARIOS="$2"; shift 2 ;;
    --events) PART_B_EVENTS="$2"; shift 2 ;;
    --ingress) INGRESS="$2"; shift 2 ;;
    --jobs) JOBS="$2"; shift 2 ;;
    --ovs) OVS=1; shift ;;
    --no-selftest) SELFTEST=0; shift ;;
    --dnf-prob) GEN_ARGS+=(--dnf-prob "$2"); shift 2 ;;
    --rewrite-prob) GEN_ARGS+=(--rewrite-prob "$2"); shift 2 ;;
    --general-match-prob) GEN_ARGS+=(--general-match-prob "$2"); shift 2 ;;
    --general-rewrite-prob) GEN_ARGS+=(--general-rewrite-prob "$2"); shift 2 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

if [[ "$QUICK" -eq 1 ]]; then
  SEEDS=(1)
  PART_A_PER_CLASS=2
  PART_B_SCENARIOS=3
  PART_B_EVENTS=5
  OVS_PER_CLASS=2
  SELFTEST=0
fi

PY="${PYTHON:-python3}"
mkdir -p "$OUT_DIR"
FAIL=0

echo "=============================================================="
echo " Experiment 1 --- Semantic Consistency (RQ1)"
echo " seeds            : ${SEEDS[*]}   (jobs: $JOBS)"
echo " out dir          : $OUT_DIR"
echo " Part A per class : $PART_A_PER_CLASS (exact accepted)"
echo " Part B scenarios : $PART_B_SCENARIOS x $PART_B_EVENTS effective events"
echo " generator flags  : ${GEN_ARGS[*]:-(defaults)}"
echo "=============================================================="

run_seeds() {   # run_seeds <script> <out-prefix> <extra args...>
  local script="$1" prefix="$2"; shift 2
  printf '%s\n' "${SEEDS[@]}" | xargs -P "$JOBS" -I{} \
    "$PY" "$script" --seed {} "$@" --out "$OUT_DIR/${prefix}_seed{}.json" "${GEN_ARGS[@]}" \
    || FAIL=1
}

echo; echo "[1] Part A --- fault-directed semantic tests"
run_seeds partA.py partA --per-class "$PART_A_PER_CLASS" --ingress "$INGRESS"

echo; echo "[2] Part B --- runtime transition tests"
run_seeds partB.py partB --scenarios "$PART_B_SCENARIOS" --events "$PART_B_EVENTS" --ingress "$INGRESS"

echo; echo "[3] Direct table-miss test"
"$PY" table_miss.py --out "$OUT_DIR/tablemiss.json" || FAIL=1

if [[ "$SELFTEST" -eq 1 ]]; then
  echo; echo "[4] Harness self-test (injected DSRVM bugs)"
  "$PY" selftest.py --out "$OUT_DIR/selftest.json" || FAIL=1
fi

echo; echo "[5] General Boolean + device-decomposition self-test"
"$PY" generalized_selftest.py --out "$OUT_DIR/generalized_selftest.json" || FAIL=1

if [[ "$OVS" -eq 1 ]]; then
  echo; echo "[6] OVS cross-check (supplementary)"
  bash supplementary/start_ovs_userspace.sh || true
  "$PY" supplementary/ovs_crosscheck.py --seed "${SEEDS[0]}" \
      --per-class "$OVS_PER_CLASS" --out "$OUT_DIR/ovs.json" || FAIL=1
fi

echo; echo "[report] aggregating $OUT_DIR"
"$PY" report.py --in-dir "$OUT_DIR" --out "$OUT_DIR/report.md" || FAIL=1

echo
if [[ "$FAIL" -eq 0 ]]; then
  echo "ALL CHECKS PASSED.  Summary: $OUT_DIR/report.md   LaTeX table: $OUT_DIR/table_partA.tex"
else
  echo "SOME CHECKS FAILED.  See $OUT_DIR/report.md and the per-seed JSON files."
fi
exit "$FAIL"
