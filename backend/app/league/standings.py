import sqlite3
import uuid
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_round_standings(conn: sqlite3.Connection, round_id: str) -> None:
    managers = conn.execute("SELECT id FROM managers").fetchall()

    for manager in managers:
        manager_id = manager["id"]
        squad = conn.execute(
            "SELECT id, captain_player_id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()

        starter_ids = {
            row["player_id"]
            for row in conn.execute(
                "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 1",
                (squad["id"],),
            ).fetchall()
        }

        event_rows = conn.execute(
            "SELECT player_id, points FROM round_events WHERE round_id = ?", (round_id,)
        ).fetchall()

        round_points = 0.0
        for event in event_rows:
            if event["player_id"] not in starter_ids:
                continue
            points = event["points"]
            if event["player_id"] == squad["captain_player_id"]:
                points *= 2
            round_points += points

        previous = conn.execute(
            "SELECT total_points FROM standings WHERE manager_id = ? "
            "ORDER BY recorded_at DESC LIMIT 1",
            (manager_id,),
        ).fetchone()
        total_points = (previous["total_points"] if previous else 0.0) + round_points

        conn.execute(
            "INSERT INTO standings (id, round_id, manager_id, round_points, total_points, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), round_id, manager_id, round_points, total_points, _now()),
        )

    conn.commit()
