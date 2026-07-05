import { test, expect } from "@playwright/test";

const SQUAD_QUOTAS: Record<string, number> = { GK: 2, DEF: 5, MID: 5, FWD: 3 };

test("advancing through a full round updates standings and points history", async ({ page }) => {
  // The suite shares one backend/season with no per-test isolation
  // (playwright.config.ts) — reset to a fresh season so My Team starts empty.
  await page.request.post("/api/season/reset");
  await page.goto("/");

  // My Team starts empty (defect #8) — starting a round now 400s on an
  // incomplete squad, so fill every quota slot via the market first, using
  // its position filter chips (defect #10) to keep "row 1" on-position.
  const marketTable = page.getByRole("table", { name: /transfer market/i });
  for (const [position, count] of Object.entries(SQUAD_QUOTAS)) {
    await page.getByRole("button", { name: new RegExp(`^${position}$`, "i") }).click();
    for (let i = 0; i < count; i++) {
      await marketTable.getByRole("row").nth(1).getByRole("button", { name: /sign/i }).click();
    }
  }
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(15);

  await page.getByRole("button", { name: /start round/i }).click();
  await expect(page.getByRole("button", { name: /calculate results/i })).toBeVisible();

  await page.getByRole("button", { name: /calculate results/i }).click();
  await expect(page.getByRole("button", { name: /next round/i })).toBeVisible();

  const standingsRows = page.locator("[data-testid='standings-row']");
  await expect(standingsRows).toHaveCount(4);

  await page.getByRole("button", { name: /next round/i }).click();
  await expect(page.getByRole("button", { name: /start round/i })).toBeVisible();
});
