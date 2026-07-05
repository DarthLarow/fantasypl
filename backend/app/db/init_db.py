import random
import sqlite3
import uuid
from datetime import datetime, timezone

from app.league.constants import BOT_MANAGERS, DEFAULT_FORMATION, STARTING_BUDGET
from app.league.draft import RANK_KEYS, draft_squad
from app.league.fixtures import generate_round_robin_schedule
from app.league.lineup import compute_starting_lineup
from app.league.models import Player
from app.league.seed_players import build_player_pool

from .schema import create_schema

TOP_N = 3
HUMAN_MANAGER_ID = "default"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _insert_manager(conn: sqlite3.Connection, manager_id: str, name: str, is_bot: bool) -> None:
    conn.execute(
        "INSERT INTO managers (id, name, is_bot, budget_remaining, created_at) VALUES (?, ?, ?, ?, ?)",
        (manager_id, name, int(is_bot), STARTING_BUDGET, _now()),
    )


def _insert_players(conn: sqlite3.Connection, players: list[Player]) -> None:
    conn.executemany(
        "INSERT INTO players (id, name, position, club, price, skill_rating) VALUES (?, ?, ?, ?, ?, ?)",
        [(p.id, p.name, p.position, p.club, p.price, p.skill_rating) for p in players],
    )


def _create_empty_squad(conn: sqlite3.Connection, manager_id: str) -> str:
    squad_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO squads (id, manager_id, formation, captain_player_id, updated_at) VALUES (?, ?, ?, NULL, ?)",
        (squad_id, manager_id, DEFAULT_FORMATION, _now()),
    )
    return squad_id


def _persist_squad(conn: sqlite3.Connection, manager_id: str, squad: list[Player]) -> None:
    squad_id = _create_empty_squad(conn, manager_id)
    lineup = compute_starting_lineup(squad, DEFAULT_FORMATION)
    conn.executemany(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) VALUES (?, ?, ?, ?, ?)",
        [
            (str(uuid.uuid4()), squad_id, p.id, int(lineup[p.id]), _now())
            for p in squad
        ],
    )
    total_spent = sum(p.price for p in squad)
    conn.execute(
        "UPDATE managers SET budget_remaining = ? WHERE id = ?",
        (STARTING_BUDGET - total_spent, manager_id),
    )


def _insert_fixtures(conn: sqlite3.Connection, clubs: list[str], rng: random.Random) -> None:
    schedule = generate_round_robin_schedule(clubs, rng)
    rows = [
        (str(uuid.uuid4()), round_index, club_a, club_b)
        for round_index, pairings in enumerate(schedule, start=1)
        for club_a, club_b in pairings
    ]
    conn.executemany(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES (?, ?, ?, ?)",
        rows,
    )


TABLES_IN_DELETE_ORDER = (
    "chat_messages",
    "standings",
    "round_events",
    "fixtures",
    "rounds",
    "watchlist",
    "squad_players",
    "squads",
    "players",
    "managers",
)


def reset_and_seed(conn: sqlite3.Connection, rng: random.Random | None = None) -> None:
    """Wipes and rebuilds the entire league on every call — by design, the app
    always starts a fresh season on launch (there is no cross-restart
    persistence for gameplay state; see planning/PLAN.md section 7)."""
    create_schema(conn)

    try:
        for table in TABLES_IN_DELETE_ORDER:
            conn.execute(f"DELETE FROM {table}")

        rng = rng or random.Random()

        _insert_manager(conn, HUMAN_MANAGER_ID, "You", is_bot=False)
        bot_ids: dict[str, str] = {}
        for bot in BOT_MANAGERS:
            bot_id = str(uuid.uuid4())
            bot_ids[bot["persona"]] = bot_id
            _insert_manager(conn, bot_id, bot["name"], is_bot=True)

        pool = build_player_pool()
        _insert_players(conn, pool)

        clubs = sorted({p.club for p in pool})
        _insert_fixtures(conn, clubs, rng)

        # The pool is not exclusively owned (see planning/PLAN.md section 6) — every
        # manager drafts independently from the same full pool, so squads may overlap.
        for bot in BOT_MANAGERS:
            squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS[bot["persona"]], TOP_N, rng)
            _persist_squad(conn, bot_ids[bot["persona"]], squad)

        # My Team (the human manager) starts empty on every fresh season — no
        # auto-draft, no auto-fill; the user builds it themselves via the
        # market (deliberate deviation from planning/PLAN.md section 2's
        # original "never empty" screen — see docs/KNOWN_ISSUES.md #8).
        _create_empty_squad(conn, HUMAN_MANAGER_ID)

        conn.execute(
            "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'planning', ?)",
            (str(uuid.uuid4()), _now()),
        )
    except Exception:
        conn.rollback()
        raise

    conn.commit()
