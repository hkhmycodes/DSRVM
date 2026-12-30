#!/usr/bin/env bash
# Apply the documented Tulkun v4 compatibility fixes directly to the pinned
# local source checkout, then build the patched JAR. Source changes are kept
# in place for inspection; use --restore-latest to restore the saved originals.
set -euo pipefail

EXPECTED_REVISION="e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326"
PATCH_ID="tulkun-compatibility-v4"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Accept either a script stored in exp2 or a downloaded script launched from
# the exp2 directory. DSRVM_EXP2_DIR can override auto-detection.
if [[ -n "${DSRVM_EXP2_DIR:-}" ]]; then
  EXP2_DIR="$(cd "${DSRVM_EXP2_DIR}" && pwd)"
elif [[ -d "${SCRIPT_DIR}/vendor/tulkun/.git" ]]; then
  EXP2_DIR="${SCRIPT_DIR}"
elif [[ -d "${PWD}/vendor/tulkun/.git" ]]; then
  EXP2_DIR="$(cd "${PWD}" && pwd)"
elif [[ -d "${PWD}/DSRVM_RQ2/exp2/vendor/tulkun/.git" ]]; then
  EXP2_DIR="$(cd "${PWD}/DSRVM_RQ2/exp2" && pwd)"
else
  echo "ERROR: cannot locate DSRVM_RQ2/exp2/vendor/tulkun/.git." >&2
  echo "Run this script from DSRVM_RQ2/exp2, or set DSRVM_EXP2_DIR." >&2
  exit 1
fi

PATCH_FILE="${EXP2_DIR}/external_baselines/patches/${PATCH_ID}.patch"
VENDOR="${EXP2_DIR}/vendor/tulkun"
BACKUP_ROOT="${VENDOR}/.dsrvm-backups"

MODE="${1:---build}"
case "${MODE}" in
  --build|--patch-only|--restore-latest) ;;
  *)
    echo "Usage: $0 [--build|--patch-only|--restore-latest]" >&2
    exit 2
    ;;
esac

SOURCE_PATHS=(
  "src/main/java/org/sngroup/verifier/Node.java"
  "src/main/java/org/sngroup/verifier/Device.java"
  "src/main/java/org/sngroup/verifier/Trie.java"
  "src/main/java/org/sngroup/test/runner/SimulationRunner.java"
  "src/main/java/org/sngroup/test/evaluator/IncrementalEvaluator.java"
)

if [[ ! -d "${VENDOR}/.git" ]]; then
  echo "ERROR: missing Tulkun checkout: ${VENDOR}" >&2
  echo "Run setup_external_baselines.sh from ${EXP2_DIR} first." >&2
  exit 1
fi

if [[ "${MODE}" == "--restore-latest" ]]; then
  [[ -d "${BACKUP_ROOT}" ]] || {
    echo "ERROR: no backup directory found at ${BACKUP_ROOT}" >&2
    exit 1
  }
  BACKUP_DIR="$(find "${BACKUP_ROOT}" -mindepth 1 -maxdepth 1 -type d -name 'tulkun-v4-*' -printf '%T@ %p\n' | sort -nr | head -n1 | cut -d' ' -f2-)"
  [[ -n "${BACKUP_DIR}" && -d "${BACKUP_DIR}" ]] || {
    echo "ERROR: no Tulkun v4 backup found." >&2
    exit 1
  }
  for rel in "${SOURCE_PATHS[@]}"; do
    [[ -f "${BACKUP_DIR}/${rel}" ]] || {
      echo "ERROR: backup is incomplete: ${BACKUP_DIR}/${rel}" >&2
      exit 1
    }
  done
  for rel in "${SOURCE_PATHS[@]}"; do
    cp -p "${BACKUP_DIR}/${rel}" "${VENDOR}/${rel}"
  done
  rm -f "${VENDOR}/target/dsrvm-${PATCH_ID}.txt"
  echo "Restored Tulkun source files from: ${BACKUP_DIR}"
  echo "Note: the previously built JAR was not restored. Rebuild the desired version before benchmarking."
  exit 0
fi

[[ -f "${PATCH_FILE}" ]] || {
  echo "ERROR: patch file not found: ${PATCH_FILE}" >&2
  echo "Place tulkun-compatibility-v4.patch in external_baselines/patches/." >&2
  exit 1
}

ACTUAL_REVISION="$(git -C "${VENDOR}" rev-parse HEAD)"
if [[ "${ACTUAL_REVISION}" != "${EXPECTED_REVISION}" ]]; then
  echo "ERROR: wrong Tulkun revision." >&2
  echo "Expected: ${EXPECTED_REVISION}" >&2
  echo "Actual:   ${ACTUAL_REVISION}" >&2
  exit 1
fi

for rel in "${SOURCE_PATHS[@]}"; do
  [[ -f "${VENDOR}/${rel}" ]] || {
    echo "ERROR: missing source file: ${VENDOR}/${rel}" >&2
    exit 1
  }
done

# Refuse to overwrite any existing local edits in the files being patched.
if ! git -C "${VENDOR}" diff --quiet -- "${SOURCE_PATHS[@]}" || \
   ! git -C "${VENDOR}" diff --cached --quiet -- "${SOURCE_PATHS[@]}"; then
  echo "ERROR: one or more Tulkun source files already have local changes." >&2
  echo "Inspect: git -C '${VENDOR}' diff -- ${SOURCE_PATHS[*]}" >&2
  echo "Restore or manually review those changes before applying v4." >&2
  exit 1
