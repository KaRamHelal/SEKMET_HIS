#!/usr/bin/env bash
# Prove B3 classification without weakening or exercising application behavior.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AUDIT="$ROOT/tools/audit-application-downloads.py"
FIXTURE_DIR="$(mktemp -d /tmp/srx-application-download-audit.XXXXXX)"
trap 'rm -rf "$FIXTURE_DIR"' EXIT

cat > "$FIXTURE_DIR/allowed.log" <<'EOF'
Downloading from central: https://repo.maven.apache.org/maven2/org/example/library/1.0/library-1.0.jar
Downloading from custom: https://packages.example.invalid/maven/com/example/library/1.0/library-1.0.jar
curl -fsSL https://github.com/krallin/tini/releases/download/v0.19.0/tini
See documentation at https://example.invalid/reference/source-ownership
curl -fsS http://localhost:8080/health
EOF

cat > "$FIXTURE_DIR/blocked.log" <<'EOF'
git clone https://github.com/openmrs/openmrs-core.git
wget https://github.com/openmrs/openmrs-core/archive/refs/tags/2.8.8.tar.gz
curl -fsSL https://downloads.example.invalid/unowned-application.tar.gz
Downloading from central: https://repo.maven.apache.org/maven2/org/openmrs/api/openmrs-api/2.8.8/openmrs-api-2.8.8.jar
EOF

python3 "$AUDIT" inventory
python3 "$AUDIT" confirm "$FIXTURE_DIR/allowed.log"
python3 "$AUDIT" discover "$FIXTURE_DIR/blocked.log" > "$FIXTURE_DIR/discover.out"
grep -q 'remote source checkout' "$FIXTURE_DIR/discover.out"
grep -q 'imported application repository' "$FIXTURE_DIR/discover.out"
grep -q 'unknown network artifact' "$FIXTURE_DIR/discover.out"
grep -q 'locally owned Maven application artifact' "$FIXTURE_DIR/discover.out"
if python3 "$AUDIT" confirm "$FIXTURE_DIR/blocked.log" > "$FIXTURE_DIR/confirm.out" 2>&1; then
  echo "confirm accepted unclosed application downloads" >&2
  exit 1
fi
grep -q 'remote source checkout' "$FIXTURE_DIR/confirm.out"
grep -q 'imported application repository' "$FIXTURE_DIR/confirm.out"
grep -q 'unknown network artifact' "$FIXTURE_DIR/confirm.out"
grep -q 'locally owned Maven application artifact' "$FIXTURE_DIR/confirm.out"

echo "application download audit fixture: PASS"
