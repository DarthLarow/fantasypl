import { test, expect } from "@playwright/test";

test("changing formation updates the starting split", async ({ page }) => {
  // The suite shares one backend/season with no per-test isolation
  // (playwright.config.ts) — reset to a fresh season so My Team starts
  // empty regardless of what earlier specs signed.
  await page.request.post("/api/season/reset");
  await page.goto("/");

  // My Team starts empty (defect #8) — sign 5 DEF free agents first so
  // there's something to test the 5-4-1 formation's "5 starting DEF" split
  // against. The market's DEF position filter (defect #10) narrows the list
  // so "row 1" is always a defender.
  await page.getByRole("button", { name: /^def$/i }).click();
  const marketTable = page.getByRole("table", { name: /transfer market/i });
  for (let i = 0; i < 5; i++) {
    await marketTable.getByRole("row").nth(1).getByRole("button", { name: /sign/i }).click();
    await expect(page.locator("[data-testid='squad-player-card'][data-position='DEF']")).toHaveCount(i + 1);
  }

  await page.getByRole("combobox", { name: /formation/i }).selectOption("5-4-1");

  // 5-4-1 starts all 5 DEF — assert via the visible starting-XI count for
  // that position rather than assuming exact markup.
  await expect(page.locator("[data-testid='squad-player-card'][data-position='DEF'][data-starting='true']")).toHaveCount(5);
});
