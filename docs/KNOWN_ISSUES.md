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

### 11. ⚠️ Live Matches block isn't scrolled into view when a round's simulation starts (needs real-browser reconfirmation)

Clicking "Start Round" doesn't scroll the page to the Live Matches section before events begin streaming in — the user has to manually scroll down to see anything happening.

Fixed in `frontend/app/page.tsx`'s `handleAdvance()`: on a `planning → live_round` transition, the new `liveMatchesRef` div scrolls into view right away, before `advanceRound()` even resolves — same pattern as the market scroll-on-placeholder-click fix (#3). Verified via runtime instrumentation that `scrollIntoView({behavior: "smooth", block: "start"})` fires exactly once on the correct, connected DOM node at the right moment; couldn't screen-capture the animation itself in this session since the automation tab reported `document.hidden === true` (Chromium pauses compositor scroll animations for backgrounded tabs) — an environment artifact, not an app bug.

**🔄 Reopened:** manual user testing after this fix reports the scroll still doesn't happen in practice when starting a round. The automated verification above only proved the JS call fires correctly in an environment where the smooth-scroll animation itself couldn't be observed — it did not rule out a real bug. Needs re-investigation with real, foregrounded-browser manual testing before re-closing.

**Still broken (confirmed again):** user re-tested after the #16/#21 work — the `live_round` start-of-match scroll still does not happen in a real browser, while the analogous `#16` results scroll (added in the same `handleAdvance()`) *does* work correctly. Since both scrolls share the same code shape (`ref.current?.scrollIntoView(...)` called before `advanceRound()` resolves), the fact that only the Live Matches one fails points at something specific to that transition/target — worth comparing the two call sites directly rather than assuming the same root cause.

