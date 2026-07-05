import { test, expect } from "@playwright/test";

test("the live event stream reconnects after a page reload mid-round", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /start round/i }).click();

  await page.reload();

  // The connection-status indicator should settle back to "connected" —
  // give the EventSource a moment to (re)establish.
  await expect(page.locator("[data-testid='connection-status']")).toHaveAttribute(
    "data-status", "connected", { timeout: 10_000 }
  );
});
