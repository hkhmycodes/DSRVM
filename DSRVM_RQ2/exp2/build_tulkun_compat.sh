#!/usr/bin/env bash
# Build pinned Tulkun with the documented DSRVM null-CIB compatibility patch.
# The upstream source file is restored after packaging; only the generated JAR
# contains the patched class.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor/tulkun"
PATCH="$HERE/external_baselines/patches/tulkun-null-cib-guard.patch"
SOURCE="$VENDOR/src/main/java/org/sngroup/verifier/Node.java"
MARKER="$VENDOR/target/dsrvm-tulkun-null-cib-guard-v1.txt"
EXPECTED_REVISION="e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326"

[[ -d "$VENDOR/.git" ]] || {
  echo "Missing pinned Tulkun checkout. Run: bash setup_external_baselines.sh" >&2
  exit 1
}
[[ -f "$PATCH" && -f "$SOURCE" ]] || {
  echo "Missing Tulkun patch or source: $PATCH / $SOURCE" >&2
  exit 1
}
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

rm -f "$MARKER" "$VENDOR/Tulkun.jar" "$VENDOR/target/Tulkun.jar"
source_backup="$(mktemp)"
cp "$SOURCE" "$source_backup"
restore_source() {
  cp "$source_backup" "$SOURCE"
  rm -f "$source_backup"
}
trap restore_source EXIT

cd "$VENDOR"
git apply --check "$PATCH"
git apply "$PATCH"
mvn -B -DskipTests clean package

patch_sha256="$(sha256sum "$PATCH" | awk '{print $1}')"
printf 'upstream_revision=%s\npatch_id=tulkun-null-cib-guard-v1\npatch_sha256=%s\n' \
  "$EXPECTED_REVISION" "$patch_sha256" > "$MARKER"

restore_source
trap - EXIT

actual_after="$(git -C "$VENDOR" rev-parse HEAD)"
[[ "$actual_after" == "$EXPECTED_REVISION" ]] || {
  echo "Tulkun checkout changed unexpectedly after build." >&2
  exit 1
}
if ! git -C "$VENDOR" diff --quiet -- src/main/java/org/sngroup/verifier/Node.java; then
  echo "Tulkun source was not restored to its pinned state." >&2
  exit 1
fi

echo "Tulkun compatibility JAR built."
echo "Upstream revision: $actual_after"
echo "Patch SHA-256: $patch_sha256"
echo "Patch marker: $MARKER"
