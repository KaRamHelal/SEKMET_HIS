#!/usr/bin/env bash
# Hash only tracked inputs to the Maven artifact graph, independent of release HEAD.
set -euo pipefail

repo_root="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
# shellcheck source=maven-input-paths.sh
source "$repo_root/tools/maven-input-paths.sh"
srx_maven_input_paths
git -C "$repo_root" ls-files -s -- "${SRX_MAVEN_INPUT_PATHS[@]}" \
  | LC_ALL=C sort \
  | sha256sum \
  | cut -d' ' -f1
