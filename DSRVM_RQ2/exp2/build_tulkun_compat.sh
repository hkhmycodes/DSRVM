#!/usr/bin/env bash
# Build pinned Tulkun with the documented DSRVM compatibility patch set.
# Patched Java sources are restored after packaging; only the generated JAR
# contains the compatibility fixes.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor/tulkun"
PATCH_ID="tulkun-compatibility-v3"
PATCH="$HERE/external_baselines/patches/${PATCH_ID}.patch"
MARKER="$VENDOR/target/dsrvm-${PATCH_ID}.txt"
EXPECTED_REVISION="e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326"

SOURCE_PATHS=(
  "src/main/java/org/sngroup/verifier/Node.java"
  "src/main/java/org/sngroup/verifier/Device.java"
  "src/main/java/org/sngroup/verifier/Trie.java"
  "src/main/java/org/sngroup/test/runner/SimulationRunner.java"
  "src/main/java/org/sngroup/test/evaluator/IncrementalEvaluator.java"
)
SOURCES=(
  "$VENDOR/src/main/java/org/sngroup/verifier/Node.java"
  "$VENDOR/src/main/java/org/sngroup/verifier/Device.java"
  "$VENDOR/src/main/java/org/sngroup/verifier/Trie.java"
  "$VENDOR/src/main/java/org/sngroup/test/runner/SimulationRunner.java"
  "$VENDOR/src/main/java/org/sngroup/test/evaluator/IncrementalEvaluator.java"
)

[[ -d "$VENDOR/.git" ]] || {
  echo "Missing pinned Tulkun checkout. Run: bash setup_external_baselines.sh" >&2
  exit 1
}
[[ -f "$PATCH" ]] || {
  echo "Missing Tulkun compatibility patch: $PATCH" >&2
  exit 1
}
for source in "${SOURCES[@]}"; do
  [[ -f "$source" ]] || {
    echo "Missing Tulkun source: $source" >&2
    exit 1
  }
done
command -v mvn >/dev/null 2>&1 || {
  echo "Maven is required to build Tulkun." >&2
  exit 1
}

actual_revision="$(git -C "$VENDOR" rev-parse HEAD)"
[[ "$actual_revision" == "$EXPECTED_REVISION" ]] || {
  echo "Tulkun revision mismatch: expected $EXPECTED_REVISION, got $actual_revision" >&2
  exit 1
}

if [[ -n "${JAVA_HOME_TULKUN:-}" ]]; then
  [[ -x "$JAVA_HOME_TULKUN/bin/java" ]] || {
    echo "Invalid JAVA_HOME_TULKUN: $JAVA_HOME_TULKUN" >&2
    exit 1
  }
  export JAVA_HOME="$JAVA_HOME_TULKUN"
  export PATH="$JAVA_HOME/bin:$PATH"
fi

echo "=== Tulkun Java ==="
java -version
echo "=== Maven ==="
mvn -version

rm -f "$MARKER" \
  "$VENDOR/target/dsrvm-tulkun-null-cib-guard-v1.txt" \
  "$VENDOR/target/dsrvm-tulkun-compatibility-v2.txt"
rm -f "$VENDOR/Tulkun.jar" "$VENDOR/target/Tulkun.jar"

backup_dir="$(mktemp -d)"
for source in "${SOURCES[@]}"; do
  cp "$source" "$backup_dir/$(basename "$source")"
done
restore_sources() {
  for source in "${SOURCES[@]}"; do
    cp "$backup_dir/$(basename "$source")" "$source"
  done
  rm -rf "$backup_dir"
}
trap restore_sources EXIT

cd "$VENDOR"
git apply --check "$PATCH"
git apply "$PATCH"
mvn -B -DskipTests clean package

patch_sha256="$(sha256sum "$PATCH" | awk '{print $1}')"
printf 'upstream_revision=%s\npatch_id=%s\npatch_sha256=%s\n' \
  "$EXPECTED_REVISION" "$PATCH_ID" "$patch_sha256" > "$MARKER"

restore_sources
trap - EXIT

actual_after="$(git -C "$VENDOR" rev-parse HEAD)"
[[ "$actual_after" == "$EXPECTED_REVISION" ]] || {
  echo "Tulkun checkout changed unexpectedly after build." >&2
  exit 1
}
if ! git -C "$VENDOR" diff --quiet -- "${SOURCE_PATHS[@]}"; then
  echo "Tulkun source was not restored to its pinned state." >&2
  exit 1
fi

echo "Tulkun compatibility JAR built."
echo "Upstream revision: $actual_after"
echo "Patch ID: $PATCH_ID"
echo "Patch SHA-256: $patch_sha256"
echo "Patch marker: $MARKER"
