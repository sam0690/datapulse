import { defineConfig } from "@playwright/test";

const CI = !!process.env.CI;
const PG = `${process.env.PGUSER ?? "datapulse"}:${process.env.PGPASSWORD ?? "datapulse"}@localhost:${process.env.PGPORT ?? "5433"}`;
const env = {
  DATABASE_URL: `postgresql+asyncpg://${PG}/datapulse_e2e`,
  REDIS_URL: "redis://localhost:6379/14",
  // Always a local store, never the .env one: it may point at a real bucket.
  STORAGE_ENDPOINT_URL: process.env.E2E_STORAGE_ENDPOINT_URL ?? "http://localhost:9000",
  STORAGE_REGION: "us-east-1",
  STORAGE_KEY_PREFIX: "",
  STORAGE_ACCESS_KEY_ID: "minioadmin",
  STORAGE_SECRET_ACCESS_KEY: "minioadmin",
  STORAGE_BUCKET_ATTACHMENTS: "datapulse-attachments-dev",
  STORAGE_BUCKET_EXPORTS: "datapulse-exports-dev",
};

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 300_000, // dev server compiles each route on first hit
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: CI ? 1 : 0,
  reporter: CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:3200",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    channel: CI ? undefined : "chrome", // local: system Chrome, no browser download
  },
  webServer: [
    {
      command: "uv run uvicorn app.main:app --port 8100",
      cwd: "../api",
      url: "http://localhost:8100/healthz",
      env,
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: CI ? "pnpm build && pnpm start --port 3200" : "pnpm dev --port 3200",
      url: "http://localhost:3200/login",
      env: { API_INTERNAL_URL: "http://localhost:8100", NEXT_PUBLIC_WS_URL: "ws://localhost:8100/ws" },
      timeout: 360_000,
      reuseExistingServer: false,
    },
  ],
});
