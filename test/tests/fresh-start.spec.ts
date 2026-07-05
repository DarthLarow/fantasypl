import { test, expect } from "@playwright/test";

test("fresh start shows a drafted squad and all three named bots in the league", async ({ page }) => {
  await page.goto("/");

  // Each bot's name legitimately appears twice (the Team block's manager
  // tab and the Analytics panel's standings row) — assert the first match
  // rather than requiring exactly one, since both are correct.
  await expect(page.getByText('Micah "Big Spender" Richards').first()).toBeVisible();
  await expect(page.getByText('Jamie "The Analyst" Carragher').first()).toBeVisible();
  await expect(page.getByText('Thierry "Balanced" Henry').first()).toBeVisible();

  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(15);
});
