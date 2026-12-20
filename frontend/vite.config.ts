import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const MINIMUM_COVERAGE_PERCENT = 80

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Forward API calls to the FastAPI backend during development.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  test: {
    environment: 'happy-dom',
    setupFiles: ['./src/testSetup.ts'],
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      // main.tsx only mounts the app, generatedSchema.ts holds types only, the rest is test code.
      exclude: [
        'src/main.tsx',
        'src/api/generatedSchema.ts',
        'src/testSetup.ts',
        'src/testing/**',
        'src/**/*.test.{ts,tsx}',
      ],
      thresholds: {
        lines: MINIMUM_COVERAGE_PERCENT,
      },
    },
  },
})
