// The Browser's browser tests, as an app's own repository runs them (galaxia/testing/README.md): a platform
// of an installed Lighthouse, on its test home, with this folder installed as an app and no other (`serve --app .`), and
// Lighthouse's Playwright helpers linked in at e2e/galaxia (`e2e_path --link`). GALAXIA_PYTHON: the Python Lighthouse is
// installed in (default python3); GALAXIA_E2E_PORT: the platform's port. The specs script the Browser's stream and
// answer its routes themselves: no Chrome runs.
//
// Skipped in an engine, each saying why (skipIn): none. In Firefox, the address bar's paste is left out of its test
// (SYNTHETIC_PASTE: an untrusted ClipboardEvent's clipboard is empty there).
import { defineConfig, devices } from "@playwright/test";
import { execFileSync } from "node:child_process";

const PYTHON = process.env.GALAXIA_PYTHON || "python3";
// Its default port is below the ports a system hands out itself (Linux's 32768-60999, macOS's and Windows'
// 49152-65535), where one the platform takes for an app's panel could be it first, and no other app's tests use it
// (galaxia/testing/README.md, "Browser tests").
const PORT = Number(process.env.GALAXIA_E2E_PORT || 27960);
execFileSync(PYTHON, ["-m", "galaxia.testing.e2e_path", "--link", "e2e/galaxia"]);

const USE = {
  baseURL: `http://127.0.0.1:${PORT}`,
  viewport: { width: 1300, height: 900 },
  deviceScaleFactor: 1,
  locale: "en-US",
  timezoneId: "UTC",
  trace: "retain-on-failure" as const,
};

export default defineConfig({
  testDir: "e2e",
  workers: 1, // one platform, one home
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        ...USE,
        channel: process.env.PW_CHANNEL || undefined,
      },
    },
    { name: "firefox", use: { ...devices["Desktop Firefox"], ...USE } },
    { name: "webkit", use: { ...devices["Desktop Safari"], ...USE } },
  ],
  webServer: {
    command: `${PYTHON} -m galaxia.testing.serve --app . --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/home`,
    reuseExistingServer: false,
    timeout: 120_000,
    stdout: "ignore",
    stderr: "pipe",
  },
});