fi

command -v git >/dev/null 2>&1 || { echo "ERROR: git is required." >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { echo "ERROR: sha256sum is required." >&2; exit 1; }

# Verify the patch applies cleanly before creating backups or touching source.
(
  cd "${VENDOR}"
  git apply --check "${PATCH_FILE}"
)

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="${BACKUP_ROOT}/tulkun-v4-${STAMP}"
mkdir -p "${BACKUP_DIR}"
for rel in "${SOURCE_PATHS[@]}"; do
  mkdir -p "${BACKUP_DIR}/$(dirname "${rel}")"
  cp -p "${VENDOR}/${rel}" "${BACKUP_DIR}/${rel}"
done

rollback_on_error() {
  local status=$?
  if [[ ${status} -ne 0 && -d "${BACKUP_DIR}" ]]; then
    echo "A failure occurred; restoring the five source files from backup." >&2
    for rel in "${SOURCE_PATHS[@]}"; do
      if [[ -f "${BACKUP_DIR}/${rel}" ]]; then
        cp -p "${BACKUP_DIR}/${rel}" "${VENDOR}/${rel}"
      fi
    done
  fi
  exit "${status}"
}
trap rollback_on_error EXIT

(
  cd "${VENDOR}"
  git apply "${PATCH_FILE}"
)

# Confirm every intended v4 source marker is present before attempting a build.
grep -q 'public synchronized void showIngressResult()' "${VENDOR}/src/main/java/org/sngroup/verifier/Node.java"
grep -q 'oldCibsToProcess' "${VENDOR}/src/main/java/org/sngroup/verifier/Node.java"
grep -q 'public boolean remove(Rule rule)' "${VENDOR}/src/main/java/org/sngroup/verifier/Trie.java"
grep -q 'trie.remove(rule);' "${VENDOR}/src/main/java/org/sngroup/verifier/Device.java"
grep -q 'public int showIngressResults()' "${VENDOR}/src/main/java/org/sngroup/test/runner/SimulationRunner.java"
grep -q 'DSRVM_FINAL_INCREMENTAL_SNAPSHOT_INGRESS_COUNT=' "${VENDOR}/src/main/java/org/sngroup/test/evaluator/IncrementalEvaluator.java"

if [[ "${MODE}" == "--patch-only" ]]; then
  trap - EXIT
  echo "Tulkun v4 source patch applied (build not run)."
  echo "Backup: ${BACKUP_DIR}"
  echo "Review: git -C '${VENDOR}' diff -- ${SOURCE_PATHS[*]}"
  exit 0
fi

command -v mvn >/dev/null 2>&1 || {
  echo "ERROR: Maven is required to build Tulkun." >&2
  exit 1
}

if [[ -n "${JAVA_HOME_TULKUN:-}" ]]; then
  [[ -x "${JAVA_HOME_TULKUN}/bin/java" ]] || {
    echo "ERROR: JAVA_HOME_TULKUN does not contain bin/java: ${JAVA_HOME_TULKUN}" >&2
    exit 1
  }
  export JAVA_HOME="${JAVA_HOME_TULKUN}"
  export PATH="${JAVA_HOME}/bin:${PATH}"
fi

# Remove any old compatibility marker so a previous v3 JAR cannot be mistaken
# for the newly built v4 artifact. Maven clean removes the old target directory.
rm -f "${VENDOR}/target/dsrvm-tulkun-compatibility-v3.txt" \
      "${VENDOR}/target/dsrvm-tulkun-compatibility-v2.txt" \
      "${VENDOR}/target/dsrvm-tulkun-null-cib-guard-v1.txt"

cd "${VENDOR}"
echo "=== Java ==="
java -version
echo "=== Maven ==="
mvn -version
mvn -B -DskipTests clean package

BUILT_JAR="$(find "${VENDOR}" -maxdepth 4 -type f -name '*.jar' \
  ! -name '*-sources.jar' ! -name '*-javadoc.jar' -print | sort | head -n1)"
if [[ -z "${BUILT_JAR}" ]]; then
  echo "ERROR: Maven completed but no executable Tulkun JAR was found." >&2
  exit 1
fi

PATCH_SHA256="$(sha256sum "${PATCH_FILE}" | awk '{print $1}')"
mkdir -p "${VENDOR}/target"
printf 'upstream_revision=%s\npatch_id=%s\npatch_sha256=%s\n' \
  "${EXPECTED_REVISION}" "${PATCH_ID}" "${PATCH_SHA256}" \
  > "${VENDOR}/target/dsrvm-${PATCH_ID}.txt"

trap - EXIT

echo
echo "Tulkun v4 source patch applied and Maven build completed."
echo "Upstream revision: ${ACTUAL_REVISION}"
echo "Patch SHA-256: ${PATCH_SHA256}"
echo "Built JAR: ${BUILT_JAR}"
echo "Patch marker: ${VENDOR}/target/dsrvm-${PATCH_ID}.txt"
echo "Source backup: ${BACKUP_DIR}"
echo "Source changes have been left in place for inspection."
echo
echo "IMPORTANT: the DSRVM Python runner still needs its v4 marker/parser update."
echo "Do not run the external-baseline-comparison until that runner update is committed."
echo "Rollback command: bash '$0' --restore-latest"
