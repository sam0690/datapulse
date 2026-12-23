import { execFileSync, spawn } from "node:child_process";

const PG = `${process.env.PGUSER ?? "datapulse"}:${process.env.PGPASSWORD ?? "datapulse"}@localhost:${process.env.PGPORT ?? "5433"}`;

export default function globalSetup() {
  execFileSync("uv", ["run", "python", "scripts/e2e_db.py"], {
    cwd: "../api",
    stdio: "inherit",
    env: { ...process.env, E2E_DB: "datapulse_e2e" },
  });
  // The worker delivers outbox events (PDF export, attachments). Same env as the API under test.
  const worker = spawn("uv", ["run", "arq", "app.workers.settings.WorkerSettings"], {
    cwd: "../api",
    stdio: "ignore",
    env: {
      ...process.env,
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
    },
  });
  return () => {
    worker.kill();
  };
}
