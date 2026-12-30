import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { defineConfig } from "@playwright/test";

const venv = path.join("..", "backend", ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = process.env.PYTHON ?? path.resolve(venv);

/** Runs the real backend and the built frontend (`npm run build` first) against an empty temporary database.
 * It never reuses a server that is already running, so it cannot write into your own data. */
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  retries: 0,
  use: { baseURL: "http://localhost:3000", trace: "retain-on-failure", channel: process.env.PLAYWRIGHT_CHANNEL },
  webServer: [
    {
      command: `"${python}" -m uvicorn app.main:app --port 8000`,
      cwd: path.join("..", "backend"),
      url: "http://localhost:8000/health",
      env: { MACRO_REFRESH_HOURS: "0", DATA_DIR: mkdtempSync(path.join(tmpdir(), "sme-e2e-")), DATABASE_URL: "", APP_ENV: "" },
      timeout: 90_000,
    },
    { command: "npm start", url: "http://localhost:3000/sign-in", timeout: 60_000 },
  ],
});
