import sqlite3
import uuid
from datetime import datetime, timezone

from .constants import SQUAD_QUOTAS


class TransferError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_squad_id(conn: sqlite3.Connection, manager_id: str) -> str:
    row = conn.execute("SELECT id FROM squads WHERE manager_id = ?", (manager_id,)).fetchone()
    if row is None:
        raise TransferError(f"No squad for manager {manager_id}")
    return row["id"]


def sign_player(conn: sqlite3.Connection, manager_id: str, player_id: str) -> None:
    squad_id = _get_squad_id(conn, manager_id)

    if conn.execute(
        "SELECT 1 FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_id),
    ).fetchone():
        raise TransferError("Player is already in this squad")

    # The player pool is not exclusively owned (planning/PLAN.md section 6) —
    # another manager may already hold this same player; that's allowed. Only
    # self-ownership (checked above) blocks a sign.

    player = conn.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()
    if player is None:
        raise TransferError(f"Unknown player {player_id}")

    manager = conn.execute("SELECT * FROM managers WHERE id = ?", (manager_id,)).fetchone()
    if manager["budget_remaining"] < player["price"]:
        raise TransferError("Insufficient budget")

    position_count = conn.execute(
        """
        SELECT COUNT(*) AS c FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND p.position = ?
        """,
        (squad_id, player["position"]),
    ).fetchone()["c"]
    if position_count >= SQUAD_QUOTAS[player["position"]]:
        raise TransferError(f"{player['position']} quota already full")

    conn.execute(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) "
        "VALUES (?, ?, ?, 0, ?)",
        (str(uuid.uuid4()), squad_id, player_id, _now()),
    )
    conn.execute(
        "UPDATE managers SET budget_remaining = budget_remaining - ? WHERE id = ?",
        (player["price"], manager_id),
    )
    conn.commit()


def release_player(conn: sqlite3.Connection, manager_id: str, player_id: str) -> None:
    squad_id = _get_squad_id(conn, manager_id)

    row = conn.execute(
        "SELECT * FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_id),
    ).fetchone()
    if row is None:
        raise TransferError("Player is not in this squad")

    player = conn.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()

    conn.execute("DELETE FROM squad_players WHERE id = ?", (row["id"],))
    conn.execute(
        "UPDATE managers SET budget_remaining = budget_remaining + ? WHERE id = ?",
        (player["price"], manager_id),
    )

    squad = conn.execute(
        "SELECT captain_player_id FROM squads WHERE id = ?", (squad_id,)
    ).fetchone()
    if squad["captain_player_id"] == player_id:
        conn.execute("UPDATE squads SET captain_player_id = NULL WHERE id = ?", (squad_id,))

    conn.commit()
