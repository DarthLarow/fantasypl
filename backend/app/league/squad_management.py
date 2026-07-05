import sqlite3

from .constants import FORMATIONS
from .lineup import persist_starting_lineup


class SquadManagementError(Exception):
    pass


def _squad_id(conn: sqlite3.Connection, manager_id: str) -> str:
    row = conn.execute("SELECT id FROM squads WHERE manager_id = ?", (manager_id,)).fetchone()
    if row is None:
        raise SquadManagementError(f"No squad for manager {manager_id}")
    return row["id"]


def set_captain(conn: sqlite3.Connection, manager_id: str, player_id: str) -> None:
    squad_id = _squad_id(conn, manager_id)
    row = conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_id),
    ).fetchone()
    if row is None or row["is_starting"] != 1:
        raise SquadManagementError("Player is not a starter in this squad")
    conn.execute("UPDATE squads SET captain_player_id = ? WHERE id = ?", (player_id, squad_id))
    conn.commit()


def set_formation(conn: sqlite3.Connection, manager_id: str, formation: str) -> None:
    if formation not in FORMATIONS:
        raise SquadManagementError(f"Unknown formation: {formation}")
    conn.execute(
        "UPDATE squads SET formation = ? WHERE manager_id = ?", (formation, manager_id)
    )
    conn.commit()
    persist_starting_lineup(conn, manager_id)


def rotate(conn: sqlite3.Connection, manager_id: str, player_in_id: str, player_out_id: str) -> None:
    squad_id = _squad_id(conn, manager_id)

    row_in = conn.execute(
        "SELECT id, is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_in_id),
    ).fetchone()
    row_out = conn.execute(
        "SELECT id, is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_out_id),
    ).fetchone()
    if row_in is None or row_out is None:
        raise SquadManagementError("Both players must be in this squad")
    if row_in["is_starting"] == 1:
        raise SquadManagementError("player_in is already starting")
    if row_out["is_starting"] == 0:
        raise SquadManagementError("player_out is not starting")

    position_in = conn.execute(
        "SELECT position FROM players WHERE id = ?", (player_in_id,)
    ).fetchone()["position"]
    position_out = conn.execute(
        "SELECT position FROM players WHERE id = ?", (player_out_id,)
    ).fetchone()["position"]
    if position_in != position_out:
        raise SquadManagementError("player_in and player_out must be the same position")

    conn.execute("UPDATE squad_players SET is_starting = 1 WHERE id = ?", (row_in["id"],))
    conn.execute("UPDATE squad_players SET is_starting = 0 WHERE id = ?", (row_out["id"],))
    conn.commit()
