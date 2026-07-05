# Known Issues

Bugs found during manual testing of the packaged app (post Docker/Scripts/E2E plan). Not yet fixed — logged here for triage/prioritization before work starts.

## Fix order dependency (resolved)

**#10 (market position filter) → #3 (squad placeholders) → #8 (empty human squad).** #3's placeholder-click behavior activates a market position filter, so #10 needed to exist first. #8 became straightforward once #3's placeholders existed (an "empty squad" is just every slot showing its placeholder). All three are now ✅ fixed, in this order.

---

### 1. ✅ FIXED — Release button ("✕") overlapped the player's name on squad cards

`frontend/components/TeamBlock.tsx` — the release button was `absolute top-1 left-1` over the card, but the name/club header `<div className="px-3 py-2 ...">` started flush at the top of the card with no reserved space for it, so the badge sat on top of the first few characters of the player's name.

Fixed by reserving `pl-7` on the header whenever the release button renders (`isOwnSquad && onRelease`), `pl-3` otherwise. Verified visually.

### 2. ✅ FIXED — Could start a round with an incomplete squad

`backend/app/league/round_lifecycle.py`'s `advance_round()` had no check that a squad still has all 15 players before allowing `planning → live_round`. After releasing a player without signing a replacement, the round could still be advanced.

Fixed with an `IncompleteSquad` check (all managers, run right after bot planning) surfaced as a 400 from `POST /api/round/advance`. Verified visually — releasing a starter and clicking "Start Round" now shows "Your squad is short of the 15-player quota — sign a replacement before starting the round" inline instead of silently advancing.

### 3. ✅ FIXED — No placeholder left when a player is released from the squad

Neither the starting-XI pitch rows nor the bench strip in `TeamBlock.tsx` reserve a slot for a removed player — the list is a plain `flex-wrap` over `squad.players` filtered by position/`is_starting`, so releasing someone just reflows the remaining cards instead of leaving a visible empty slot.

**Fix spec:** each empty slot renders as a clickable placeholder card. Clicking one scrolls the page to the Transfer Market. If the placeholder was a **starting-XI** slot (not bench), clicking it also activates the market's position filter (#10) for that slot's position, so the user lands on a pre-filtered list of signable candidates for exactly the position they need to fill. Depends on #10 existing first.

Fixed with a `PlaceholderCard` rendered once per empty slot (derived from the formation's starting requirements and each position's squad quota), and `positionFilter` lifted from `TransferMarket`'s local state into a controlled prop so `page.tsx` can drive it from a placeholder click. Verified visually — a bench placeholder scrolls to the market only, a starting-XI placeholder scrolls **and** switches the market filter to that position.

### 4. ✅ FIXED — Chat composer textarea didn't grow with content

