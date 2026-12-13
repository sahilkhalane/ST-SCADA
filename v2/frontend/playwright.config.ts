import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  timeout: 75000,
  workers: 1,
  use: {
    baseURL: process.env.BASE_URL || "http://127.0.0.1:3000",
    viewport: { width: 1440, height: 900 },
    launchOptions: process.env.CHROME
      ? { executablePath: process.env.CHROME }
      : {},
  },
});
