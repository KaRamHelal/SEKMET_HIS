import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';
import { frameworkDependencySourceAliases } from '../openmrs-esm-core/packages/framework/esm-framework/vitest.config';

const r = (relativePath: string) => fileURLToPath(new URL(relativePath, import.meta.url));

export default defineConfig({
  resolve: {
    alias: [
      ...frameworkDependencySourceAliases,
      { find: /^.*\.s?css$/, replacement: 'identity-obj-proxy' },
    ],
  },
  test: {
    environment: 'jsdom',
    globals: true,
    clearMocks: true,
    // Worker count is centralized in tools/run-frontend-tests.mjs and passed on
    // the command line, which overrides this file. Do not pin it per package.
    setupFiles: ['./tools/setup-tests.ts'],
    exclude: ['**/node_modules/**', '**/e2e/**', '**/dist/**'],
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
    alias: {
      '@openmrs/esm-framework/src/internal': '@openmrs/esm-framework/mock',
      '@openmrs/esm-framework': '@openmrs/esm-framework/mock',
      'react-i18next': r('./__mocks__/react-i18next.js'),
    },
  },
});
