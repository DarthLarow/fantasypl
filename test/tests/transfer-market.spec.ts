import { test, expect } from "@playwright/test";

test("signing and releasing a player updates the squad", async ({ page }) => {
  // The suite shares one backend/season with no per-test isolation
  // (playwright.config.ts) — reset to a fresh season so My Team starts
  // empty regardless of what earlier specs signed.
  await page.request.post("/api/season/reset");
  await page.goto("/");

  // My Team starts empty (defect #8) — page.goto() only waits for the load
  // event, not for the dashboard's async initial data fetch, so use the
  // auto-retrying assertion instead of a snapshot count.
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(0);

  // Scope to the market's own table — the Analytics panel's standings
  // table renders earlier in the DOM and also exposes "row"s, so an
  // unscoped page.getByRole("row") lands on a standings row (no "Sign"
  // button inside it) instead of a market row, hanging forever.
  const marketTable = page.getByRole("table", { name: /transfer market/i });
  const firstMarketRow = marketTable.getByRole("row").nth(1);
  // The player-name span is the first `title`-bearing span in the row.
  const signedName = (await firstMarketRow.locator("span[title]").first().textContent())?.trim();
  expect(signedName).toBeTruthy();

  await firstMarketRow.getByRole("button", { name: /sign/i }).click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(1);

  await page
    .locator("[data-testid='squad-player-card']")
    .first()
    .getByRole("button", { name: /release/i })
    .click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(0);

  // The market's "All" tab button includes a live count (e.g. "All 76"),
  // so match on the word rather than an exact "All" string.
  await page.getByRole("tab", { name: /all/i }).click();

  await marketTable
    .getByRole("row")
    .filter({ hasText: signedName! })
    .getByRole("button", { name: /sign/i })
    .click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(1);
});
