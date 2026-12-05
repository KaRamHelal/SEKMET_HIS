#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const requestedFilter = process.env.SRX_FRONTEND_TEST_FILTER?.trim() ?? '';
const packageName = /^(?:@[a-z0-9._-]+\/)?[a-z0-9._-]+$/;
const aggregatePackages = new Set([
  '@openmrs/esm-core',
  '@openmrs/esm-patient-chart',
  '@openmrs/esm-form-entry-app',
  '@mekomsolutions/esm-patient-medical-supply-orders-app',
]);

const selectedPackages = requestedFilter ? requestedFilter.split(',').map((name) => name.trim()) : [];
const invalidPackage = selectedPackages.find((name) => !packageName.test(name));
if (invalidPackage !== undefined) {
  console.error(`Invalid SRX_FRONTEND_TEST_FILTER package: ${invalidPackage || '<empty>'}`);
  process.exit(2);
}
if (new Set(selectedPackages).size !== selectedPackages.length) {
  console.error('SRX_FRONTEND_TEST_FILTER cannot contain duplicate packages');
  process.exit(2);
}
const aggregatePackage = selectedPackages.find((name) => aggregatePackages.has(name));
if (aggregatePackage) {
  console.error(`SRX_FRONTEND_TEST_FILTER cannot select aggregate or separately-gated package: ${aggregatePackage}`);
  process.exit(2);
}
const hasPackageSelection = selectedPackages.length > 0;

const filters = hasPackageSelection
  ? selectedPackages.map((name) => `--filter=${name}`)
  : [...aggregatePackages].map((name) => `--filter=!${name}`);

// Git synchronization intentionally ignores node_modules. Reconcile the exact
// lockfile and workspace manifests before testing, without executing package
// lifecycle builds. The committed manifests are Yarn-normalized, so this must
// leave every tracked file byte-clean.
const configuredYarn = process.env.SRX_YARN_BIN?.trim();
const pinnedYarn = path.resolve(repoRoot, '.yarn/releases/yarn-4.10.3.cjs');
const yarnCommand = configuredYarn || process.execPath;
const yarnPrefix = configuredYarn ? [] : [pinnedYarn];
const yarnArgs = [
  ...yarnPrefix,
  'install',
  '--immutable',
  '--mode=skip-build',
];
console.error('Preparing immutable frontend test dependencies without lifecycle builds');
function spawnTool(command, args) {
  const options = { stdio: 'inherit', env: process.env, cwd: repoRoot };
  if (process.platform !== 'win32') {
    return spawnSync(command, args, options);
  }
  if (/\.(?:cmd|bat)$/i.test(command)) {
    return spawnSync(command, args, { ...options, shell: true });
  }
  if (!/\.exe$/i.test(command)) {
    const bash = process.env.SRX_BASH_BIN || 'bash';
    return spawnSync(bash, [command, ...args], options);
  }
  return spawnSync(command, args, options);
}
const dependencyResult = spawnTool(yarnCommand, yarnArgs);
if (dependencyResult.error) {
  console.error(dependencyResult.error.message);
  process.exit(1);
}
if (dependencyResult.status !== 0) {
  process.exit(dependencyResult.status ?? 1);
}

// Concurrency is centralized here and nowhere else. Two knobs multiply: Turbo
// runs several packages at once, and each package's runner forks its own
// workers. Setting them independently is how a "safe" per-package default of
// cores-1 becomes cores*packages processes. Derive both from one CPU budget so
// the product is what is bounded.
//
// The budget is deliberately half the host by default: this VPS also runs the
// live stack, and an unbounded test graph competes with it.
const cores = os.availableParallelism?.() ?? os.cpus().length;
const budget = Number(process.env.SRX_FRONTEND_TEST_CPU_BUDGET ?? Math.max(1, Math.floor(cores / 2)));
if (!Number.isInteger(budget) || budget < 1) {
  console.error('SRX_FRONTEND_TEST_CPU_BUDGET must be a positive integer');
  process.exit(2);
}

// Two workers per package uses the available VPS capacity without allowing
// Vitest/Jest to fan out to every host core independently. Focused diagnostics
// may lower this through the existing input; the package/workers product never
// exceeds the central budget.
const workersPerPackage = Number(process.env.SRX_FRONTEND_TEST_WORKERS ?? Math.min(2, budget));
if (!Number.isInteger(workersPerPackage) || workersPerPackage < 1 || workersPerPackage > budget) {
  console.error('SRX_FRONTEND_TEST_WORKERS must be a positive integer within SRX_FRONTEND_TEST_CPU_BUDGET');
  process.exit(2);
}
const requestedPackageWorkers = Number(
  process.env.SRX_FRONTEND_TEST_PACKAGES ?? Math.max(1, Math.floor(budget / workersPerPackage)),
);
if (!Number.isInteger(requestedPackageWorkers) || requestedPackageWorkers < 1) {
  console.error('SRX_FRONTEND_TEST_PACKAGES must be a positive integer');
  process.exit(2);
}
const packageWorkers = hasPackageSelection
  ? Math.min(3, selectedPackages.length, Math.floor(budget / workersPerPackage), requestedPackageWorkers)
  : Math.min(3, Math.floor(budget / workersPerPackage), requestedPackageWorkers);
const concurrency = String(packageWorkers);
const configuredTurbo = process.env.SRX_TURBO_BIN?.trim();
const turboCommand = configuredTurbo || yarnCommand;
const turboPrefix = configuredTurbo ? [] : [...yarnPrefix, 'exec', 'turbo'];
const sharedArgs = [
  `--concurrency=${concurrency}`,
  '--continue=dependencies-successful',
  '--cache=local:rw',
];

// This runner owns dependency preparation for the whole frontend graph, so a
// non-test Turbo task routes through it rather than repeating that step. The
// typescript gate first failed with `command not found: tsc` in every
// framework package precisely because it ran turbo without this install.
const turboTask = process.env.SRX_FRONTEND_TURBO_TASK?.trim() || 'test';
const isTestTask = turboTask === 'test';

const args = [
  'run',
  turboTask,
  ...filters,
  ...(hasPackageSelection ? ['--only'] : []),
  ...sharedArgs,
  // Forwarded by Turbo to every task command. Both vitest and jest accept it,
  // and a CLI value overrides whatever a package's own config file sets, so a
  // package cannot opt out of the central budget. tsc accepts no such flag, so
  // it is forwarded only to the test task.
  ...(isTestTask ? ['--', `--maxWorkers=${workersPerPackage}`] : []),
];

console.error(
  `Frontend test concurrency: ${packageWorkers} package(s) x ${workersPerPackage} worker(s) ` +
    `= ${packageWorkers * workersPerPackage} of ${cores} cores (budget ${budget})`,
);
if (hasPackageSelection) {
  console.error(`Running selected frontend test graph for ${selectedPackages.join(', ')}`);
}
const result = spawnTool(turboCommand, [...turboPrefix, ...args]);
if (result.error) {
  console.error(result.error.message);
  process.exit(1);
}
process.exit(result.status ?? 1);
