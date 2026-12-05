#!/usr/bin/env node
/**
 * Run the `openmrs` CLI that this workspace builds from source.
 *
 * Why this exists rather than calling `node_modules/.bin/openmrs`:
 *
 * Yarn materialises `node_modules/.bin/<name>` entries at INSTALL time. The
 * `openmrs` workspace package declares its bin as `./dist/cli.js` - build output
 * that does not exist yet when `yarn install` runs. So in a clean tree (every
 * container build, and any fresh clone) that bin entry is either absent or a
 * dangling symlink, and invoking it gives:
 *
 *     /workspace/node_modules/.bin/openmrs: not found     (exit 127)
 *
 * which is what broke frontend Docker build #8 - after a full install and an
 * 81-package build had already succeeded. On a developer machine the entry often
 * exists anyway, left over from an earlier install back when `openmrs` resolved
 * to the published npm package, which is exactly why this never reproduced
 * locally.
 *
 * `openmrs` is the only workspace package under `frontend-o3/` with a `bin`
 * field, so this is a one-off trap rather than a general pattern.
 *
 * Resolution here asks Yarn where the workspace actually lives - the same
 * name -> location map `tools/pack-frontend-modules.mjs` already builds - instead
 * of hardcoding `frontend-o3/openmrs-esm-core/packages/tooling/openmrs`. That
 * keeps working if the package is ever moved or re-nested, which is the failure
 * mode this repo keeps hitting.
 *
 * Usage:  node tools/run-openmrs-cli.mjs [--root <dir>] -- <openmrs args...>
 *         node tools/run-openmrs-cli.mjs assemble --target ./spa
 */
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const PACKAGE_NAME = "openmrs";

const argv = process.argv.slice(2);

let root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const rootFlag = argv.indexOf("--root");
if (rootFlag !== -1) {
  if (!argv[rootFlag + 1]) {
    console.error("--root requires a directory argument");
    process.exit(1);
  }
  root = resolve(argv[rootFlag + 1]);
  argv.splice(rootFlag, 2);
}

// Allow an explicit `--` separator so CLI flags that clash with ours pass through.
const sep = argv.indexOf("--");
const cliArgs = sep === -1 ? argv : argv.slice(sep + 1);

let location;
try {
  const listOut = execFileSync("yarn", ["workspaces", "list", "--json"], {
    cwd: root,
    encoding: "utf8",
  });
  for (const line of listOut.trim().split("\n")) {
    if (!line) continue;
    const entry = JSON.parse(line);
    if (entry.name === PACKAGE_NAME) {
      location = entry.location;
      break;
    }
  }
} catch (err) {
  console.error(`Could not list workspaces from ${root}: ${err.message}`);
  process.exit(1);
}

if (!location) {
  console.error(
    `No workspace package named "${PACKAGE_NAME}" found under ${root}.\n` +
      `Expected it at frontend-o3/openmrs-esm-core/packages/tooling/openmrs.\n` +
      `Check that the root package.json "workspaces" globs still cover it.`,
  );
  process.exit(1);
}

const cliPath = join(root, location, "dist", "cli.js");
if (!existsSync(cliPath)) {
  console.error(
    `The openmrs CLI has not been built: ${cliPath} does not exist.\n` +
      `It is build output - run the workspace build (tools/build-frontend-workspaces.mjs)\n` +
      `before invoking the CLI. This is the exact condition that makes\n` +
      `node_modules/.bin/openmrs fail with "not found".`,
  );
  process.exit(1);
}

const result = spawnSync(process.execPath, [cliPath, ...cliArgs], { stdio: "inherit" });
if (result.error) {
  console.error(`Failed to run ${cliPath}: ${result.error.message}`);
  process.exit(1);
}
process.exit(result.status ?? 1);
