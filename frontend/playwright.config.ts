import { defineConfig } from "@playwright/test";

const API_PORT = 8100;
const UI_PORT = 5199;
const python = process.env.PYTHON ?? (process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python");

/** Наскрізні тести: окремі сервер (на копії БД) та інтерфейс, браузер — установлений Chrome. */
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${UI_PORT}`,
    channel: process.env.PW_CHANNEL ?? "chrome",
    locale: "uk-UA",
    viewport: { width: 1360, height: 900 },
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: `${python} -m tests.isolated_server --port ${API_PORT}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${API_PORT}/health`,
      timeout: 120_000,
      env: { PYTHONUTF8: "1" },
    },
    {
      command: "npm run dev",
      url: `http://localhost:${UI_PORT}`,
      timeout: 60_000,
      env: { PORT: String(UI_PORT), API_URL: `http://127.0.0.1:${API_PORT}` },
    },
  ],
});
