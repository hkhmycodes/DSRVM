#!/usr/bin/env bash
# Build the three separate upstream projects without installing system packages.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"

for name in apkeep flash tulkun; do
  if [[ ! -d "$VENDOR/$name/.git" ]]; then
    echo "Missing $VENDOR/$name; first run: bash setup_external_baselines.sh" >&2
    exit 1
  fi
done

command -v mvn >/dev/null 2>&1 || {
  echo "Maven is required. Install a Maven 3.8+ release and retry." >&2
  exit 1
}

show_java() {
  local label="$1" java_home="$2"
  if [[ -n "$java_home" ]]; then
    [[ -x "$java_home/bin/java" ]] || {
      echo "Invalid JAVA_HOME for $label: $java_home" >&2
      return 1
    }
    export JAVA_HOME="$java_home"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  echo "=== $label Java ==="
  java -version
  echo "=== Maven ==="
  mvn -version
}

echo "Building APKeep (upstream documents JDK 11 / Maven 3.9.x)..."
(
  if [[ -n "${JAVA_HOME_APKEEP:-}" ]]; then
    export JAVA_HOME="$JAVA_HOME_APKEEP"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  show_java "APKeep" ""
  cd "$VENDOR/apkeep"
  # The upstream POM spells this Maven Central artifact as JDD; its published
  # coordinate is lowercase jdd. This build-only compatibility edit is local.
  if grep -q '<artifactId>JDD</artifactId>' pom.xml; then
    sed -i 's|<artifactId>JDD</artifactId>|<artifactId>jdd</artifactId>|' pom.xml
  fi
  mvn -B -DskipTests package
)

echo "Building Flash (artifact POM targets JDK 17)..."
(
  if [[ -n "${JAVA_HOME_FLASH:-}" ]]; then
    export JAVA_HOME="$JAVA_HOME_FLASH"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  show_java "Flash" ""
  cd "$VENDOR/flash"
  mvn -B -DskipTests assembly:assembly
  jar_path="target/flash-public-1.0-SNAPSHOT-jar-with-dependencies.jar"
  if [[ -f "$jar_path" ]]; then
    cp "$jar_path" flash.jar
  else
    echo "Flash assembly did not produce $jar_path" >&2
    exit 1
  fi
)

echo "Preparing Tulkun planner environment (Python 3.9+)..."
(
  if [[ -n "${JAVA_HOME_TULKUN:-}" ]]; then
    export JAVA_HOME="$JAVA_HOME_TULKUN"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  show_java "Tulkun" ""
  cd "$VENDOR/tulkun"
  python3 -c 'import sys; assert sys.version_info >= (3, 9), "Tulkun planner requires Python 3.9+"'
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r scripts/requirements.txt
  mvn -B -DskipTests package
)

echo
echo "Builds completed. This prepares the upstream programs; it does not yet"
echo "translate the DSRVM workload or run the cross-tool benchmark."
echo "See external_baselines/README.md for versions, launch points, and caveats."
