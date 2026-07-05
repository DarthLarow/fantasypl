import sqlite3

from .constants import FORMATIONS
from .models import Player


def compute_starting_lineup(squad: list[Player], formation: str) -> dict[str, bool]:
    if formation not in FORMATIONS:
        raise ValueError(f"Unknown formation: {formation}")

    required = {"GK": 1, **FORMATIONS[formation]}
    starting: dict[str, bool] = {}

    for position, count in required.items():
        position_players = sorted(
            (p for p in squad if p.position == position),
            key=lambda p: (-p.price, p.id),
        )
        for index, player in enumerate(position_players):
            starting[player.id] = index < count

    return starting


def persist_starting_lineup(conn: sqlite3.Connection, manager_id: str) -> None:
    squad_row = conn.execute(
        "SELECT id, formation FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()
    squad_id = squad_row["id"]

    roster_rows = conn.execute(
        """
        SELECT p.id, p.name, p.position, p.club, p.price, p.skill_rating
        FROM squad_players sp JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ?
        """,
        (squad_id,),
    ).fetchall()
    squad = [
        Player(row["id"], row["name"], row["position"], row["club"], row["price"], row["skill_rating"])
        for row in roster_rows
    ]

    lineup = compute_starting_lineup(squad, squad_row["formation"])
    conn.executemany(
        "UPDATE squad_players SET is_starting = ? WHERE squad_id = ? AND player_id = ?",
        [(int(is_starting), squad_id, player_id) for player_id, is_starting in lineup.items()],
    )
    conn.commit()


def promote_if_slot_open(conn: sqlite3.Connection, manager_id: str, player_id: str) -> None:
    """Starts a freshly-signed player only if their position still has a
    genuinely empty starting slot in the current formation — unlike
    persist_starting_lineup, this never bumps an existing starter, no matter
    their relative price/rating (see docs/KNOWN_ISSUES.md #15)."""
    squad_row = conn.execute(
        "SELECT id, formation FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()
    squad_id = squad_row["id"]
    position = conn.execute(
        "SELECT position FROM players WHERE id = ?", (player_id,)
    ).fetchone()["position"]
    required = {"GK": 1, **FORMATIONS[squad_row["formation"]]}[position]
    starting_count = conn.execute(
        """
        SELECT COUNT(*) AS c FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND p.position = ? AND sp.is_starting = 1
        """,
        (squad_id, position),
    ).fetchone()["c"]
    if starting_count < required:
        conn.execute(
            "UPDATE squad_players SET is_starting = 1 WHERE squad_id = ? AND player_id = ?",
            (squad_id, player_id),
        )
        conn.commit()
