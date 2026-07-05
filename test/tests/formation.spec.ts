import { test, expect } from "@playwright/test";

test("changing formation updates the starting split", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("combobox", { name: /formation/i }).selectOption("5-4-1");

  // 5-4-1 starts all 5 DEF from a standard squad — assert via the visible
  // starting-XI count for that position rather than assuming exact markup.
  await expect(page.locator("[data-testid='squad-player-card'][data-position='DEF'][data-starting='true']")).toHaveCount(5);
});
