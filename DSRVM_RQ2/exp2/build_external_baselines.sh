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
  local label="$1"
  echo "=== $label Java ==="
  java -version
  echo "=== Maven ==="
  mvn -version
}

echo "Building APKeep (upstream documents JDK 11 / Maven 3.9.x)..."
(
  if [[ -n "${JAVA_HOME_APKEEP:-}" ]]; then
    [[ -x "$JAVA_HOME_APKEEP/bin/java" ]] || {
      echo "Invalid JAVA_HOME_APKEEP: $JAVA_HOME_APKEEP" >&2
      exit 1
    }
    export JAVA_HOME="$JAVA_HOME_APKEEP"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  show_java "APKeep"
  cd "$VENDOR/apkeep"

  # The upstream POM spells this Maven Central artifact as JDD; the published
  # coordinate is lowercase jdd. Apply this local build-only edit, then restore
  # the exact pinned POM even if Maven fails.
  pom_backup="$(mktemp)"
  cp pom.xml "$pom_backup"
  restore_pom() {
    cp "$pom_backup" pom.xml
    rm -f "$pom_backup"
  }
  trap restore_pom EXIT
  if grep -q '<artifactId>JDD</artifactId>' pom.xml; then
    sed -i 's|<artifactId>JDD</artifactId>|<artifactId>jdd</artifactId>|' pom.xml
  fi
  # The pinned upstream POM does not set a compiler level; Maven Compiler Plugin 3.1
  # defaults to Java 5, which JDK 11 rejects. Target Java 8 bytecode explicitly.
  mvn -B -DskipTests -Dmaven.compiler.source=8 -Dmaven.compiler.target=8 package
  restore_pom
  trap - EXIT
)

# Allow validating APKeep independently before installing the JDKs required by
# Flash and Tulkun. Invoke with: bash build_external_baselines.sh --apkeep-only
if [[ "${1:-}" == "--apkeep-only" ]]; then
  echo "APKeep build completed. Flash and Tulkun were intentionally skipped."
  exit 0
fi

