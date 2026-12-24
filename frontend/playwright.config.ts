import { defineConfig } from '@playwright/test'

/** Walks through a running Komora with the Chrome on this computer. See e2e/journey.spec.ts. */
export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  use: {
    baseURL: process.env.KOMORA_URL ?? 'http://localhost:5173',
    channel: 'chrome',
    locale: 'en-GB',
    trace: 'retain-on-failure',
    actionTimeout: 10_000,
  },
})
