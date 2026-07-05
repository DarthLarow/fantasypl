import { test, expect } from "@playwright/test";

test("fresh start shows an empty My Team squad and all three named bots in the league", async ({ page }) => {
  // The suite shares one backend/season with no per-test isolation
  // (playwright.config.ts) — other specs sign/release players, so reset to
  // a genuinely fresh season first rather than assuming run order.
  await page.request.post("/api/season/reset");
  await page.goto("/");

  // Each bot's name legitimately appears twice (the Team block's manager
  // tab and the Analytics panel's standings row) — assert the first match
  // rather than requiring exactly one, since both are correct.
  await expect(page.getByText('Micah "Big Spender" Richards').first()).toBeVisible();
  await expect(page.getByText('Jamie "The Analyst" Carragher').first()).toBeVisible();
  await expect(page.getByText('Thierry "Balanced" Henry').first()).toBeVisible();

  // My Team starts empty (defect #8) — every one of the 15 slots (11
  // starting + 4 bench) shows a placeholder card instead of a player.
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(0);
  await expect(page.locator("[data-testid='squad-placeholder-card']")).toHaveCount(15);
});
