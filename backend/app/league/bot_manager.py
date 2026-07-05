import random
import sqlite3
from typing import Callable

from .constants import BOT_MANAGERS
from .draft import RANK_KEYS
from .lineup import persist_starting_lineup
from .models import Player
from .points import compute_season_points
from .transfers import TransferError, release_player, sign_player

MAX_TRANSFERS_PER_ROUND = 2


def _live_rank_keys(conn: sqlite3.Connection) -> dict[str, Callable[[Player], float]]:
    """Richards's price-based metric never changes. Carragher and Henry rank
    by real season points once any round has history; before that, they fall
    back to the same skill_rating-based keys used at draft time."""
    has_history = conn.execute("SELECT COUNT(*) AS c FROM round_events").fetchone()["c"] > 0
    if not has_history:
        return dict(RANK_KEYS)

    season_points = compute_season_points(conn)

    def carragher_key(p: Player) -> float:
        return season_points.get(p.id, 0.0)

    def henry_key(p: Player) -> float:
        return season_points.get(p.id, 0.0) / p.price

    return {
        "richards": RANK_KEYS["richards"],
        "carragher": carragher_key,
        "henry": henry_key,
    }


def _available_for(conn: sqlite3.Connection, manager_id: str) -> list[Player]:
    """Players not currently in manager_id's own squad. The pool is not
    exclusively owned (planning/PLAN.md section 6) — another manager already
    holding a player doesn't make it unavailable to this one."""
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    rows = conn.execute(
        "SELECT * FROM players WHERE id NOT IN "
        "(SELECT player_id FROM squad_players WHERE squad_id = ?)",
        (squad_id,),
    ).fetchall()
    return [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]


def _squad_players(conn: sqlite3.Connection, manager_id: str) -> list[Player]:
    rows = conn.execute(
        """
        SELECT p.* FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        JOIN squads s ON s.id = sp.squad_id
        WHERE s.manager_id = ?
        """,
        (manager_id,),
    ).fetchall()
    return [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]


def _bot_manager_id(conn: sqlite3.Connection, persona: str) -> str:
    name = next(bot["name"] for bot in BOT_MANAGERS if bot["persona"] == persona)
    return conn.execute("SELECT id FROM managers WHERE name = ?", (name,)).fetchone()["id"]


def _set_captain_to_best_starter(conn: sqlite3.Connection, manager_id: str, rank_key) -> None:
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    rows = conn.execute(
        """
        SELECT p.* FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1
        """,
        (squad_id,),
    ).fetchall()
    starters = [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]
    captain = max(starters, key=rank_key)
    conn.execute("UPDATE squads SET captain_player_id = ? WHERE id = ?", (captain.id, squad_id))
    conn.commit()


def run_bot_planning(conn: sqlite3.Connection, rng: random.Random) -> None:
    live_rank_keys = _live_rank_keys(conn)
    for bot in BOT_MANAGERS:
        persona = bot["persona"]
        manager_id = _bot_manager_id(conn, persona)
        rank_key = live_rank_keys[persona]
        num_transfers = rng.randint(0, MAX_TRANSFERS_PER_ROUND)

        for _ in range(num_transfers):
            squad = _squad_players(conn, manager_id)
            available = _available_for(conn, manager_id)
            manager = conn.execute(
                "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
            ).fetchone()

            worst = min(squad, key=rank_key)
            upgrades = sorted(
                (
                    p
                    for p in available
                    if p.position == worst.position
                    and rank_key(p) > rank_key(worst)
                    and (p.price - worst.price) <= manager["budget_remaining"]
                ),
                key=rank_key,
                reverse=True,
            )
            if not upgrades:
                break

            try:
                release_player(conn, manager_id, worst.id)
                sign_player(conn, manager_id, upgrades[0].id)
            except TransferError:
                break

        persist_starting_lineup(conn, manager_id)
        _set_captain_to_best_starter(conn, manager_id, rank_key)
