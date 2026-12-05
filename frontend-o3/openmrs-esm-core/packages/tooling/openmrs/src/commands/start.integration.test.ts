import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { getAvailablePort } from '../utils/port';
import { runStart, type StartArgs } from './start';

const appShellFixture = vi.hoisted(() => ({ packageJsonPath: '' }));

vi.mock('node:module', async (importOriginal) => {
  const nodeModule = await importOriginal<typeof import('node:module')>();

  return {
    ...nodeModule,
    createRequire: (...args: Parameters<typeof nodeModule.createRequire>) => {
      const originalRequire = nodeModule.createRequire(...args);
      const fixtureRequire = ((id: string) => originalRequire(id)) as NodeRequire;
      fixtureRequire.resolve = ((id: string, options?: { paths?: string[] }) =>
        id === '@openmrs/esm-app-shell/package.json'
          ? appShellFixture.packageJsonPath
          : originalRequire.resolve(id, options)) as NodeRequire['resolve'];
      return fixtureRequire;
    },
  };
});

// Suppress log noise
vi.mock('../utils/logger', () => ({
  logInfo: vi.fn(),
  logWarn: vi.fn(),
  logFail: vi.fn(),
}));

// Prevent browser from opening
vi.mock('open', () => ({ default: vi.fn().mockResolvedValue(undefined) }));

const controllers: AbortController[] = [];
let appShellFixtureRoot = '';

function createAppShellFixture() {
  appShellFixtureRoot = mkdtempSync(join(tmpdir(), 'start-app-shell-'));
  const dist = join(appShellFixtureRoot, 'dist');
  mkdirSync(dist);
  appShellFixture.packageJsonPath = join(appShellFixtureRoot, 'package.json');
  writeFileSync(appShellFixture.packageJsonPath, JSON.stringify({ name: '@openmrs/esm-app-shell' }));
  writeFileSync(join(dist, 'openmrs.abc123.js'), 'globalThis.__openmrsAppShell = true;');
  writeFileSync(join(dist, 'openmrs.abc123.css'), 'body { display: block; }');
  writeFileSync(
    join(dist, 'index.html'),
    `<!doctype html>
<html>
  <head>
    <link rel="stylesheet" href="/openmrs/spa/openmrs.abc123.css">
  </head>
  <body>
    <script src="/openmrs/spa/openmrs.abc123.js"></script>
    <script>initializeSpa({ apiUrl: "/openmrs", spaPath: "/openmrs/spa", configUrls: [] });</script>
  </body>
</html>`,
  );
}

beforeAll(createAppShellFixture);

afterAll(() => {
  if (existsSync(appShellFixtureRoot)) {
    rmSync(appShellFixtureRoot, { recursive: true, force: true });
  }
});

afterEach(() => {
  for (const controller of controllers) {
    controller.abort();
  }
  controllers.length = 0;
});

function defaultArgs(overrides: Partial<StartArgs> = {}): StartArgs {
  return {
    port: 0,
    host: 'localhost',
    open: false,
    backend: 'https://dev3.openmrs.org/',
    addCookie: '',
    ...overrides,
  };
}

/** Starts the server and polls until it's ready. */
async function startServer(args: StartArgs) {
  const controller = new AbortController();
  controllers.push(controller);
  runStart(args, controller.signal);

  const baseUrl = `http://${args.host}:${args.port}`;
  for (let i = 0; i < 50; i++) {
    try {
      await fetch(`${baseUrl}/openmrs/spa/`);
      return baseUrl;
    } catch {
      await new Promise((r) => setTimeout(r, 100));
    }
  }
  throw new Error(`Server did not start on ${baseUrl} within 5s`);
}

describe('runStart', () => {
  it('serves the app shell index.html at the spa path', async () => {
    const port = await getAvailablePort(18000);
    const baseUrl = await startServer(defaultArgs({ port }));

    const res = await fetch(`${baseUrl}/openmrs/spa/`);
    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toContain('text/html');

    const html = await res.text();
    expect(html).toContain('initializeSpa');
  }, 15_000);

  it('serves static JS bundles from the app shell dist', async () => {
    const port = await getAvailablePort(18100);
    const baseUrl = await startServer(defaultArgs({ port }));

    // Fetch index.html and extract a JS bundle reference
    const indexRes = await fetch(`${baseUrl}/openmrs/spa/`);
    const html = await indexRes.text();

    const jsMatch = /openmrs\.[a-f0-9]+\.js/.exec(html);
    expect(jsMatch).not.toBeNull();

    const jsRes = await fetch(`${baseUrl}/openmrs/spa/${jsMatch![0]}`);
    expect(jsRes.status).toBe(200);
    expect(jsRes.headers.get('content-type')).toContain('javascript');
  }, 15_000);

  it('serves static CSS files from the app shell dist', async () => {
    const port = await getAvailablePort(18200);
    const baseUrl = await startServer(defaultArgs({ port }));

    const indexRes = await fetch(`${baseUrl}/openmrs/spa/`);
    const html = await indexRes.text();

    const cssMatch = /openmrs\.[a-f0-9]+\.css/.exec(html);
    expect(cssMatch).not.toBeNull();

    const cssRes = await fetch(`${baseUrl}/openmrs/spa/${cssMatch![0]}`);
    expect(cssRes.status).toBe(200);
    expect(cssRes.headers.get('content-type')).toContain('css');
  }, 15_000);

  it('returns index.html for catch-all routes (SPA routing)', async () => {
    const port = await getAvailablePort(18300);
    const baseUrl = await startServer(defaultArgs({ port }));

    // A deep SPA route should still return index.html
    const res = await fetch(`${baseUrl}/some/deep/route`);
    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toContain('text/html');

    const html = await res.text();
    expect(html).toContain('initializeSpa');
  }, 15_000);
});
