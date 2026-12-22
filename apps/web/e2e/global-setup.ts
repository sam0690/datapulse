import { execFileSync } from "node:child_process";

export default function globalSetup() {
  execFileSync("uv", ["run", "python", "scripts/e2e_db.py"], {
    cwd: "../api",
    stdio: "inherit",
    env: { ...process.env, E2E_DB: "datapulse_e2e" },
  });
}
