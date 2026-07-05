"""Shared test-only helpers (not part of the app)."""

import random
import uuid
from datetime import datetime, timezone

from app.league.constants import DEFAULT_FORMATION, STARTING_BUDGET
from app.league.draft import RANK_KEYS, draft_squad
from app.league.lineup import compute_starting_lineup
from app.league.seed_players import build_player_pool

TOP_N = 3


def sign_full_squad(conn, manager_id: str, rng: random.Random | None = None) -> None:
    """Gives `manager_id` a complete 15-player squad on top of the empty
    `squads` row `reset_and_seed` already created for it, the way a user
    would build one up through the market. Since defect #8, only the bot
    managers get auto-drafted at seed time — My Team starts empty — so tests
    that exercise squad-management/round-lifecycle/chat logic unrelated to
    that empty-start behavior itself use this to set up a populated squad.
    """
    rng = rng or random.Random()
    pool = build_player_pool()
    squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["henry"], TOP_N, rng)
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    lineup = compute_starting_lineup(squad, DEFAULT_FORMATION)
    now = datetime.now(timezone.utc).isoformat()
    conn.executemany(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) VALUES (?, ?, ?, ?, ?)",
        [(str(uuid.uuid4()), squad_id, p.id, int(lineup[p.id]), now) for p in squad],
    )
    total_spent = sum(p.price for p in squad)
    conn.execute(
        "UPDATE managers SET budget_remaining = ? WHERE id = ?",
        (STARTING_BUDGET - total_spent, manager_id),
    )
    conn.commit()
