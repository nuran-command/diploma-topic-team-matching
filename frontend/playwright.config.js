import { defineConfig } from '@playwright/test';

const port = Number(process.env.PW_PORT || 5187);
const url = 'http://127.0.0.1:' + port;

export default defineConfig({
  testDir: './tests',
  use: { baseURL: url, channel: process.env.PW_CHANNEL || undefined },
  webServer: {
    command: 'node node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort --port ' + port,
    url,
  },
});
