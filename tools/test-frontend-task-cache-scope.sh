#!/bin/sh
# Prove that Turbo invalidates only the package whose local build input changed
# and its consumers, while a true root build input still invalidates all tasks.
set -eu

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
turbo_bin="${1:-$repo_root/node_modules/.bin/turbo}"
yarn_bin="${SRX_REAL_YARN:-yarn}"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT

mkdir -p \
  "$fixture/frontend-o3/cache-a" \
  "$fixture/frontend-o3/cache-b" \
  "$fixture/frontend-o3/cache-c" \
  "$fixture/vendor/probe-v1" \
  "$fixture/vendor/probe-v2"

cp "$repo_root/turbo.json" "$fixture/turbo.json"
cat > "$fixture/package.json" <<'JSON'
{
  "name": "srx-turbo-cache-scope-fixture",
  "private": true,
  "packageManager": "yarn@4.10.3",
  "workspaces": ["frontend-o3/*"]
}
JSON
cat > "$fixture/.yarnrc.yml" <<'YAML'
nodeLinker: node-modules
YAML

cat > "$fixture/vendor/probe-v1/package.json" <<'JSON'
{"name":"@srx-cache/probe","version":"1.0.0"}
JSON
cat > "$fixture/vendor/probe-v2/package.json" <<'JSON'
{"name":"@srx-cache/probe","version":"2.0.0"}
JSON
cat > "$fixture/frontend-o3/cache-a/package.json" <<'JSON'
{"name":"@srx-cache/a","version":"1.0.0","dependencies":{"@srx-cache/probe":"file:../../vendor/probe-v1"},"scripts":{"build":"true","test":"true"}}
JSON
cat > "$fixture/frontend-o3/cache-b/package.json" <<'JSON'
{"name":"@srx-cache/b","version":"1.0.0","scripts":{"build":"true"}}
JSON
cat > "$fixture/frontend-o3/cache-c/package.json" <<'JSON'
{
  "name": "@srx-cache/c",
  "version": "1.0.0",
  "dependencies": {"@srx-cache/a": "workspace:*"},
  "scripts": {"build": "true", "test": "true"}
}
JSON
printf '%s\n' 'export default {};' > "$fixture/frontend-o3/cache-a/rspack.config.js"
printf '%s\n' 'export default {};' > "$fixture/frontend-o3/cache-b/rspack.config.js"
printf '%s\n' 'export default {};' > "$fixture/frontend-o3/cache-c/rspack.config.js"

(cd "$fixture" && "$yarn_bin" install >/dev/null)

hashes() {
  output="$1"
  (cd "$fixture" && "$turbo_bin" run build test --dry=json > "$output")
  node - "$output" <<'NODE'
const fs = require('node:fs');
const report = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
for (const task of report.tasks.sort((a, b) => a.taskId.localeCompare(b.taskId))) {
  process.stdout.write(`${task.taskId}=${task.hash}\n`);
}
NODE
}

value() {
  task="$1"
  report="$2"
  awk -F= -v wanted="$task" '$1 == wanted { sub(/^[^=]*=/, ""); print }' "$report"
}

hashes "$fixture/baseline.raw" > "$fixture/baseline"
mkdir -p "$fixture/frontend-o3/cache-a/src"
printf '%s\n' 'test("cache", () => {});' > "$fixture/frontend-o3/cache-a/src/cache.test.ts"
hashes "$fixture/test-only.raw" > "$fixture/test-only"

test "$(value '@srx-cache/a#build' "$fixture/baseline")" = \
  "$(value '@srx-cache/a#build' "$fixture/test-only")"
test "$(value '@srx-cache/b#build' "$fixture/baseline")" = \
  "$(value '@srx-cache/b#build' "$fixture/test-only")"
test "$(value '@srx-cache/c#build' "$fixture/baseline")" = \
  "$(value '@srx-cache/c#build' "$fixture/test-only")"
test "$(value '@srx-cache/a#test' "$fixture/baseline")" != \
  "$(value '@srx-cache/a#test' "$fixture/test-only")"

printf '%s\n' 'export const mock = {};' > "$fixture/frontend-o3/cache-a/mock.ts"
hashes "$fixture/root-mock.raw" > "$fixture/root-mock"

test "$(value '@srx-cache/a#build' "$fixture/test-only")" = \
  "$(value '@srx-cache/a#build' "$fixture/root-mock")"
test "$(value '@srx-cache/b#build' "$fixture/test-only")" = \
  "$(value '@srx-cache/b#build' "$fixture/root-mock")"
test "$(value '@srx-cache/c#build' "$fixture/test-only")" = \
  "$(value '@srx-cache/c#build' "$fixture/root-mock")"
test "$(value '@srx-cache/a#test' "$fixture/test-only")" != \
  "$(value '@srx-cache/a#test' "$fixture/root-mock")"
test "$(value '@srx-cache/c#test' "$fixture/test-only")" != \
  "$(value '@srx-cache/c#test' "$fixture/root-mock")"

printf '%s\n' '// local change' >> "$fixture/frontend-o3/cache-a/rspack.config.js"
hashes "$fixture/local-change.raw" > "$fixture/local-change"
hashes "$fixture/unchanged-retry.raw" > "$fixture/unchanged-retry"

test "$(value '@srx-cache/a#build' "$fixture/root-mock")" != \
  "$(value '@srx-cache/a#build' "$fixture/local-change")"
test "$(value '@srx-cache/b#build' "$fixture/root-mock")" = \
  "$(value '@srx-cache/b#build' "$fixture/local-change")"
test "$(value '@srx-cache/c#build' "$fixture/root-mock")" != \
  "$(value '@srx-cache/c#build' "$fixture/local-change")"
cmp "$fixture/local-change" "$fixture/unchanged-retry"

# A package dependency and the root lockfile change together. Turbo's native
# lockfile graph must invalidate that package and its workspace consumer, not
# the independent package. Listing the complete yarn.lock in
# globalDependencies makes this assertion fail by changing every task hash.
node - "$fixture/frontend-o3/cache-a/package.json" <<'NODE'
const fs = require('node:fs');
const path = process.argv[2];
const pkg = JSON.parse(fs.readFileSync(path, 'utf8'));
pkg.dependencies['@srx-cache/probe'] = 'file:../../vendor/probe-v2';
fs.writeFileSync(path, JSON.stringify(pkg) + '\n');
NODE
(cd "$fixture" && "$yarn_bin" install >/dev/null)
hashes "$fixture/lock-change.raw" > "$fixture/lock-change"

test "$(value '@srx-cache/a#build' "$fixture/unchanged-retry")" != \
  "$(value '@srx-cache/a#build' "$fixture/lock-change")"
test "$(value '@srx-cache/c#build' "$fixture/unchanged-retry")" != \
  "$(value '@srx-cache/c#build' "$fixture/lock-change")"
test "$(value '@srx-cache/b#build' "$fixture/unchanged-retry")" = \
  "$(value '@srx-cache/b#build' "$fixture/lock-change")"

printf '%s\n' '# root build policy change' >> "$fixture/.yarnrc.yml"
hashes "$fixture/global-change.raw" > "$fixture/global-change"
for task in '@srx-cache/a#build' '@srx-cache/b#build' '@srx-cache/c#build'; do
  test "$(value "$task" "$fixture/lock-change")" != \
    "$(value "$task" "$fixture/global-change")"
done

printf '%s\n' 'frontend Turbo task-cache scope passed'
