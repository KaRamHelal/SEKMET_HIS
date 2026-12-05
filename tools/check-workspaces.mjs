#!/usr/bin/env node
// Phase A3 gate: every package.json under frontend-o3/ must be claimed by exactly
// one workspace glob in the root package.json. A package silently left out of the
// workspace still builds against whatever npm happens to resolve, which is the
// failure this check exists to prevent.
import { execFileSync } from "node:child_process";
import { existsSync, lstatSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(fileURLToPath(import.meta.url), "..", "..");
const PINNED_YARN = join(ROOT, ".yarn", "releases", "yarn-4.10.3.cjs");
const globs = JSON.parse(readFileSync(join(ROOT, "package.json"), "utf8")).workspaces;

/**
 * Every workspace package must resolve to OUR source, not to a published npm copy.
 *
 * Yarn links a workspace package into node_modules as a SYMLINK to its source
 * directory. If some consumer requests it by a real npm dist-tag instead of
 * `workspace:*` - and ~40 apps here declare things like "next" - Yarn can hoist the
 * published package to node_modules/<name> instead, where it silently wins for
 * anything resolving through node_modules. A real directory there rather than a
 * symlink is the signature.
 *
 * This is not hypothetical. It hid the `openmrs` CLI (fixed via root resolutions),
 * and it was still hiding @openmrs/esm-framework, @openmrs/esm-styleguide and
 * @openmrs/esm-form-engine-lib at npm 10.0.1-pre.5186 afterwards - meaning the
 * framework the whole SPA is built on was coming from the registry, not this repo,
 * while every build reported success. A fix committed to esm-styleguide source was
 * simply invisible to the build.
 *
 * A green build cannot detect this. Only provenance can, which is what this checks.
 */
function checkNoNpmShadowing() {
  let names;
  try {
    const out = execFileSync(process.execPath, [PINNED_YARN, "workspaces", "list", "--json"], {
      cwd: ROOT,
      encoding: "utf8",
    });
    names = out.trim().split("\n").filter(Boolean).map((l) => JSON.parse(l).name).filter(Boolean);
  } catch (err) {
    console.error(`  Could not list workspaces (${err.message}); skipping npm-shadowing check`);
    return 1;
  }

  const shadowed = [];
  for (const name of names) {
    const p = join(ROOT, "node_modules", name);
    if (!existsSync(p)) continue; // not hoisted to the root - nothing can shadow it here
    if (lstatSync(p).isSymbolicLink()) continue; // correct: links to workspace source
    let version = "unknown";
    try { version = JSON.parse(readFileSync(join(p, "package.json"), "utf8")).version; } catch { /* ignore */ }
    shadowed.push(`${name} (npm ${version})`);
  }

  if (shadowed.length) {
    console.error("\n  Workspace packages shadowed by a published npm copy:");
    for (const s of shadowed) console.error(`    SHADOWED  ${s}`);
    console.error(
      "\n  These build from the registry, not from this repo, and edits to their source\n" +
      "  have no effect. Add each to the root package.json \"resolutions\" as\n" +
      "  \"<name>\": \"workspace:*\", then re-run yarn install to regenerate the lockfile.",
    );
    return shadowed.length;
  }
  console.log(`  ${String(names.length).padStart(3)}  workspace packages, none shadowed by an npm copy`);
  return 0;
}

function findPackages(dir, out = []) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    // dist/ and lib/ are build output. Bundlers emit package.json files into them, and
    // without this the check flips from pass to fail *because* a build ran - reporting
    // every emitted package.json as UNCLAIMED.
    if (!e.isDirectory() || ["node_modules", ".yarn", "dist", "lib", "build"].includes(e.name)) continue;
    const p = join(dir, e.name);
    try { statSync(join(p, "package.json")); out.push(relative(ROOT, p).split(sep).join("/")); }
    catch { /* not a package */ }
    findPackages(p, out);
  }
  return out;
}

function findNestedYarnLocks(dir, out = []) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    if (e.isFile() && e.name === "yarn.lock") {
      out.push(relative(ROOT, join(dir, e.name)).split(sep).join("/"));
      continue;
    }
    if (!e.isDirectory() || ["node_modules", ".yarn", "dist", "lib", "build"].includes(e.name)) continue;
    findNestedYarnLocks(join(dir, e.name), out);
  }
  return out;
}

const toRe = (g) => new RegExp("^" + g.split("*").map((s) => s.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join("[^/]+") + "$");
const matchers = globs.map((g) => [g, toRe(g)]);

const found = findPackages(join(ROOT, "frontend-o3")).sort();
const nestedYarnLocks = findNestedYarnLocks(join(ROOT, "frontend-o3")).sort();
let unclaimed = 0, multi = 0;
const claims = new Map(globs.map((g) => [g, 0]));

for (const p of found) {
  const hits = matchers.filter(([, re]) => re.test(p)).map(([g]) => g);
  for (const g of hits) claims.set(g, claims.get(g) + 1);
  if (hits.length === 0) { console.error(`  UNCLAIMED  ${p}`); unclaimed++; }
  else if (hits.length > 1) { console.error(`  AMBIGUOUS  ${p}  <- ${hits.join(", ")}`); multi++; }
}

for (const [g, n] of claims) {
  if (n === 0) console.error(`  DEAD GLOB  ${g}  matches nothing`);
  else console.log(`  ${String(n).padStart(3)}  ${g}`);
}

console.log(`\n${found.length} packages under frontend-o3/, ${found.length - unclaimed} claimed`);

for (const lock of nestedYarnLocks) console.error(`  NESTED YARN PROJECT  ${lock}`);
if (nestedYarnLocks.length === 0) console.log("  one root Yarn project, no nested frontend lockfiles");

const shadowed = checkNoNpmShadowing();

if (unclaimed || multi || nestedYarnLocks.length || shadowed || [...claims.values()].some((n) => n === 0)) {
  console.error("\nA3 workspace check FAILS");
  process.exit(1);
}
console.log("\nA3 workspace check PASSES");
