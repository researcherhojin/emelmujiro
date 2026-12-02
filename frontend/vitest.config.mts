import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  plugins: [react()],
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/setupTests.ts'],
    css: true,
    testTimeout: process.env.CI ? 15000 : 10000, // 15s in CI, 10s locally
    hookTimeout: process.env.CI ? 15000 : 10000, // 15s in CI, 10s locally
    // jsdom + vitest threads has a known worker-init race ("JSDOM is not a
    // constructor") that surfaces sporadically in CI — global state doesn't
    // transfer cleanly across worker threads when many isolated jsdom
    // instances spin up in parallel. Use forks in CI for stability, threads
    // locally for speed. Hit once in this repo on commit 172c4de (later
    // rerun passed). Switching to forks eliminates the race entirely.
    pool: process.env.CI ? 'forks' : 'threads',
    // Vitest 4 removed per-pool maxThreads/minThreads/poolOptions in favor of a
    // single top-level maxWorkers. Cap CI parallelism for stability; unlimited locally.
    maxWorkers: process.env.CI ? 4 : undefined,
    isolate: true, // Enable isolation for better test stability
    clearMocks: true, // Clear all mocks between tests
    restoreMocks: true, // Restore all mocks between tests
    mockReset: true, // Reset mock state between tests
    unstubEnvs: true, // Restore environment variables after each test
    unstubGlobals: true, // Restore global stubs after each test
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      reporter: ['text', 'json', 'html', 'lcov'],
      exclude: [
        'node_modules/',
        '**/__tests__/**',
        '**/*.test.{ts,tsx}',
        '**/*.spec.{ts,tsx}',
        'src/setupTests.ts',
        'src/test-utils/**',
        'src/constants/index.ts',
        '**/*.d.ts',
        '**/*.config.*',
        'e2e/**',
      ],
    },
    include: ['src/**/*.{test,spec}.{js,mjs,cjs,ts,mts,cts,jsx,tsx}'],
    exclude: ['node_modules', 'dist', 'build', '.idea', '.git', '.cache', 'e2e'],
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
});
