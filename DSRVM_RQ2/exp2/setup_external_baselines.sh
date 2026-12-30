#!/usr/bin/env bash
# Clone the published external verifiers at immutable commits.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
mkdir -p "$VENDOR"

clone_pinned() {
  local name="$1" url="$2" branch="$3" sha="$4"
  local dest="$VENDOR/$name"

  if [[ -e "$dest" && ! -d "$dest/.git" ]]; then
    echo "ERROR: $dest exists but is not a Git checkout." >&2
    return 1
  fi

  if [[ ! -d "$dest/.git" ]]; then
    echo "Cloning $name..."
    git clone --branch "$branch" --single-branch "$url" "$dest"
  else
    local current_url
    current_url="$(git -C "$dest" remote get-url origin)"
    if [[ "$current_url" != "$url" ]]; then
      echo "ERROR: $dest has unexpected origin: $current_url" >&2
      return 1
    fi
    if [[ -n "$(git -C "$dest" status --porcelain)" ]]; then
      echo "ERROR: $dest has local modifications; refusing to overwrite them." >&2
      return 1
    fi
    git -C "$dest" fetch --tags origin "$branch"
  fi

  git -C "$dest" checkout --detach "$sha"
  local actual
  actual="$(git -C "$dest" rev-parse HEAD)"
  if [[ "$actual" != "$sha" ]]; then
    echo "ERROR: $name checkout mismatch: expected $sha, got $actual" >&2
    return 1
  fi
  printf '%-10s %s\n' "$name" "$actual"
}

clone_pinned \
  "apkeep" \
  "https://github.com/XJTU-NetVerify/apkeep.git" \
  "main" \
  "7b71bff46f247ca623d39ccab65c03c0ec01cb6b"

clone_pinned \
  "flash" \
  "https://github.com/snlab/flash.git" \
  "sigcomm22-artifact" \
  "b22993080047daaa3ab8cf8b21ad665b5a10dc86"

clone_pinned \
  "tulkun" \
  "https://github.com/sngroup-xmu/ddpv-public.git" \
  "main" \
  "e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326"

echo
echo "External verifier sources are available under:"
echo "  $VENDOR"
echo "Pinned revisions are documented in external_baselines/README.md."
echo "Build them with: bash build_external_baselines.sh"
