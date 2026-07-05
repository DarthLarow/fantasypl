import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  // The app has one global, server-side season shared by every manager
  // (planning/PLAN.md section 6) with no per-session isolation — there's
  // only one backend instance for the whole suite (docker-compose.test.yml),
  // so spec files that advance the round, change formation, or sign/release
  // players would corrupt each other's assumptions if run concurrently.
  // Forcing fully sequential execution was found necessary while verifying
  // this suite: the default parallel workers produced spurious hangs/timeouts
  // from cross-test interference on the shared backend.
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: process.env.BASE_URL || "http://localhost:8000",
    trace: "retain-on-failure",
  },
});
