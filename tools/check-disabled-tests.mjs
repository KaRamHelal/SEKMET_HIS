#!/usr/bin/env node

import { readdirSync, readFileSync, statSync } from 'node:fs';
import { resolve, relative } from 'node:path';

const roots = process.argv.slice(2).map((path) => resolve(path));
if (roots.length === 0) {
  console.error('usage: check-disabled-tests.mjs <test-root> [...]');
  process.exit(2);
}

const testFile = /\.(?:spec|test)\.[cm]?[jt]sx?$/;
const disabledTest = /\b(?:xit|xdescribe|fit|fdescribe)\s*\(|\b(?:it|test|describe)\.skip\s*\(/g;
const ignoredDirectories = new Set(['dist', 'node_modules', '.git']);
const violations = [];

function inspect(path) {
  const stat = statSync(path);
  if (stat.isDirectory()) {
    for (const entry of readdirSync(path, { withFileTypes: true })) {
      if (entry.isDirectory() && ignoredDirectories.has(entry.name)) continue;
      inspect(resolve(path, entry.name));
    }
    return;
  }

  if (!testFile.test(path)) return;
  const lines = readFileSync(path, 'utf8').split('\n');
  for (let index = 0; index < lines.length; index += 1) {
    disabledTest.lastIndex = 0;
    if (disabledTest.test(lines[index])) {
      violations.push(`${relative(process.cwd(), path)}:${index + 1}:${lines[index].trim()}`);
    }
  }
}

for (const root of roots) inspect(root);

if (violations.length > 0) {
  console.error(`Disabled or focused tests are forbidden (${violations.length} found):`);
  for (const violation of violations) console.error(`  ${violation}`);
  process.exit(1);
}

console.log(`No disabled or focused tests under ${roots.length} mandatory test root(s)`);