`frontend/components/ChatPanel.tsx` — the `<textarea rows={1} ...>` never resized as the user typed multiple lines; text overflowed/scrolled inside a fixed-height box instead of the input growing (per `design/chat-panel.html`'s auto-growing composer intent).

Fixed with a `useEffect` that resets height to `auto` then sets it to `scrollHeight` on every input change, capped at `max-h-[120px]` with `overflow-y-auto` beyond that. Verified visually.

### 5. ✅ FIXED — Match simulation could generate assists with no corresponding goal

`backend/app/league/simulation.py` — goals and assists were drawn as two **independent** Poisson processes per player, with no constraint tying assist counts to actual goals scored by the same club in that match. A club (or the whole match) could end up with assist events but zero goal events.

Fixed by deriving assists from actual goals: each goal may (75% of the time) be credited to a teammate other than the scorer, sharing that goal's minute. Verified via both unit tests (50 seeds, assist count never exceeds goal count) and a real simulated round queried from the database.

### 6. ✅ FIXED — Live match scores and event feed didn't reset between round simulations

`frontend/hooks/useRoundStream.ts` accumulated `events` in one array for the lifetime of the page, never cleared, and `LiveMatches`' running score derives from that same array. Starting a new round's live simulation didn't clear prior events, so old goals/cards kept counting toward the new round's scoreline and feed.

Fixed with a `resetEvents()` exposed from the hook, called from `page.tsx` right as `planning → live_round` begins and on season reset. Verified manually: round 1 built up 43 events, then round 2's live round started fresh at 0 events / 0-0 scorelines.

### 7. ✅ FIXED — Bench container left an ugly white gap around its edges

`frontend/components/TeamBlock.tsx` — the bench `<div>` used `m-6 mt-0` (margin on three sides) while the pitch above it was full-bleed padding-only, so the bench's own `bg-surface-sunken` box always sat smaller than its white `bg-surface` parent, showing a white gap on the bench's left/right/bottom edges (worst when the bench was short, but visible regardless of bench size).

Fixed by merging pitch rows and bench into one padded container with a single gradient background (pitch green fading into the bench's lavender), no margin anywhere, so the section's own rounded corners clip a uniform bottom edge. Verified visually.

### 8. ✅ FIXED — Fresh start / season reset shows a pre-drafted squad instead of an empty one

**Decided:** only the three bot managers get auto-drafted on fresh start / season reset, same as today. The **human manager's squad starts empty** — no pre-draft, no auto-fill; the user builds it themselves via the market.

This is a deliberate deviation from `planning/PLAN.md` section 2 ("a pre-drafted starting squad of 15 players... so the screen is never empty") — that line now applies to the bots only, not to "My Team." Update `PLAN.md` section 2 (and any seed/draft code comments referencing "every manager including the human") to reflect this when implementing.

**Fix after #3** (squad placeholders) — once every slot has a placeholder card, an empty squad is just 15 placeholders and needs no separate empty-state UI.

Fixed in `backend/app/db/init_db.py`'s `reset_and_seed`: only the 3 bots are drafted via `_persist_squad`; the human gets a bare `_create_empty_squad` row (still $10k budget, still a default formation, 0 players). Updated `planning/PLAN.md` sections 2/6/7 and the E2E scenario list accordingly. Verified visually — fresh app start shows every My Team slot as a placeholder while bots show full squads, and clicking "Start Round" immediately shows the #2 incomplete-squad guard.

### 9. ✅ FIXED — No visual indicator of which market column is currently sorted

`frontend/components/TransferMarket.tsx` (~line 92, `chev()`) — every column's sort chevron renders with the same `opacity-60` regardless of whether that column is the active sort key; there's no distinct styling (per `design/market-block.html`'s `.is-sorted` treatment) marking the currently-active sort column.

Fixed with `headerClass()`/`chevClass()` helpers: the active sort column's header text turns `text-brand` and its chevron becomes a full-opacity `text-accent`, while inactive columns stay muted. Verified visually — clicking Price/Points/Player toggles which header is highlighted.

### 10. ✅ FIXED — Transfer market has no position filter

`frontend/components/TransferMarket.tsx` only offers the All/Watchlist tabs — there's no way to filter the list down to a single position (GK/DEF/MID/FWD).

Fixed with a row of position filter chips (All positions/GK/DEF/MID/FWD) alongside the tabs, filtering `visible` by `positionFilter`. Verified visually — clicking FWD narrows the table to forwards only. This was later lifted from local component state into a controlled prop as part of #3, so a starting-XI placeholder click can drive it externally.

### 11. ✅ FIXED — Live Matches block isn't scrolled into view when a round's simulation starts

Clicking "Start Round" doesn't scroll the page to the Live Matches section before events begin streaming in — the user has to manually scroll down to see anything happening.

Fixed in `frontend/app/page.tsx`'s `handleAdvance()`: on a `planning → live_round` transition, the new `liveMatchesRef` div scrolls into view right away, before `advanceRound()` even resolves — same pattern as the market scroll-on-placeholder-click fix (#3). Verified via runtime instrumentation that `scrollIntoView({behavior: "smooth", block: "start"})` fires exactly once on the correct, connected DOM node at the right moment; couldn't screen-capture the animation itself in this session since the automation tab reported `document.hidden === true` (Chromium pauses compositor scroll animations for backgrounded tabs) — an environment artifact, not an app bug.
