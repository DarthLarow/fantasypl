import { test, expect } from "@playwright/test";

test("signing and releasing a player updates the squad", async ({ page }) => {
  await page.goto("/");

  // page.goto() only waits for the load event, not for the dashboard's
  // async initial data fetch — a bare .count() can race that fetch and
  // read 0. Use the auto-retrying assertion instead of a snapshot count.
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(15);

  // Release the first squad player, then sign that exact same player back
  // (rather than an arbitrary market row): the market's default sort is by
  // season_points, which are all 0 pre-season, so "row 1" could easily be a
  // different position than the one just vacated and get rejected by the
  // backend's quota check — the just-released player is the only one
  // guaranteed to have a free slot in their own position.
  const firstCard = page.locator("[data-testid='squad-player-card']").first();
  // The player-name span is the first `title`-bearing span in the card
  // (name and club both carry a title tooltip; the captain badge, when
  // present, doesn't) — a plain "span".first() would grab the captain
  // badge's "C" instead of the name if this card happens to be the captain.
  const releasedName = (await firstCard.locator("span[title]").first().textContent())?.trim();
  expect(releasedName).toBeTruthy();

  await firstCard.getByRole("button", { name: /release/i }).click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(14);

  // The market's "All" tab button includes a live count (e.g. "All 76"),
  // so match on the word rather than an exact "All" string.
  await page.getByRole("tab", { name: /all/i }).click();

  // Scope to the market's own table — the Analytics panel's standings
  // table renders earlier in the DOM and also exposes "row"s, so an
  // unscoped page.getByRole("row") lands on a standings row (no "Sign"
  // button inside it) instead of a market row, hanging forever.
  const marketTable = page.getByRole("table", { name: /transfer market/i });
  await marketTable
    .getByRole("row")
    .filter({ hasText: releasedName! })
    .getByRole("button", { name: /sign/i })
    .click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(15);
});
