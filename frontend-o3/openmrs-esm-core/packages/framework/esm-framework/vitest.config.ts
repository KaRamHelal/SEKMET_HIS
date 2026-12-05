import { readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

const frameworkRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const frameworkPackages = readdirSync(frameworkRoot, { withFileTypes: true }).filter(
  (entry) => entry.isDirectory() && entry.name.startsWith('esm-'),
);

const sourceAliasesFor = (packageName: string) => [
  {
    find: new RegExp(`^@openmrs/${packageName}$`),
    replacement: resolve(frameworkRoot, packageName, 'src/index.ts'),
  },
  {
    find: new RegExp(`^@openmrs/${packageName}/src/(.*)$`),
    replacement: resolve(frameworkRoot, packageName, 'src/$1'),
  },
];

/*
 * These tests exercise the framework end to end, so every package involved has to be the *same*
 * copy the components under test import. Without this, a test importing `../../../esm-extensions/src`
 * renders components that resolve `@openmrs/esm-extensions` through the workspace symlink to
 * `dist/` — two module instances, each with its own recomputation state, caches and subscriptions,
 * so a regression in `src` is masked by the previously built `dist`.
 *
 * Mock subpaths keep their package exports. The explicit `src/*` form is also
 * source-resolved because the aggregate framework mock imports current public
 * source directly and must not require prebuilt `dist/` output.
 */
export const frameworkDependencySourceAliases = frameworkPackages
  .filter((entry) => entry.name !== 'esm-framework')
  .flatMap((entry) => sourceAliasesFor(entry.name));

const frameworkSourceAliases = [
  ...frameworkDependencySourceAliases,
  ...sourceAliasesFor('esm-framework'),
];

export default defineConfig({
  resolve: { alias: frameworkSourceAliases },
  test: {
    environment: 'happy-dom',
    mockReset: true,
    setupFiles: ['./setup-tests.ts'],
  },
});
