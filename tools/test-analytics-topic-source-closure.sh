#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# shellcheck source=maven-input-paths.sh
source "$ROOT/tools/maven-input-paths.sh"
srx_maven_input_paths
overlay_block="$(sed -n '/^overlay_analytics_runtime_files()/,/^}/p' "$ROOT/deploy/srx-compose.sh")"
grep -Fq 'cp -a "$REPO_ROOT/deploy/$helper" "$target/$helper"' <<<"$overlay_block" || {
  echo "ERROR: exact-snapshot release overlay copy is missing" >&2
  exit 1
}
for helper in analytics-one-shot-reconcile.sh \
  analytics-postgres-reconcile.sh kafka-topic-reconcile.sh; do
  runtime_path="deploy/$helper"
  if printf '%s\n' "${SRX_MAVEN_INPUT_PATHS[@]}" | grep -Fxq -- "$runtime_path"; then
    echo "ERROR: runtime-only helper still invalidates Maven: $runtime_path" >&2
    exit 1
  fi
  grep -Fq "$helper" <<<"$overlay_block" || {
    echo "ERROR: exact-snapshot release overlay is missing $helper" >&2
    exit 1
  }
  if grep -Fq "$helper" "$ROOT/tools/collect-runtime-artifacts.sh"; then
    echo "ERROR: Maven collector still owns runtime-only helper $helper" >&2
    exit 1
  fi
done

python3 - "$ROOT" <<'PY'
import pathlib
import json
import re
import sys

root = pathlib.Path(sys.argv[1])
golden_env = root / "deploy/golden.env"
rows = [
    line.removeprefix("ANALYTICS_CREATE_TOPICS=")
    for line in golden_env.read_text().splitlines()
    if line.startswith("ANALYTICS_CREATE_TOPICS=")
]
assert len(rows) == 1, f"expected one ANALYTICS_CREATE_TOPICS row, found {len(rows)}"

actual_list = rows[0].split(",")
assert all(actual_list), "ANALYTICS_CREATE_TOPICS contains an empty topic"
assert len(actual_list) == len(set(actual_list)), "ANALYTICS_CREATE_TOPICS contains duplicates"

tables = root / "analytics/ozone-analytics-queries/analytics/dsl/flattening/tables"
prefixes = {"openmrs": "emr.openmrs", "odoo": "erp.public"}
expected = {
    f"{prefix}.{path.stem}"
    for owner, prefix in prefixes.items()
    for path in (tables / owner).glob("*.sql")
}
actual = set(actual_list)
missing = sorted(expected - actual)
extra = sorted(actual - expected)
assert not missing, f"missing analytics source topics: {missing}"
assert not extra, f"topics without a canonical analytics source table: {extra}"

query_count = len(list((tables.parent / "queries").glob("*.sql")))
assert query_count > 0, "no executable Analytics flattening queries found"
for query in sorted((tables.parent / "queries").glob("*.sql")):
    sql = query.read_text()
    assert not re.search(
        r"(?im)\b(?:from|join)\s+\S+\s+(?:as\s+)?result\b", sql
    ), f"Flink-reserved RESULT is an unquoted relation alias: {query.name}"
    assert not re.search(
        r"(?im)(?<!`)\bresult\.", sql
    ), f"Flink-reserved RESULT is an unquoted qualifier: {query.name}"

graph_text = (root / "tools/application-component-graph.py").read_text()
graph_match = re.search(r'"expectedFlinkJobs":\s*(\d+)', graph_text)
assert graph_match, "component graph has no expectedFlinkJobs declaration"
lock_count = json.loads((root / "deploy/application-component-lock.json").read_text())["assemblies"][
    "analytics"
]["expectedFlinkJobs"]
env_rows = [
    line.split("=", 1)[1]
    for line in golden_env.read_text().splitlines()
    if line.startswith("ANALYTICS_EXPECTED_JOB_COUNT=")
]
assert len(env_rows) == 1, "golden env must declare one Analytics job count"
compose_match = re.search(
    r"ANALYTICS_EXPECTED_JOB_COUNT:\s*\$\{ANALYTICS_EXPECTED_JOB_COUNT:-(\d+)\}",
    (root / "deploy/compose/docker-compose-analytics.yml").read_text(),
)
health_match = re.search(
    r'expected="\$\{ANALYTICS_EXPECTED_JOB_COUNT:-(\d+)\}"',
    (root / "analytics/ozone-flink-jobs/healthcheck.sh").read_text(),
)
assert compose_match, "Analytics Compose has no default job count"
assert health_match, "Analytics healthcheck has no default job count"
declared_counts = {
    "component_graph": int(graph_match.group(1)),
    "component_lock": int(lock_count),
    "golden_env": int(env_rows[0]),
    "compose": int(compose_match.group(1)),
    "healthcheck": int(health_match.group(1)),
}
drift = {owner: count for owner, count in declared_counts.items() if count != query_count}
assert not drift, f"Analytics executable job count drift: queries={query_count} owners={drift}"

print(
    "ANALYTICS_TOPIC_SOURCE_CLOSURE=PASS "
    f"topics={len(actual)} openmrs={sum(topic.startswith('emr.openmrs.') for topic in actual)} "
    f"odoo={sum(topic.startswith('erp.public.') for topic in actual)} jobs={query_count}"
)
PY
