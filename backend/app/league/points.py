import sqlite3


def compute_season_points(conn: sqlite3.Connection) -> dict[str, float]:
    rows = conn.execute(
        "SELECT player_id, SUM(points) AS total FROM round_events GROUP BY player_id"
    ).fetchall()
    return {row["player_id"]: row["total"] for row in rows}


def compute_recent_form(conn: sqlite3.Connection, num_rounds: int = 3) -> dict[str, float]:
    """Sum of each player's points across the most recent `num_rounds`
    *completed* rounds (phase == 'results'). A round still in progress
    (phase == 'planning'/'live_round') is never included, even if it has
    events recorded so far. Players with no events in that window are
    simply absent from the returned dict."""
    max_row = conn.execute(
        "SELECT MAX(round_index) AS max_index FROM rounds WHERE phase = 'results'"
    ).fetchone()
    if max_row["max_index"] is None:
        return {}

    threshold = max_row["max_index"] - num_rounds
    rows = conn.execute(
        """
        SELECT re.player_id, SUM(re.points) AS total
        FROM round_events re
        JOIN rounds r ON r.id = re.round_id
        WHERE r.phase = 'results' AND r.round_index > ?
        GROUP BY re.player_id
        """,
        (threshold,),
    ).fetchall()
    return {row["player_id"]: row["total"] for row in rows}
