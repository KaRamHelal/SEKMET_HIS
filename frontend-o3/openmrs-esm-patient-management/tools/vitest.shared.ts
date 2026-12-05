import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';
import { frameworkDependencySourceAliases } from '../../openmrs-esm-core/packages/framework/esm-framework/vitest.config';

process.env.TZ = 'UTC';

const r = (relativePath: string) => fileURLToPath(new URL(relativePath, import.meta.url));
const require = createRequire(import.meta.url);

export default defineConfig({
  resolve: {
    alias: [
      ...frameworkDependencySourceAliases,
      { find: /^.*\.s?css$/, replacement: 'identity-obj-proxy' },
    ],
  },
  test: {
    environment: 'happy-dom',
    globals: true,
    clearMocks: true,
    // Worker count is centralized in tools/run-frontend-tests.mjs, which passes
    // --maxWorkers on the command line and therefore overrides anything set
    // here. Do not pin it per package.
    //
    // Several suites here assert a five-second behavioural bound, so the
    // central runner keeps the package/worker product bounded. Its VPS default
    // is two workers per package; lower SRX_FRONTEND_TEST_WORKERS for a focused
    // isolation diagnostic when host load would obscure that bound.
    setupFiles: [r('./setup-tests.ts')],
    exclude: ['**/node_modules/**', '**/e2e/**', '**/dist/**'],
    coverage: {
      provider: 'v8',
      include: ['**/src/**/*.component.tsx'],
      exclude: ['**/node_modules/**', '**/vendor/**', '**/src/**/*.test.*', '**/src/declarations.d.ts', '**/e2e/**'],
      thresholds: {
        statements: 80,
        branches: 80,
        functions: 80,
        lines: 80,
      },
    },
    server: {
      deps: {
        inline: [/@openmrs/],
      },
    },
    fakeTimers: {
      toFake: [
        'setTimeout',
        'clearTimeout',
        'setInterval',
        'clearInterval',
        'setImmediate',
        'clearImmediate',
        'requestAnimationFrame',
        'cancelAnimationFrame',
        'Date',
      ],
    },
    alias: [
      { find: /^@openmrs\/esm-framework$/, replacement: '@openmrs/esm-framework/mock' },
      { find: /^@openmrs\/esm-translations$/, replacement: '@openmrs/esm-translations/mock' },
      { find: 'react-i18next', replacement: r('../__mocks__/react-i18next.js') },
      { find: /^tools$/, replacement: r('./index.ts') },
      { find: /^tools\/(.*)$/, replacement: r('./') + '$1' },
      { find: /^__mocks__$/, replacement: r('../__mocks__/index.ts') },
      { find: /^__mocks__\/(.*)$/, replacement: r('../__mocks__/') + '$1' },
      { find: /^uuid$/, replacement: require.resolve('uuid') },
    ],
  },
});