echo "Building Flash (artifact POM targets JDK 17)..."
(
  if [[ -n "${JAVA_HOME_FLASH:-}" ]]; then
    [[ -x "$JAVA_HOME_FLASH/bin/java" ]] || {
      echo "Invalid JAVA_HOME_FLASH: $JAVA_HOME_FLASH" >&2
      exit 1
    }
    export JAVA_HOME="$JAVA_HOME_FLASH"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  show_java "Flash"
  cd "$VENDOR/flash"

  # Flash's pinned POM keeps the assembly plugin under pluginManagement only
  # and the old assembly:assembly goal was removed in Assembly Plugin 3.x.
  # Temporarily activate the configured single goal in the package lifecycle.
  pom_backup="$(mktemp)"
  cp pom.xml "$pom_backup"
  restore_flash_pom() {
    cp "$pom_backup" pom.xml
    rm -f "$pom_backup"
  }
  trap restore_flash_pom EXIT
  python3 - <<'PYFLASH'
import xml.etree.ElementTree as ET

pom = "pom.xml"
ns = "http://maven.apache.org/POM/4.0.0"
ET.register_namespace("", ns)
q = lambda name: f"{{{ns}}}{name}"

tree = ET.parse(pom)
root = tree.getroot()
build = root.find(q("build"))
if build is None:
    build = ET.SubElement(root, q("build"))
plugins = build.find(q("plugins"))
if plugins is None:
    plugins = ET.SubElement(build, q("plugins"))

plugin = None
for item in plugins.findall(q("plugin")):
    if item.findtext(q("artifactId")) == "maven-assembly-plugin":
        plugin = item
        break
if plugin is None:
    plugin = ET.SubElement(plugins, q("plugin"))

def set_text(parent, tag, value):
    node = parent.find(q(tag))
    if node is None:
        node = ET.SubElement(parent, q(tag))
    node.text = value
    return node

set_text(plugin, "groupId", "org.apache.maven.plugins")
set_text(plugin, "artifactId", "maven-assembly-plugin")
set_text(plugin, "version", "3.7.1")

configuration = plugin.find(q("configuration"))
if configuration is None:
    configuration = ET.SubElement(plugin, q("configuration"))
archive = configuration.find(q("archive"))
if archive is None:
    archive = ET.SubElement(configuration, q("archive"))
manifest = archive.find(q("manifest"))
if manifest is None:
    manifest = ET.SubElement(archive, q("manifest"))
set_text(manifest, "mainClass", "org.snlab.evaluation.Main")
descriptor_refs = configuration.find(q("descriptorRefs"))
if descriptor_refs is None:
    descriptor_refs = ET.SubElement(configuration, q("descriptorRefs"))
set_text(descriptor_refs, "descriptorRef", "jar-with-dependencies")

executions = plugin.find(q("executions"))
if executions is None:
    executions = ET.SubElement(plugin, q("executions"))
execution = None
for item in executions.findall(q("execution")):
    if item.findtext(q("id")) == "dsrvm-flash-assembly":
        execution = item
        break
if execution is None:
    execution = ET.SubElement(executions, q("execution"))
set_text(execution, "id", "dsrvm-flash-assembly")
set_text(execution, "phase", "package")
goals = execution.find(q("goals"))
if goals is None:
    goals = ET.SubElement(execution, q("goals"))
if not any(g.text == "single" for g in goals.findall(q("goal"))):
    ET.SubElement(goals, q("goal")).text = "single"

tree.write(pom, encoding="UTF-8", xml_declaration=True)
PYFLASH

  mvn -B -DskipTests package
  restore_flash_pom
  trap - EXIT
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
    [[ -x "$JAVA_HOME_TULKUN/bin/java" ]] || {
      echo "Invalid JAVA_HOME_TULKUN: $JAVA_HOME_TULKUN" >&2
      exit 1
    }
    export JAVA_HOME="$JAVA_HOME_TULKUN"
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  show_java "Tulkun"
  cd "$VENDOR/tulkun"
  python3 -c 'import sys; assert sys.version_info >= (3, 9), "Tulkun planner requires Python 3.9+"'
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r scripts/requirements.txt

  # Tulkun's pinned update propagation has a null-collection bug in
  # Node.updateByChange(): it unconditionally addAll()s the null-action CIB
  # collection even when the map has no such entry. Apply our narrow,
  # version-checked compatibility patch only while compiling the JAR, then
  # restore the exact pinned upstream source. The generated JAR therefore
  # contains the patch while the vendor Git checkout remains clean/pinned.
  tulkun_patch="$HERE/external_baselines/patches/tulkun-null-cib-guard.patch"
  tulkun_source="$VENDOR/tulkun/src/main/java/org/sngroup/verifier/Node.java"
  tulkun_marker="$VENDOR/tulkun/target/dsrvm-tulkun-null-cib-guard-v1.txt"
  [[ -f "$tulkun_patch" && -f "$tulkun_source" ]] || {
    echo "Missing Tulkun patch or source: $tulkun_patch / $tulkun_source" >&2
    exit 1
  }
  rm -f "$tulkun_marker"
  tulkun_source_backup="$(mktemp)"
  cp "$tulkun_source" "$tulkun_source_backup"
  restore_tulkun_source() {
    cp "$tulkun_source_backup" "$tulkun_source"
    rm -f "$tulkun_source_backup"
  }
  trap restore_tulkun_source EXIT
  git -C "$VENDOR/tulkun" apply --check "$tulkun_patch"
  git -C "$VENDOR/tulkun" apply "$tulkun_patch"
  mvn -B -DskipTests package
  tulkun_patch_sha256="$(sha256sum "$tulkun_patch" | awk '{print $1}')"
  printf 'upstream_revision=%s\\npatch_id=tulkun-null-cib-guard-v1\\npatch_sha256=%s\\n' \\
    "e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326" "$tulkun_patch_sha256" > "$tulkun_marker"
  restore_tulkun_source
  trap - EXIT
)

echo
echo "Builds completed. This prepares the upstream programs; it does not yet"
echo "translate the DSRVM workload or run the cross-tool benchmark."
echo "See external_baselines/README.md for versions, launch points, and caveats."
