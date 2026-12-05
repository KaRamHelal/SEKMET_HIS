import { createRequire } from 'node:module';
import { defineConfig } from 'vitest/config';

const require = createRequire(import.meta.url);

export default defineConfig({
  resolve: {
    alias: {
      '@xterm/headless': require.resolve('@xterm/headless/lib-headless/xterm-headless.mjs'),
    },
  },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
    mockReset: true,
    deps: {},
    setupFiles: ['./setup-tests.ts'],
  },
});
