import fs from "node:fs";
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

const repoRoot = path.resolve(__dirname, "..");

function resolveBackendPython(): string {
  const candidates =
    process.platform === "win32"
      ? [
          path.join(repoRoot, "backend", ".venv", "Scripts", "python.exe"),
          path.join(repoRoot, ".venv", "Scripts", "python.exe"),
        ]
      : [
          path.join(repoRoot, "backend", ".venv", "bin", "python"),
          path.join(repoRoot, ".venv", "bin", "python"),
        ];

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return process.platform === "win32" ? "python" : "python3";
}

const backendPython = resolveBackendPython();
const backendSrc = path.join(repoRoot, "backend");
const npmCmd = process.platform === "win32" ? "npm.cmd" : "npm";

export default defineConfig({
  testDir: "./e2e",
  testMatch: ["**/*.e2e.ts", "**/*.spec.ts"],
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  timeout: 60_000,
  expect: {
    timeout: 15_000,
  },
  use: {
    baseURL: "http://localhost:3000",
    trace: "on-first-retry",
    viewport: { width: 1280, height: 800 },
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command: `"${backendPython}" -m uvicorn pitchtrial.api.app:app --host 127.0.0.1 --port 8000`,
      cwd: repoRoot,
      url: "http://localhost:8000/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        ...process.env,
        PITCHTRIAL_OFFLINE_MODE: "true",
        OLLAMA_MODEL: "",
        PITCHTRIAL_ENV: "test",
        PYTHONPATH: backendSrc,
      },
    },
    {
      command: `${npmCmd} run dev`,
      cwd: __dirname,
      url: "http://localhost:3000",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        ...process.env,
        PITCHTRIAL_OFFLINE_MODE: "true",
        NEXT_PUBLIC_API_BASE_URL: "http://localhost:8000",
      },
    },
  ],
});
