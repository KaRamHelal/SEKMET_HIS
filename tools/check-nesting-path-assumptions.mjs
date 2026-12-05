#!/usr/bin/env node
// frontend-o3/ is 16 originally-independent top-level OpenMRS O3 repos, squash-imported
// one level deeper than each was written to expect. Any config that hardcoded a relative
// path assuming "my own node_modules/ has everything, at a fixed depth from here" is now
// either broken (Yarn hoists shared deps to the true monorepo root, not each repo's own
// root) or a landmine for the next build to hit. This already happened three times, each
// caught live during a build rather than by inspection: 16 stale .yarnrc.yml files,
// esm-app-shell/rspack.config.js's hardcoded '..','..','..' depth, and
// openmrs-esm-patient-chart/tsconfig.json's typeRoots override. See
// docs/architecture/build-release-and-provenance.md ("Global Fix" section) for the full
// account and the 7 spots (across 6 files) this script's manual predecessor found.
//
// Run this after any future import or re-nesting of a package under frontend-o3/:
//   node tools/check-nesting-path-assumptions.mjs
// Exits non-zero if any suspicious path resolves to nothing on disk.

import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import { join, dirname, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const FRONTEND_O3 = join(REPO_ROOT, 'frontend-o3');

const CONFIG_NAME_RE = /^(tsconfig.*\.json|.*\.config\.(js|ts|mjs|cjs))$/;
const SKIP_DIR_RE = /^(node_modules|dist|\.yarn|\.git)$/;

// Matches: a node_modules-reaching path with >=1 leading '..' segment, OR typeRoots key.
const NODE_MODULES_RELATIVE_RE = /((?:\.\.\/)+node_modules\/[^"'`)\s]*)|(?<!\.\.\/)(?:^|['"`(])(node_modules\/[^"'`)\s]*)/g;
const TYPE_ROOTS_KEY_RE = /"typeRoots"\s*:/;

function walk(dir, files = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (SKIP_DIR_RE.test(entry.name)) continue;
      walk(join(dir, entry.name), files);
    } else if (CONFIG_NAME_RE.test(entry.name)) {
      files.push(join(dir, entry.name));
    }
  }
  return files;
}

function extractTypeRootsPaths(content) {
  const paths = [];
  if (!TYPE_ROOTS_KEY_RE.test(content)) return paths;
  const match = content.match(/"typeRoots"\s*:\s*\[([^\]]*)\]/s);
  if (!match) return paths;
  const entries = match[1].match(/"([^"]+)"/g) || [];
  for (const e of entries) paths.push(e.slice(1, -1));
  return paths;
}

function extractNodeModulesRefs(content) {
  const hits = [];
  let m;
  NODE_MODULES_RELATIVE_RE.lastIndex = 0;
  while ((m = NODE_MODULES_RELATIVE_RE.exec(content))) {
    const raw = (m[1] || m[2] || '').trim();
    // Skip glob patterns (test include/exclude lists, transformIgnorePatterns, etc.) -
    // these are match patterns, not literal filesystem paths meant to be resolved.
    if (raw && !raw.includes('*') && !raw.includes('(')) hits.push(raw);
  }
  return hits;
}

const files = walk(FRONTEND_O3);
const broken = [];
const checkedCount = { files: 0, refs: 0 };

for (const file of files) {
  const content = readFileSync(file, 'utf8');
  const dir = dirname(file);
  checkedCount.files++;

  const candidates = [...extractTypeRootsPaths(content), ...extractNodeModulesRefs(content)];
  for (const rel of candidates) {
    checkedCount.refs++;
    const abs = join(dir, rel);
    if (!existsSync(abs)) {
      broken.push({ file: relative(REPO_ROOT, file), setting: rel });
    }
  }
}

console.log(`Checked ${checkedCount.files} config files under frontend-o3/, ${checkedCount.refs} node_modules/typeRoots references.`);

if (broken.length === 0) {
  console.log('No broken relative-path assumptions found.');
  process.exit(0);
}

console.log(`\n${broken.length} broken reference(s) found:\n`);
for (const b of broken) {
  console.log(`  ${b.file}\n    -> ${b.setting}  (does not exist)`);
}
console.log(
  '\nEach of these assumes a directory depth or local node_modules/ that predates this ' +
    'repo being nested under frontend-o3/. Prefer require.resolve()/createRequire() for ' +
    'JS/TS runtime configs (immune to future depth changes), or correct the static path ' +
    'for tsconfig.json fields that have no runtime. See ' +
    'docs/architecture/build-release-and-provenance.md for precedent.',
);
process.exit(1);
