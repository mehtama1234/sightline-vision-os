import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { chromium, defineConfig } from '@playwright/test';

const localVenvUvicorn = resolve(process.cwd(), '.venv/bin/uvicorn');
const uvicornBin = existsSync(localVenvUvicorn) ? localVenvUvicorn : 'uvicorn';

const managedChromiumPath = chromium.executablePath();
const systemChromePath = '/usr/bin/google-chrome';
const fallbackExecutablePath =
  !existsSync(managedChromiumPath) && existsSync(systemChromePath)
    ? systemChromePath
    : undefined;

export default defineConfig({
  testDir: './e2e',
  testIgnore: 'fleet-compose.spec.ts',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 1,
  workers: 1,
  timeout: 45_000,
  expect: {
    timeout: 15_000,
  },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://127.0.0.1:4173',
    headless: true,
    trace: 'retain-on-failure',
    launchOptions: {
      ...(fallbackExecutablePath ? { executablePath: fallbackExecutablePath } : {}),
      args: ['--disable-dev-shm-usage', '--disable-gpu'],
    },
  },
  projects: [
    {
      name: 'chromium',
      use: {
        browserName: 'chromium',
        ...(fallbackExecutablePath ? {} : { channel: 'chromium' }),
      },
    },
  ],
  webServer: [
    {
      command: `${uvicornBin} apps.api.main:app --host 127.0.0.1 --port 8000`,
      url: 'http://127.0.0.1:8000/v1/health',
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
      env: {
        ...process.env,
        SIGHTLINE_WORKER_MODE: 'mock',
      },
    },
    {
      command:
        'pnpm --filter @mehtama1234/sightline-web run preview -- --host 127.0.0.1 --port 4173',
      url: 'http://127.0.0.1:4173',
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
    },
  ],
});
