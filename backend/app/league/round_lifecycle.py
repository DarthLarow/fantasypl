import random
import sqlite3
import uuid
from datetime import datetime, timezone

from .bot_manager import run_bot_planning
from .constants import SQUAD_QUOTAS
from .simulation import simulate_round
from .standings import compute_round_standings

TOTAL_SQUAD_SIZE = sum(SQUAD_QUOTAS.values())


class InvalidPhaseTransition(Exception):  # noqa: N818 — plan-specified public interface name
    pass


class SeasonComplete(Exception):  # noqa: N818 — plan-specified public interface name
    pass


class IncompleteSquad(Exception):  # noqa: N818 — plan-specified public interface name
    pass


class NoCaptainSet(Exception):  # noqa: N818 — plan-specified public interface name
    pass


def _find_manager_without_captain(conn: sqlite3.Connection) -> str | None:
    """Return a human-readable description of the first manager with no
    captain set ("Your squad" for the human manager, "<Bot name>'s squad"
    otherwise), or None if every manager has a captain. Bots always pick one
    during planning (see bot_manager.py), so in practice only the human can
    trip this, but the query is manager-generic for consistency with
    `_find_incomplete_squad` above."""
    row = conn.execute(
        """
        SELECT m.name, m.is_bot
        FROM managers m
        JOIN squads s ON s.manager_id = m.id
        WHERE s.captain_player_id IS NULL
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return None
    return "Your squad" if not row["is_bot"] else f"{row['name']}'s squad"


def _find_incomplete_squad(conn: sqlite3.Connection) -> str | None:
    """Return a human-readable description of the first manager whose squad
    is short of the full 15-player quota ("Your squad" for the human
    manager, "<Bot name>'s squad" otherwise), or None if every manager's
    squad is complete. A squad can only ever be *short* of quota
    (sign_player already blocks exceeding any position's cap), so a bare
    player-count check is equivalent to checking every position individually.
    """
    row = conn.execute(
        """
        SELECT m.name, m.is_bot
        FROM managers m
        JOIN squads s ON s.manager_id = m.id
        LEFT JOIN squad_players sp ON sp.squad_id = s.id
        GROUP BY m.id
        HAVING COUNT(sp.id) < ?
        LIMIT 1
        """,
        (TOTAL_SQUAD_SIZE,),
    ).fetchone()
    if row is None:
        return None
    return "Your squad" if not row["is_bot"] else f"{row['name']}'s squad"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_current_round(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM rounds ORDER BY round_index DESC LIMIT 1").fetchone()


def total_rounds(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT MAX(round_index) AS max_index FROM fixtures").fetchone()
    return row["max_index"] or 0


def is_season_complete(conn: sqlite3.Connection) -> bool:
    current = get_current_round(conn)
    return current["phase"] == "results" and current["round_index"] >= total_rounds(conn)


def advance_round(conn: sqlite3.Connection, rng: random.Random | None = None) -> dict:
    rng = rng or random.Random()
    current = get_current_round(conn)
    events: list[dict] = []

    if current["phase"] == "planning":
        run_bot_planning(conn, rng)

        incomplete_squad_desc = _find_incomplete_squad(conn)
        if incomplete_squad_desc is not None:
            raise IncompleteSquad(
                f"{incomplete_squad_desc} is short of the {TOTAL_SQUAD_SIZE}-player "
                "quota — sign a replacement before starting the round"
            )

        no_captain_desc = _find_manager_without_captain(conn)
        if no_captain_desc is not None:
            raise NoCaptainSet(
                f"{no_captain_desc} has no captain — pick one before starting the round"
            )

        events = simulate_round(conn, current["id"], rng)
        conn.execute("UPDATE rounds SET phase = 'live_round' WHERE id = ?", (current["id"],))
        conn.commit()
        return {"round_index": current["round_index"], "phase": "live_round", "events": events}

    if current["phase"] == "live_round":
        compute_round_standings(conn, current["id"])
        conn.execute("UPDATE rounds SET phase = 'results' WHERE id = ?", (current["id"],))
        conn.commit()
        return {"round_index": current["round_index"], "phase": "results", "events": []}

    if current["phase"] == "results":
        if current["round_index"] >= total_rounds(conn):
            raise SeasonComplete(
                f"Season complete after round {current['round_index']} — "
                "reset the season to play again"
            )
        new_round_index = current["round_index"] + 1
        conn.execute(
            "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, 'planning', ?)",
            (str(uuid.uuid4()), new_round_index, _now()),
        )
        conn.commit()
        return {"round_index": new_round_index, "phase": "planning", "events": []}

    raise InvalidPhaseTransition(f"Unknown phase: {current['phase']}")
