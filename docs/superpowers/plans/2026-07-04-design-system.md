# Design System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Style note for this plan (different from every plan before it):** this is not TDD code — there are no automated tests, "acceptance criteria" means opening the HTML in a browser and checking it against a checklist. More importantly: **this plan deliberately does not prescribe FantasyPL's visual identity.** The only hard constraint is "light theme" — the full palette (including any accent/primary/secondary colors), all typography, the layout metaphor, motion, and the one memorable signature moment are all for whoever executes Task 1 to decide, using the `frontend-design` skill's own brainstorm → critique → build process. Do not default to a generic look (warm cream + serif, dark + neon accent, broadsheet hairlines) and do not reach for a "Bloomberg terminal" aesthetic either — that was inherited from an earlier, unrelated project and has been deliberately dropped. FantasyPL gets its own identity here, colors included.

**Goal:** Establish FantasyPL's own visual identity (light theme) and produce a working, synced Claude Design project covering every screen element the app needs — team management, transfer market, live matches, league standings, and AI chat — as one single-screen dashboard.

**Architecture:** Local, self-contained HTML/CSS mockup files under `design/`, one per functional block plus a token/style-guide foundation and a full composite assembly, built using the `frontend-design` skill for aesthetic judgment. The finished set is synced to a claude.ai/design project via the `DesignSync` tool (creating the project if the user doesn't already have one — no manual setup required from the user beyond a one-time permission grant).

**Tech Stack:** Plain HTML + CSS (custom properties for tokens), minimal vanilla JS only where needed to demonstrate interactive states (tab switching, a mock live-event trigger) — no framework. The real implementation framework (Next.js/React) is the Frontend plan's job, not this one.

## Global Constraints

- **Light theme.** That is the only fixed constraint on the visual direction — see the style note above.
- **No fixed colors.** The entire palette — including whatever accent/primary/secondary colors the design ends up needing (e.g. for primary actions, live-event emphasis, positive/negative points) — is chosen from scratch in Task 1, alongside typography, the layout metaphor, and any signature motion/visual moment. Apply whatever Task 1 decides consistently afterward.
- **Single screen, dashboard-style** — no client-side routing, no separate pages. Internal scroll/overflow within panels is fine; the shell itself doesn't scroll as one long page.
- **Rotating a bench player into the starting XI is drag-and-drop** (confirmed design decision) — drag a bench card onto a same-position starter to swap them.
- Every functional block listed in Tasks 2-7 must be represented somewhere in the final composite (Task 8) — nothing gets dropped for lack of space; if the dashboard genuinely can't fit everything at once, resolve it with tabs/collapsible sections within the one screen, not by cutting a block.
- Mock data throughout should be recognizable and plausible: real Premier League player/club names from `planning/PLAN.md` section 6's curated pool, the three named bots (Micah "Big Spender" Richards, Jamie "The Analyst" Carragher, Thierry "Balanced" Henry), realistic prices/points (not placeholder "Lorem Ipsum" or "Player 1").

## File Structure

```
design/
├── tokens.css                  # CREATE: color/type/spacing custom properties (Task 1)
├── style-guide.html            # CREATE: type scale, color swatches, buttons, badges (Task 1)
├── header-season-control.html  # CREATE: header + stage stepper + reset season (Task 2)
├── team-block.html             # CREATE: manager tabs + pitch + bench + formation selector (Task 3)
├── market-block.html           # CREATE: transfer market, tabs, sortable table (Task 4)
├── matches-block.html          # CREATE: live match cards + event feed (Task 5)
├── analytics-block.html        # CREATE: heatmap + standings + points chart (Task 6)
├── chat-panel.html             # CREATE: AI chat panel (Task 7)
└── dashboard.html              # CREATE: full single-screen composite (Task 8)
```

---

### Task 1: Design plan and foundations

**Files:**
- Create: `design/tokens.css`
- Create: `design/style-guide.html`

This is the task where FantasyPL's actual visual identity gets decided. Everything after this task just applies what's established here.

- [ ] **Step 1: Invoke the `frontend-design` skill and work through its brainstorm process**

Follow the skill's own process: brainstorm a compact token system (color, type, layout concept, one signature element) grounded in the actual subject — a fantasy football manager where a human competes against three named AI rival managers and watches live matches unfold. The only constraint going in is light theme; the palette itself (how many accent colors, which hues, what they each mean — e.g. a color for primary actions, one for live-event emphasis, semantic colors for positive/negative points) is chosen here, not inherited from anywhere.

Then critique the plan against the skill's own checklist before building: does any part of it read like a generic default rather than a choice made for *this* brief? Revise anything that does, and note what changed and why.

- [ ] **Step 2: Write `design/tokens.css`**

Translate the finished design plan into CSS custom properties: the full color palette decided in Step 1 (backgrounds, surfaces, text, borders, accent/primary/secondary colors, any semantic colors for positive/negative points or card colors), the type scale (font families for each role, sizes, weights), and a spacing scale. This file is the single source of truth every other file in this plan links to — no hardcoded colors/sizes in later files that bypass it.

- [ ] **Step 3: Write `design/style-guide.html`**

A single page previewing the whole system in one place: color swatches with names and hex values, the full type scale with real sample text (headings, body, numeric/data text if a distinct numeric treatment was chosen), button variants (primary/secondary, using whatever colors Step 1 assigned to those roles), badges/pills (e.g. for captain, watchlist, connection status), and a small demonstration of the signature moment/motion decided in Step 1. First line of the file: `<!-- @dsCard group="Foundations" -->`.

- [ ] **Step 4: Open it in a browser and self-review**

Check it against the brief one more time: does this feel like FantasyPL specifically, or would it work unchanged for any other dashboard? If the latter, go back and sharpen something before moving on — every later task builds directly on this file.

- [ ] **Step 5: Commit**

```bash
git add design/tokens.css design/style-guide.html
git commit -m "design: establish FantasyPL's visual identity (light theme, tokens, style guide)"
```

---

### Task 2: Header and season control

**Files:**
- Create: `design/header-season-control.html`

**Must represent** (functional content, not visual treatment — that's Task 1's system applied here):
- App identity/wordmark
- Connection status indicator (three states: connected / reconnecting / disconnected) — reflects the round-event SSE stream per `planning/PLAN.md` section 10
- Budget remaining (a dollar figure)
- League rank (e.g. "2nd of 4") and total points
- Stage stepper: **Planning → Live Round → Results**, current stage visibly distinct from the other two, with a single contextual action button whose label changes per phase (e.g. "Start Round" in Planning, "Calculate Results" in Live Round, "Next Round" in Results)
- A second state of the same component showing **season complete**: the stepper's action button replaced entirely by a "Reset Season" button (per `planning/PLAN.md` section 6 — `season_complete: true` from `GET /api/round`)

- [ ] **Step 1: Build both states (mid-season and season-complete) in one file**

Use a simple toggle (two buttons at the top of the page, outside the component itself, switching a CSS class) so both states are inspectable without needing two separate files. First line: `<!-- @dsCard group="Header" -->`.

- [ ] **Step 2: Self-review in a browser, then commit**

```bash
git add design/header-season-control.html
git commit -m "design: header and season control block"
```

---

### Task 3: Team block (squad management)

**Files:**
- Create: `design/team-block.html`

**Must represent:**
- **Manager selector** — tabs or similar for **My Team**, Micah "Big Spender" Richards, Jamie "The Analyst" Carragher, Thierry "Balanced" Henry (viewing any manager's squad is read-only except for "My Team" — see `planning/PLAN.md` section 6; `GET /api/squad?manager_id=...` already supports fetching any manager)
- **Pitch view** — starting XI arranged by role (GK/DEF/MID/FWD) according to a formation (show at least one concrete formation, e.g. 4-4-2), each player as a card showing name, club, price, live points; captain visibly marked
- **Bench strip** — the 4 non-starting squad members, separate from the pitch
- **Formation selector** — all 7 formations from `planning/PLAN.md` section 6 available (4-4-2, 4-3-3, 3-5-2, 3-4-3, 4-5-1, 5-3-2, 5-4-1)
- **Drag-and-drop rotation** — dragging a bench card onto a same-position starter visibly indicates the swap target (e.g. a drop-zone highlight) before the drop; show the result as a second state (or a real working drag interaction if straightforward to demo with vanilla JS — a static "before/after" pair is also acceptable if implementing live drag-and-drop in a mockup isn't worth the effort here)
- Budget remaining specific to this manager's squad

- [ ] **Step 1: Build the "My Team" state with a full formation, bench, and at least one drag-and-drop interaction demonstrated**

First line: `<!-- @dsCard group="Team" -->`.

- [ ] **Step 2: Build the read-only bot-manager state (e.g. switch the tab to Richards)**

Same layout, no formation selector or drag affordance (bots aren't editable by the human) — make the read-only nature visually obvious, not just functionally true.

- [ ] **Step 3: Self-review in a browser, then commit**

```bash
git add design/team-block.html
git commit -m "design: team block with manager selector, pitch, bench, and drag-and-drop rotation"
```

---

### Task 4: Transfer market block

**Files:**
- Create: `design/market-block.html`

**Must represent:**
- Two tabs: **All** (players not in the user's squad) and **Watchlist** (only `is_watched: true` players) — per our earlier discussion, this is a client-side filter, not two different data sources
- Table columns: player (name + club), price, points (`season_points`), watchlist (star icon, toggleable)
- Sortable by price and by points (show the sorted-column indicator)
- A live-update moment: a row that just scored flashes briefly and, if the table is sorted by points, visibly moves to its new position — show this as a distinct state/screenshot-style freeze-frame if full animation isn't practical in a static mockup

- [ ] **Step 1: Build the table with both tabs functional (real vanilla-JS tab switching) and both sort orders demonstrated**

First line: `<!-- @dsCard group="Market" -->`.

- [ ] **Step 2: Build the live-flash-and-resort moment as a visible state**

- [ ] **Step 3: Self-review in a browser, then commit**

```bash
git add design/market-block.html
git commit -m "design: transfer market block with tabs, sorting, and live re-sort moment"
```

---

### Task 5: Live matches block

**Files:**
- Create: `design/matches-block.html`

**Must represent:**
- This round's fixtures from `GET /api/round/fixtures` — 3 match cards for the 6-club pool, each showing both club names
- Live score building up per match as goal events arrive (per `planning/PLAN.md` section 6's 30-second playback)
- Match status/time (e.g. a running "minute" indicator, matching the `minute` field on each event)
- An event feed/log — at minimum goals and cards, with player name and minute
- The live-event moment (this pairs naturally with whatever signature motion Task 1 established) — show it triggered on at least one card

- [ ] **Step 1: Build the 3 match cards with a live event feed and at least one triggered live-event moment**

First line: `<!-- @dsCard group="Matches" -->`. A simple "simulate next event" button driving a small vanilla-JS demo is a reasonable way to make the live moment inspectable without a real backend connection.

- [ ] **Step 2: Self-review in a browser, then commit**

```bash
git add design/matches-block.html
git commit -m "design: live matches block with score, timer, and event feed"
```

---

### Task 6: Heatmap, standings, and points chart

**Files:**
- Create: `design/analytics-block.html`

**Must represent:**
- **Squad heatmap** — one rectangle per squad player, sized by price (weight) and colored by points (performance) — the fantasy-football equivalent of the original portfolio heatmap concept
- **League standings table** — the human manager plus the three bots, ranked by total points
- **Points history chart** — a line chart of the human manager's total points across completed rounds (`GET /api/squad/history`)

- [ ] **Step 1: Build all three as one coherent panel (or clearly related sub-panels)**

First line: `<!-- @dsCard group="Analytics" -->`. The chart can be a simple SVG polyline — no charting library needed for a static mockup.

- [ ] **Step 2: Self-review in a browser, then commit**

```bash
git add design/analytics-block.html
git commit -m "design: heatmap, league standings, and points history chart"
```

---

### Task 7: AI chat panel

**Files:**
- Create: `design/chat-panel.html`

**Must represent:**
- Docked/collapsible sidebar layout
- Message input and a scrolling conversation history (show a few example exchanges using realistic requests from our earlier discussion, e.g. "Build a team around Rice, Saka, and Reece James in a 4-3-3", "Who should I captain?", "Move Timber into the starting XI")
- Loading state while waiting for a response
- Executed actions (transfers, rotations, captain, formation changes) shown inline as confirmations distinct from plain conversational messages
- An example of a reported failure (e.g. "Could not find a player named X") shown in the assistant's voice, per the interface-writing guidance — direct and specific, not an apology

- [ ] **Step 1: Build the panel with a realistic conversation, a loading state, and at least one action-confirmation and one reported-failure message**

First line: `<!-- @dsCard group="Chat" -->`.

- [ ] **Step 2: Self-review in a browser, then commit**

```bash
git add design/chat-panel.html
git commit -m "design: AI chat panel with action confirmations"
```

---

### Task 8: Full single-screen composite

**Files:**
- Create: `design/dashboard.html`

- [ ] **Step 1: Assemble all six blocks (Tasks 2-7) into one coherent single-screen layout**

This is where the layout concept from Task 1 gets proven at real scale — decide the grid (e.g. chat docked to one side, team/market/matches as the main working area, analytics tucked into a secondary tab or lower panel) and confirm everything from the Global Constraints list is present somewhere on screen without needing to navigate to a different page.

- [ ] **Step 2: Check responsiveness down to tablet width**

Per `planning/PLAN.md` section 10 ("responsive but desktop-first, functional on tablet") — confirm the layout degrades sensibly, not just that it doesn't visually break.

- [ ] **Step 3: Self-review the whole thing against the original brief**

Does this look and feel like a specific, considered product — or could it be any dashboard? If the latter, this is the last chance to sharpen it before syncing to Claude Design.

- [ ] **Step 4: Commit**

```bash
git add design/dashboard.html
git commit -m "design: assemble full single-screen FantasyPL dashboard"
```

---

### Task 9: Sync to Claude Design

**Files:** none new — this task only uses the `DesignSync` tool

- [ ] **Step 1: Check for an existing design-system project**

Call `DesignSync` with `method: "list_projects"`. If the user already has a writable design-system project and wants to reuse it, use that `projectId`. Otherwise proceed to create one.

- [ ] **Step 2: Create a new project if needed**

Call `DesignSync` with `method: "create_project"`, `name: "FantasyPL"` (or ask the user for a preferred name if they'd rather choose). This requires a one-time permission grant from the user for design-system access on their claude.ai login — that's the only manual step in this entire plan.

- [ ] **Step 3: Finalize the write plan**

Call `DesignSync` with `method: "finalize_plan"`, `localDir` set to the `design/` directory, `writes` covering all 9 files from this plan (`tokens.css`, `style-guide.html`, `header-season-control.html`, `team-block.html`, `market-block.html`, `matches-block.html`, `analytics-block.html`, `chat-panel.html`, `dashboard.html`).

- [ ] **Step 4: Write the files**

Call `DesignSync` with `method: "write_files"`, `planId` from Step 3, each file referencing its `localPath` relative to `design/`.

- [ ] **Step 5: Confirm the Design System pane**

Ask the user to open their claude.ai/design project and confirm all cards appear correctly (the `@dsCard` markers from each file should build the pane's card index automatically — see the `DesignSync` tool's own notes on this). If anything looks wrong, fix the underlying HTML file and re-run `write_files` for just that file (never a wholesale replace).

---

## What This Plan Does Not Cover

Deliberately out of scope — each is its own plan per `planning/PLAN.md`:

- Actual Next.js/React implementation, component logic, and API wiring (Frontend plan — consumes this plan's synced Claude Design project as its visual reference)
- Docker, deployment scripts, and E2E tests (Docker, Scripts & E2E plan)

By the end of this plan, FantasyPL has its own considered visual identity (not inherited from any earlier project), every screen element from `planning/PLAN.md` is represented as a reviewable HTML mockup, and the whole set is live in a Claude Design project the user can browse, share, or hand to the Frontend plan as a build reference.