**Third attempt — structural fix, not yet reconfirmed live by the user:** direct code comparison of the two call sites found no asymmetry (identical ref pattern, both wrapper divs always mounted, no phase-conditional remounts, no sticky/height-changing ancestor). What both calls shared, though, was firing *before* `await advanceRound()` — i.e. against the still pre-transition DOM, synchronously with the same reflow that transition itself is about to cause (new phase badges appearing, connection status changes, etc.), a genuine race regardless of which specific asymmetry (if any) tips it over in practice. Rewrote the scroll trigger as a new `frontend/hooks/useScrollOnPhaseTransition.ts`, keyed off the *committed* `round.phase` in a `useEffect` (mirroring `useRoundStream`'s existing hook pattern) instead of firing pre-emptively inside `handleAdvance()` — the scroll now only runs once the new phase's DOM has already settled. Unit-tested in isolation (`useScrollOnPhaseTransition.test.tsx`, 4 tests: no scroll on mount, scrolls to the correct ref on each of the two real transitions, no scroll on unrelated transitions) and re-verified via the same runtime-instrumentation technique as before — `scrollIntoView` now fires exactly once per transition, targeting the correct, visible, fully-rendered element, strictly after `GET /api/round` confirms the phase changed.

This removes the specific race condition identified above, but — as with the first two attempts — the actual smooth-scroll *animation* still cannot be observed through this session's automation (`document.hidden === true` in the CDP-driven tab suppresses compositor scroll animations, confirmed again this round). Given this defect has now round-tripped twice on exactly this unverifiable gap, do not treat this as closed — please reconfirm in a real, foregrounded browser before considering #11 done.

---

## Second batch (found after the first 11 were fixed)

### 12. ✅ FIXED — No indicator of which matches are live vs. already finished

`frontend/components/LiveMatches.tsx`'s match cards show a running score but nothing distinguishes a match still in progress from one that has reached full-time — every card looks the same throughout the whole live-round window and after.

Fixed with a `roundPhase` prop threaded from `page.tsx`: a pulsing red "● LIVE" badge while `phase === "live_round"`, a muted "FT" badge once `phase === "results"`, no badge during `planning`. Verified visually through a full round cycle.

### 13. ✅ FIXED — Empty-slot placeholder cards are barely visible

`frontend/components/TeamBlock.tsx`'s `PlaceholderCard` (added in #3) blends into the pitch/bench background — the dashed border and muted "+ / POSITION slot" text don't stand out enough for the user to notice an empty slot at a glance. Needs a more distinct color treatment.

Fixed with an accent-tint fill + accent border/text for clickable (own-squad) placeholders, inverting to a solid accent button on hover; read-only (bot-squad) placeholders use a plain muted surface/border-strong treatment instead. Verified visually — empty slots now stand out clearly in pink against both the pitch and bench.

### 14. ✅ FIXED — Can't drag-and-drop to rearrange two starting-XI players

Only bench → starter rotation is supported (drag a bench card onto a same-position starter). There's no way to drag one starting-XI player onto another starting-XI player of the same position to swap them directly.

**Decided (user):** the goal is to let the user reorder which slot each starter occupies for a more "authentic" lineup (e.g. swapping two wingers' flanks) — not a new squad-composition rule.

Fixed in `frontend/components/TeamBlock.tsx`: both starting and bench `PlayerCard`s are now draggable and valid drop targets symmetrically. `handleDrop` swaps same-position cards of matching starting/bench status via a new client-only `orderedPlayerIds` display order (no backend field exists for slot order, so this is purely cosmetic); a starting↔bench drop in either direction still calls the real `onRotate`. Verified via unit tests with synthetic `DragEvent`/`DataTransfer` objects and by dispatching real `DragEvent`s against the running app in a browser (native HTML5 DnD isn't triggerable via mouse-only automation).

### 15. ✅ FIXED — Signing a player auto-optimizes the lineup by rating instead of filling the first empty slot

`backend/app/league/lineup.py`'s `persist_starting_lineup`/`compute_starting_lineup` re-picks the best-rated/priced players to start for each position on every squad change, including a plain sign. Signing a new player with a higher rating than an existing starter of the same position bumps that existing starter to the bench — even though the user didn't ask for that swap.

**Fix spec:** for the human manager's signs specifically, a newly-signed player should go into the first empty slot of their position — a starting slot if one is open, otherwise the bench — without ever displacing an already-placed starter, regardless of relative rating/price. (Bots may keep the existing best-lineup optimization for their own squads, since that's the intended behavior of their drafting heuristics.)

Fixed with a new `lineup.promote_if_slot_open()`, used by `POST /api/squad/sign` and the chat "transfers" flow instead of `persist_starting_lineup`. Release/formation/rotate/bot transfers are unaffected. Verified visually — filled all 4 DEF starting slots with cheap defenders, then signed the priciest available DEF and confirmed he landed on the bench with the 4 existing starters untouched.

### 16. ✅ FIXED — No scroll-to-block when clicking "Calculate Results"

Same category of issue as #11, but for the `live_round → results` transition: clicking "Calculate Results" should scroll to the standings/stats block the same way starting a round should scroll to Live Matches.

Fixed in `frontend/app/page.tsx`'s `handleAdvance()`: also scrolls the Analytics block into view on a `live_round → results` transition, sharing the same code path as the `#21` auto-advance timer. Verified via runtime instrumentation and an instant-scroll check that it lands exactly on the Analytics/standings/points-history block.

### 17. ⏭️ SKIPPED (deferred) — Season-complete flow jumps straight to "Reset Season" without showing the normal stage button first

The header's contextual action button should still show the correct current-stage action (e.g. the final round's own button) before flipping over to "Reset Season" once the season is actually complete, rather than appearing to skip straight to the reset state.

**Decided (user):** skipped for now — the auto-advance-to-results fix (#21) likely changes this flow enough that the original complaint may no longer apply once revisited. Re-evaluate after other fixes settle rather than guessing at scope now.

### 18. ✅ FIXED — Points History chart only plots the human manager, with no axis labels

`frontend/components/AnalyticsPanel.tsx`'s points-history chart shows only "You" — the three bots' cumulative-points lines aren't plotted, and neither chart axis is labeled, making the chart hard to read on its own.

Fixed with `GET /api/squad/history?manager_id=` accepting any manager (was hardcoded to the human), `page.tsx` fetching every manager's history in parallel, and `AnalyticsPanel` plotting one polyline per manager with a legend plus labeled/ticked axes. Colors are assigned by a fixed human-first-then-alphabetical order so they stay stable as standings reorder by rank. Verified visually through two completed rounds — all four lines, legend, and axis labels render correctly.

### 19. ✅ FIXED — Transfer market table jumps when switching between All and Watchlist tabs

`frontend/components/TransferMarket.tsx` — column widths aren't fixed, so switching tabs (which changes the row content) reflows the `<table>`'s column widths and visibly shifts the whole table. Needs fixed column widths (e.g. `table-fixed` with explicit widths) so tab switches don't reflow.

Fixed with `table-fixed` and an explicit width on every column except Player (which takes the remaining space), plus `truncate`/`min-w-0` on the name/club cell so long values clip instead of overflowing. Verified visually — column x-positions are identical between the All and Watchlist tabs.

### 20. ✅ FIXED — Captain badge is clipped to about a quarter of the icon

`frontend/components/TeamBlock.tsx`'s `PlayerCard` renders the captain "C" badge as `absolute -top-2.5 -right-2` on a card with `overflow-hidden` — the badge's negative offset pushes most of it outside the card's clipped bounds, so only a sliver is visible instead of the full circular badge.

**Root cause**: the card's own `overflow-hidden` existed only to clip the colored name/club header strip's square corners to match the card's `rounded-lg` — it wasn't meant to clip the badge, which just happened to be a sibling inside the same clipped box. Fixed by moving `overflow-hidden` (plus a matching `rounded-t-lg`) onto just that header strip div, freeing the outer card to render the badge in full. Verified via a regression test asserting the card's className no longer contains `overflow-hidden` and that the badge is still a descendant of the card.

### 21. ✅ FIXED — "Calculate Results" required a manual click even after the match finished playing

Per user request: the round should still advance to results if the user manually clicks "Calculate Results" at any time, but it should *also* auto-advance once the 30-second live playback window has actually finished, so a user who just watches doesn't have to remember to click through.

Fixed in `frontend/app/page.tsx`: `handleAdvance` is now memoized, and a new effect starts a 30-second timer (`PLAYBACK_SECONDS_MS`, mirroring backend's `PLAYBACK_SECONDS`) whenever the round enters `live_round`, calling the same `handleAdvance` the button uses. Manually clicking still works immediately. Verified end-to-end: started a round, touched nothing for the full window, and it auto-advanced to Results with points recorded.

---

## Third batch (found after the first 21 were addressed)

### 22. ✅ FIXED — Drag-and-drop reorder doesn't work between two forwards specifically

Per #14's fix, dragging one starting-XI player onto another same-position starter should swap their display order. User confirms this works for DEF and MID pairs, but **not for FWD** — dragging one forward onto another has no visible effect. Since FWD rows typically have fewer starters (2-3 depending on formation) than DEF/MID, the bug is likely something specific to a short list (e.g. an off-by-one in `orderedPlayerIds` reconciliation, or the FWD row's players not being found in the base array) rather than a general drag/drop regression.

**Root cause wasn't position-specific at all** — user clarified they'd released and signed a new forward right before it broke. `handleDrop`'s cosmetic-swap branch fell back to the raw (stale) `orderedPlayerIds` state once it was non-empty, instead of the freshly-reconciled `orderedIds` computed every render; a sign/release introducing a new player id made `indexOf` return -1 for that id, silently no-opping any swap involving it forever after. Fixed by always basing the swap on `orderedIds`. Verified live with the user's exact repro sequence (swap two FWDs → release one → sign+rotate a replacement → swap the new starter with the other FWD) — now works.

### 23. ✅ FIXED — Live Matches block resizes as events stream in

`frontend/components/LiveMatches.tsx`'s event feed (`<ul className="... max-h-[420px] overflow-y-auto">`) grows in height as more events arrive up to its max-height cap, causing the whole block (and everything below it) to shift down during the live window instead of staying a fixed size from the moment the round goes live.

Fixed by wrapping both the empty-state placeholder and the populated list in one `h-[420px] overflow-y-auto` container instead of `max-h` on just the `<ul>` — the block is always exactly 420px regardless of event count. Verified the rendered height is exactly 420px via direct DOM measurement.

### 24. ✅ FIXED — Squad Heatmap tiles truncate names and only have 3 size tiers, distorting proportions

`frontend/components/AnalyticsPanel.tsx`'s `tierRowSpan()` only produces 3 discrete tile sizes (`row-span-3`/`row-span-2`/`row-span-1`) regardless of how many distinct point totals exist in the squad, so tiles that should look proportionally very different in value end up the same size — and within a tile, `truncate` on the player-name span cuts off longer names entirely instead of wrapping. Consider allowing the name to wrap onto 2 lines, and revisit the sizing tiers so area more faithfully reflects each player's points.

**Root cause**: `tierRowSpan()` was keyed off price-sorted RANK (a fixed 3-way split of the squad list), not the player's actual points value — unrelated to what the tile's color already encoded. Fixed by scaling tile size to `points / maxSquadPoints` across 5 tiers (`row-span-5` → `row-span-1`), and swapping the name span's `truncate` for `line-clamp-2` so longer names wrap instead of being cut off. Verified live: signed a full squad, played through a round for varied points (0-8), and confirmed via DOM measurement that the top scorer's tile (8 pts) rendered at 372px vs 68px for 0-point players, with a long name ("Giorgi Mamardashvili") wrapping onto 2 lines.

### 25. ✅ FIXED — Squad Heatmap's player point sum doesn't match the manager's total in the standings table

Summing every tile's points value in the Squad Heatmap does not equal that manager's `total_points` shown in the League Standings table. Needs investigation before deciding on a fix — the most likely explanation is that `total_points` is a running sum across all completed rounds including points earned by players who have since been transferred out of the squad (and are no longer in the heatmap, which only reflects the *current* roster), while captain doubling might also not be reflected consistently in the heatmap's per-player values. Confirm the actual cause before changing either the heatmap or the standings calculation.

**Root cause (confirmed via investigation, three compounding factors)**: (1) the heatmap's per-player points come from `season_points` — a flat, global `SUM(points)` per player (`backend/app/league/points.py`) with no captain multiplier — while `backend/app/league/standings.py` doubles the captain's points when accumulating `total_points`; (2) the heatmap includes bench players, while `standings.py` only counts starters each round; (3) once any transfer happens, exact reconciliation is architecturally impossible — `total_points` permanently bakes in points from players since transferred out, and there's no historical squad snapshot to recompute "what this manager's roster looked like in round N" after the fact.

Discussed with the user: rather than force an equivalence the schema can't actually guarantee (factor 3 alone makes it structurally unreachable after any transfer), added an info icon/tooltip on the "Squad Heatmap" heading in `frontend/components/AnalyticsPanel.tsx` clarifying that these are each player's personal points, and that the manager's actual total depends on the starting lineup and captain chosen each round. Verified live: hovering the icon shows the tooltip text correctly.

---

## Fourth batch (found after the first 25 were addressed)

### 26. ✅ FIXED — Squad Heatmap: revise tile sizing/coloring to price-driven size + vivid points-based color

Per user request, revise `frontend/components/AnalyticsPanel.tsx`'s heatmap encoding from the #24 fix: tile **size** should scale with player **price** instead of points (currently `tierRowSpan()` scales to points-relative-to-squad-max); tile **color** should stay driven by points, but as a vivid 3-way scale — lowest scorer in the squad → most vivid red, a mid-range scorer → vivid yellow, the top scorer → vivid green — rather than the current fixed absolute point thresholds (`>=8` / `>=4` / else) using muted "tint" background classes.

Fixed: `tierRowSpan()` now takes `player.price`/`maxPlayerPrice` instead of points; `bandClass()` now takes `(points, minPlayerPoints, maxPlayerPoints)` and maps the squad-relative ratio to `bg-negative`/`bg-caution-bright`/`bg-positive-strong` (vivid tokens from `globals.css`, not the `-tint` pastels), with a neutral fallback when every player is tied (no meaningful low/high to contrast). Verified live: top scorer's tile is visibly the largest (price-driven) and green; a 0-point tile is small and red.

### 27. ✅ FIXED — Manager tab list reorders as points change — should stay in a fixed order

`frontend/components/TeamBlock.tsx`'s manager-selector tabs (My Team + 3 bots) are driven by the `managers` prop, which is the rank-sorted `standings` array — so the tab order visibly shuffles round to round as total points change. User wants a fixed, stable order instead: the human manager ("My Team") always first, then the three bots in a stable order that never changes with standings.

Fixed by sorting into `orderedManagers` (human first, then bots alphabetically by name) before rendering the tab list, mirroring the same fixed-order pattern `AnalyticsPanel.tsx` already used for its chart legend/line colors. Verified with a test that re-renders the same managers under two different rank orderings and asserts the tab order never changes.

### 28. ✅ FIXED — Round can be started without a captain selected

`POST /api/round/advance`'s `planning -> live_round` validation currently checks squad size (15 players) but not that a captain is set. A round can start with `captain_player_id` still `null`, silently losing the captain-doubling bonus for that round with no warning to the user.

Fixed in `backend/app/league/round_lifecycle.py`: a new `_find_manager_without_captain()` check (mirroring the existing `_find_incomplete_squad()` shape) raises `NoCaptainSet` right after the quota check, mapped to a 400 in `main.py` the same way. `sign_full_squad` (test helper) now also assigns a captain, since it's meant to produce a squad that's actually round-ready. Verified live: signed a full 15-player squad with no captain, clicked "Start Round" — got "Your squad has no captain — pick one before starting the round" in the header, round stayed on Planning; picking a captain and retrying advanced normally.

*(While verifying this fix, discovered an unrelated leftover Docker container occupying port 8000 that was intercepting some local requests — see session note; not a code defect.)*

### 29. ✅ FIXED — Duplicate the budget-remaining readout in the Transfer Market panel

Budget remaining is currently only shown in the header (`HeaderSeasonControl`). User wants it also shown in the Transfer Market panel's top-right corner, so budget is visible while browsing/signing players without looking back up at the header.

Fixed by adding a `budgetRemaining` prop to `TransferMarket`, rendered top-right of its header row, wired from the same `humanBudget` value `page.tsx` already computed for the header. Verified live.

---

## Fifth batch

### 30. ✅ FIXED — Clicking "Calculate Results" leaves the live match feed lagging behind the already-computed results

Points/standings for a round are fully computed the instant `planning -> live_round` fires (per PLAN.md section 6), and clicking "Calculate Results" early is supposed to be safe since the result is already correct. But the *visual* live-match feed/scoreboard is paced by the SSE stream over the 30-second `PLAYBACK_SECONDS` window (`backend/app/main.py`'s `stream_round` generator, gated on each event's `minute`) — so if the user clicks "Calculate Results" before that window elapses, the match cards/event feed keep trickling in the remaining not-yet-delivered events *after* the phase has already flipped to "results", looking like the matches are still being played out even though the final score is already known. Clicking "Calculate Results" should immediately flush every remaining event for that round so match cards jump straight to their final state, in sync with the already-finalized standings.

Fixed by adding `LiveRoundEventBus.fast_forward(round_index)` (`backend/app/live/event_bus.py`), called from the `/api/round/advance` route the moment a `live_round -> results` transition happens (no new events to publish for that branch, so this replaces that no-op). It pushes `published_at` a full hour into the past — comfortably more than any real `PLAYBACK_SECONDS` — so every event's due-time check (`now >= published_at + (minute/90)*PLAYBACK_SECONDS`) is immediately satisfied regardless of minute, on the very next SSE poll tick. Verified against a real running server: started a round, called "Calculate Results" immediately, then opened `/api/stream/round` — all 82 of that round's events arrived within ~3 seconds instead of trickling in over the full 30s window.

### 31. ✅ FIXED — Squad Heatmap: use 5 shades instead of 3 for the points color scale

Per user request, refine the vivid 3-color points scale from #26 into 5 shades for finer gradation: top performer → vivid green, good-but-not-top → light green, average → yellow, below-average-but-not-worst → light red, worst → red.

Fixed in `frontend/components/AnalyticsPanel.tsx`'s `bandClass()`: reuses the same 5 ratio breakpoints (`>=0.8`/`>=0.6`/`>=0.4`/`>=0.2`/else) already established for price-based tile sizing, mapping to `bg-positive-strong` (vivid green) → `bg-positive-tint` (light green) → `bg-caution-bright` (yellow) → `bg-negative-tint` (light red) → `bg-negative-strong` (red), each with matching border/text colors for contrast. Verified via unit test asserting all 5 exact classes for 5 players spanning the full ratio range (1.0/0.7/0.5/0.3/0.0). **Not yet manually verified in a live browser** — the `claude-in-chrome` extension was disconnected during this session and didn't reconnect after retries; the live data checked via API showed a real point spread (-1 to 12) that would exercise at least 3 of the 5 tiers. Worth a quick visual glance next session to confirm the actual rendered colors look right.
