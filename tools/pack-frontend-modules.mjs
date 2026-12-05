#!/usr/bin/env node
// Packs every frontend-o3/ workspace package that spa-assemble-config.json
// references into a real npm tarball, and writes a rewritten config pointing
// `openmrs assemble`/`build` at those tarballs via `file:` version strings.
//
// Without this, all 45 O3 sub-apps resolve from the public npm registry by
// published version - confirmed this session: despite frontend-o3/ holding
// pinned, working-`yarn install` source for every one of them, zero dist/
// output had ever been produced from that workspace, because nothing in the
// build pipeline ever asked it to build. `openmrs assemble`'s downloadPackage()
// only reads from npm, an https:// tarball URL, or a `file:` path relative to
// its own cwd - never a workspace source directory - so this script's job is
// to produce that `file:` tarball, not to change how assemble resolves things.
//
// Refuses to fall back to npm for anything: a module missing from the
// workspace, or a version mismatch between spa-assemble-config.json and the
// workspace package's own package.json, is a hard failure. Silently
// resolving from npm would recreate exactly the problem this script exists
// to close.
import { readFileSync, writeFileSync, mkdirSync, existsSync, readdirSync } from "node:fs";
import { execFile, execFileSync } from "node:child_process";
import { availableParallelism } from "node:os";
import { join, resolve, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

function arg(name, def) {
  const i = process.argv.indexOf(`--${name}`);
  return i === -1 ? def : process.argv[i + 1];
}

const ROOT = resolve(arg("root", join(fileURLToPath(import.meta.url), "..", "..")));
const specConfigPath = arg("spa-config");
const outDir = arg("out-dir");
const rewrittenPath = arg("rewritten-config");

if (!specConfigPath || !outDir || !rewrittenPath) {
  console.error(
    "usage: pack-frontend-modules.mjs --spa-config <path> --out-dir <dir> --rewritten-config <path> [--root <repo-root>]"
  );
  process.exit(1);
}

const spec = JSON.parse(readFileSync(specConfigPath, "utf8"));
const modules = spec.frontendModules;
if (!modules || typeof modules !== "object") {
  console.error(`${specConfigPath} has no frontendModules object`);
  process.exit(1);
}

// yarn workspaces list --json -> one JSON object per line: {location, name}
const listOut = execFileSync("yarn", ["workspaces", "list", "--json"], { cwd: ROOT, encoding: "utf8" });
const workspaceByName = new Map();
for (const line of listOut.trim().split("\n")) {
  if (!line) continue;
  const { location, name } = JSON.parse(line);
  if (name) workspaceByName.set(name, location);
}

mkdirSync(outDir, { recursive: true });

const missing = [];
const mismatched = [];
const notBuilt = [];
const packed = {};

// Validation stays serial: it is only fs reads, and reporting every bad module
// in spa-assemble-config.json order matters more than the microseconds saved.
// It also now runs to completion before the first pack, so a bad config fails
// without first spending minutes packing the modules that happen to be valid.
const packable = [];

for (const [name, version] of Object.entries(modules)) {
  const location = workspaceByName.get(name);
  if (!location) {
    missing.push(name);
    continue;
  }

  const pkgJsonPath = join(ROOT, location, "package.json");
  const pkg = JSON.parse(readFileSync(pkgJsonPath, "utf8"));
  if (pkg.version !== version) {
    mismatched.push(`${name}: spa-assemble-config.json wants ${version}, workspace has ${pkg.version}`);
    continue;
  }

  // tools/build-frontend-workspaces.mjs removes the workspace's previous dist/
  // before building. Exit code alone is not reliable because rspack can emit a
  // usable bundle before its type-check diagnostics fail, but a missing dist/
  // is now proof that the current source did not build.
  const distDir = join(ROOT, location, "dist");
  if (!existsSync(distDir) || readdirSync(distDir).length === 0) {
    notBuilt.push(name);
    continue;
  }

  packable.push({ name, location });
}

if (missing.length || mismatched.length || notBuilt.length) {
  if (missing.length) {
    console.error(`\n${missing.length} module(s) in spa-assemble-config.json have no matching workspace package:`);
    for (const m of missing) console.error(`  MISSING  ${m}`);
  }
  if (mismatched.length) {
    console.error(`\n${mismatched.length} version mismatch(es):`);
    for (const m of mismatched) console.error(`  MISMATCH  ${m}`);
  }
  if (notBuilt.length) {
    console.error(`\n${notBuilt.length} module(s) have no dist/ output - the build genuinely failed, not just a diagnostic:`);
    for (const m of notBuilt) console.error(`  NOT-BUILT  ${m}`);
  }
  console.error("\nRefusing to fall back to npm for any of these - fix the workspace or spa-assemble-config.json.");
  process.exit(1);
}

// --ignore-scripts: some packages' own package.json declares a "prepare"
// (e.g. esm-user-onboarding-app's "husky install") that writes to the same
// stdout `npm pack --json` uses, corrupting the JSON. None of these matter
// for producing a tarball - they're dev-environment setup, not build steps.
// --ignore-scripts alone isn't sufficient, though - confirmed on the VPS
// build (this npm/Node combination still ran "prepare" and printed
// husky's own "git command not found, skipping install" ahead of the JSON
// regardless of the flag). Don't trust the whole stdout to be clean JSON;
// extract just the JSON array npm actually printed.
async function pack({ name, location }) {
  const { stdout } = await execFileAsync(
    "npm",
    ["pack", join(ROOT, location), "--pack-destination", outDir, "--json", "--ignore-scripts"],
    { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }
  );
  const jsonStart = stdout.indexOf("[");
  const jsonEnd = stdout.lastIndexOf("]");
  if (jsonStart === -1 || jsonEnd === -1) {
    throw new Error(`npm pack produced no JSON array for ${name}:\n${stdout}`);
  }
  const [{ filename }] = JSON.parse(stdout.slice(jsonStart, jsonEnd + 1));
  return filename;
}

// npm pack dominates this script: 48 tarballs took 261s of a 471s frontend
// image step, entirely serial, on an 8-core builder. Each pack is an
// independent child process reading one workspace and writing one distinct
// tarball into outDir, so a bounded worker pool is safe - and because each
// child owns its own stdout, the prepare-script noise documented above still
// cannot interleave between packages. Results are keyed by name and the
// rewritten config below is a deep copy of the original spec, so completion
// order does not affect the emitted config.
const concurrency = Math.max(
  1,
  Math.min(Number(process.env.SRX_PACK_CONCURRENCY) || availableParallelism(), packable.length || 1)
);

let cursor = 0;
async function worker() {
  while (cursor < packable.length) {
    const entry = packable[cursor++];
    packed[entry.name] = await pack(entry);
  }
}

try {
  await Promise.all(Array.from({ length: concurrency }, worker));
} catch (error) {
  console.error(`\nnpm pack failed: ${error.message}`);
  process.exit(1);
}

// file: paths in assemble's downloadPackage() resolve relative to the CLI's
// own cwd at assemble time, not relative to this script or to out-dir - so
// anchor on the directory the rewritten config itself lands in, since that's
// where `openmrs assemble --config <rewrittenPath>` is expected to run from.
const assembleCwd = dirname(resolve(rewrittenPath));
const rewritten = JSON.parse(JSON.stringify(spec));
for (const [name, filename] of Object.entries(packed)) {
  const rel = relative(assembleCwd, resolve(outDir, filename));
  rewritten.frontendModules[name] = `file:${rel.startsWith(".") ? rel : "./" + rel}`;
}
writeFileSync(rewrittenPath, JSON.stringify(rewritten, null, 2));

console.log(
  `\n${Object.keys(packed).length}/${Object.keys(modules).length} modules packed and version-verified from frontend-o3/ (concurrency ${concurrency})`
);
