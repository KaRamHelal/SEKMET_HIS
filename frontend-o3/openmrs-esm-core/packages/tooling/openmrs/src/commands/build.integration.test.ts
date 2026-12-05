import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Compilation, sources, type Compiler, type Configuration } from '@rspack/core';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { loadBundlerConfig } from '../utils';
import { runBuild, type BuildArgs } from './build';

vi.mock('../utils', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../utils')>()),
  loadBundlerConfig: vi.fn(),
}));

// Suppress log noise during tests
vi.mock('../utils/logger', () => ({
  logInfo: vi.fn(),
  logWarn: vi.fn(),
  logFail: vi.fn(),
}));

const tempDirs: string[] = [];

function createTempDir(): string {
  const dir = mkdtempSync(join(tmpdir(), 'build-test-'));
  tempDirs.push(dir);
  return dir;
}

afterEach(() => {
  for (const dir of tempDirs) {
    if (existsSync(dir)) {
      rmSync(dir, { recursive: true, force: true });
    }
  }
  tempDirs.length = 0;
});

function defaultArgs(overrides: Partial<BuildArgs> = {}): BuildArgs {
  return {
    target: join(createTempDir(), 'dist'),
    registry: 'https://registry.npmjs.org/',
    defaultLocale: '',
    spaPath: '/openmrs/spa/',
    apiUrl: '/openmrs/',
    pageTitle: 'OpenMRS',
    configUrls: ['https://example.com/config.json'],
    configPaths: [],
    env: 'production',
    assets: [],
    ...overrides,
  };
}

function readIndex(target: string): string {
  return readFileSync(join(target, 'index.html'), 'utf8');
}

function listFiles(target: string): string[] {
  return readdirSync(target, { recursive: true }).map(String);
}

function createTestBundlerConfig(): Configuration {
  const sourceDir = createTempDir();
  const entry = join(sourceDir, 'entry.js');
  writeFileSync(entry, 'globalThis.__openmrsCliBuild = true;');

  return {
    mode: 'production',
    entry,
    output: {
      filename: 'openmrs.[contenthash].js',
    },
    plugins: [
      {
        apply(compiler: Compiler) {
          compiler.hooks.thisCompilation.tap('OpenmrsCliTestShell', (compilation) => {
            compilation.hooks.processAssets.tap(
              {
                name: 'OpenmrsCliTestShell',
                stage: Compilation.PROCESS_ASSETS_STAGE_ADDITIONS,
              },
              () => {
                const bundle = Object.keys(compilation.assets).find((asset) =>
                  /^openmrs\.[a-f0-9]+\.js$/.test(asset),
                );

                if (!bundle) {
                  throw new Error('Rspack did not emit the expected hashed OpenMRS bundle');
                }

                compilation.emitAsset('openmrs.abc123.css', new sources.RawSource('body { display: block; }'));
                compilation.emitAsset(
                  'index.html',
                  new sources.RawSource(`<!doctype html>
<html>
  <head>
    <title>OpenMRS</title>
    <link rel="stylesheet" href="/openmrs/spa/openmrs.abc123.css">
  </head>
  <body>
    <script src="/openmrs/spa/${bundle}"></script>
    <script>initializeSpa({ apiUrl: '/openmrs/', spaPath: '/openmrs/spa/', configUrls: [] });</script>
  </body>
</html>`),
                );
              },
            );
          });
        },
      },
    ],
  };
}

beforeEach(() => {
  vi.mocked(loadBundlerConfig).mockImplementation(createTestBundlerConfig);
});

describe('runBuild', () => {
  it('produces a complete CLI build with correct index.html content', async () => {
    const target = join(createTempDir(), 'dist');

    await runBuild(defaultArgs({ target }));

    const html = readIndex(target);

    // Page title is baked into the HTML <title> tag
    expect(html).toContain('<title>');

    // The initializeSpa() call must be present with the expected structure
    expect(html).toContain('initializeSpa(');
    expect(html).toMatch(/apiUrl:/);
    expect(html).toMatch(/spaPath:/);
    expect(html).toMatch(/configUrls:/);

    // There should be a <script> tag referencing a hashed openmrs JS bundle
    expect(html).toMatch(/openmrs\.[a-f0-9]+\.js/);

    // There should be a stylesheet link to the openmrs CSS
    expect(html).toMatch(/openmrs\.[a-f0-9]+\.css/);
  }, 30_000);

  it('produces at least one hashed JS bundle named openmrs.<hash>.js', async () => {
    const target = join(createTempDir(), 'dist');

    await runBuild(defaultArgs({ target }));

    const files = listFiles(target);
    const openmrsBundle = files.find((f) => /^openmrs\.[a-f0-9]+\.js$/.test(f));
    expect(openmrsBundle).toBeDefined();
  }, 30_000);

  it('produces at least one CSS file', async () => {
    const target = join(createTempDir(), 'dist');

    await runBuild(defaultArgs({ target }));

    const files = listFiles(target);
    const cssFile = files.find((f) => f.endsWith('.css'));
    expect(cssFile).toBeDefined();
  }, 30_000);

  it('copies config files from configPaths to the target directory', async () => {
    const dir = createTempDir();
    const target = join(dir, 'dist');
    const configFile = join(dir, 'my-config.json');
    writeFileSync(configFile, JSON.stringify({ setting: 'value' }));

    await runBuild(defaultArgs({ target, configPaths: [configFile] }));

    const copiedConfig = join(target, 'my-config.json');
    expect(existsSync(copiedConfig)).toBe(true);
    expect(JSON.parse(readFileSync(copiedConfig, 'utf8'))).toEqual({ setting: 'value' });
  }, 30_000);

  it('resolves a hashed importmap filename when the exact file does not exist', async () => {
    const dir = createTempDir();
    const target = join(dir, 'dist');
    mkdirSync(target, { recursive: true });

    // Simulate a prior assemble --hash-importmap
    const hashedImportmap = JSON.stringify({ imports: { '@openmrs/esm-test': './test.js' } });
    writeFileSync(join(target, 'importmap.abc123.json'), hashedImportmap);

    // Request importmap.json (which doesn't exist); the build should find the hashed version
    await runBuild(defaultArgs({ target, importmap: 'importmap.json' }));

    // The build should succeed and the hashed importmap file should still be present
    expect(existsSync(join(target, 'importmap.abc123.json'))).toBe(true);
    expect(existsSync(join(target, 'index.html'))).toBe(true);
  }, 30_000);
});
