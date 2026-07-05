import { test, expect } from "@playwright/test";

test("sending a chat message shows the assistant's reply", async ({ page }) => {
  await page.goto("/");

  // ChatPanel's composer has no accessible "message" label — it's a plain
  // textarea distinguished only by its placeholder, so match on that.
  await page.getByPlaceholder(/ask fantasypl/i).fill("How is my team doing?");
  await page.getByRole("button", { name: /send message/i }).click();

  // Not asserting the "FantasyPL · typing" loading indicator here: against
  // LLM_MOCK=true over the local docker network the round-trip is fast
  // enough that the loading state can come and go between two of
  // Playwright's poll ticks, making an intermediate-state assertion flaky
  // by construction rather than by a real bug. The meaningful outcome is
  // the final reply, asserted below with its own auto-retrying wait.

  // With LLM_MOCK=true and no trigger keyword, the mock echoes the message
  // back with a "Mock response to:" prefix (see backend/app/llm/client.py's
  // _mock_response fallback branch) — match that full prefix rather than
  // just the echoed text, since the user's own message bubble also
  // contains "How is my team doing?" verbatim and would otherwise make
  // this a multi-match (strict-mode) locator.
  await expect(page.getByText(/mock response to: how is my team doing\?/i)).toBeVisible({ timeout: 15_000 });
});
