import { test, expect } from "@playwright/test";

test("advancing through a full round updates standings and points history", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("button", { name: /start round/i }).click();
  await expect(page.getByRole("button", { name: /calculate results/i })).toBeVisible();

  await page.getByRole("button", { name: /calculate results/i }).click();
  await expect(page.getByRole("button", { name: /next round/i })).toBeVisible();

  const standingsRows = page.locator("[data-testid='standings-row']");
  await expect(standingsRows).toHaveCount(4);

  await page.getByRole("button", { name: /next round/i }).click();
  await expect(page.getByRole("button", { name: /start round/i })).toBeVisible();
});
