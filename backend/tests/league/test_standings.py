import uuid

from app.league.standings import compute_round_standings


def _insert_manager(conn, manager_id, name="Test Manager"):
    conn.execute(
        "INSERT INTO managers (id, name, is_bot, budget_remaining, created_at) "
        "VALUES (?, ?, 0, 10000.0, 'now')",
        (manager_id, name),
    )


def _insert_player(conn, player_id, position="MID"):
    conn.execute(
        "INSERT INTO players (id, name, position, club, price, skill_rating) "
        "VALUES (?, ?, ?, 'Club', 600.0, 80.0)",
        (player_id, player_id, position),
    )


def _insert_squad(conn, squad_id, manager_id, captain_id=None):
    conn.execute(
        "INSERT INTO squads (id, manager_id, formation, captain_player_id, updated_at) "
        "VALUES (?, ?, '4-4-2', ?, 'now')",
        (squad_id, manager_id, captain_id),
    )


def _insert_squad_player(conn, squad_id, player_id, is_starting):
    conn.execute(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) "
        "VALUES (?, ?, ?, ?, 'now')",
        (str(uuid.uuid4()), squad_id, player_id, int(is_starting)),
    )


def _insert_round(conn, round_id, index=1, phase="live_round"):
    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, ?, 'now')",
        (round_id, index, phase),
    )


def _insert_event(conn, round_id, player_id, points):
    conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', ?, 1, 'now')",
        (str(uuid.uuid4()), round_id, player_id, points),
    )


def test_round_points_only_counts_starters(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_player(db_conn, "starter")
    _insert_player(db_conn, "benched")
    _insert_squad(db_conn, "s1", "m1")
    _insert_squad_player(db_conn, "s1", "starter", is_starting=True)
    _insert_squad_player(db_conn, "s1", "benched", is_starting=False)
    _insert_round(db_conn, "r1")
    _insert_event(db_conn, "r1", "starter", 5.0)
    _insert_event(db_conn, "r1", "benched", 10.0)
    db_conn.commit()

    compute_round_standings(db_conn, "r1")

    row = db_conn.execute(
        "SELECT * FROM standings WHERE round_id = 'r1' AND manager_id = 'm1'"
    ).fetchone()
    assert row["round_points"] == 5.0
    assert row["total_points"] == 5.0


def test_captain_points_are_doubled(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_player(db_conn, "captain")
    _insert_squad(db_conn, "s1", "m1", captain_id="captain")
    _insert_squad_player(db_conn, "s1", "captain", is_starting=True)
    _insert_round(db_conn, "r1")
    _insert_event(db_conn, "r1", "captain", 6.0)
    db_conn.commit()

    compute_round_standings(db_conn, "r1")

    row = db_conn.execute(
        "SELECT * FROM standings WHERE round_id = 'r1' AND manager_id = 'm1'"
    ).fetchone()
    assert row["round_points"] == 12.0


def test_total_points_accumulates_across_rounds(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_player(db_conn, "p1")
    _insert_squad(db_conn, "s1", "m1")
    _insert_squad_player(db_conn, "s1", "p1", is_starting=True)

    _insert_round(db_conn, "r1", index=1)
    _insert_event(db_conn, "r1", "p1", 4.0)
    db_conn.commit()
    compute_round_standings(db_conn, "r1")

    _insert_round(db_conn, "r2", index=2)
    _insert_event(db_conn, "r2", "p1", 7.0)
    db_conn.commit()
    compute_round_standings(db_conn, "r2")

    row = db_conn.execute(
        "SELECT * FROM standings WHERE round_id = 'r2' AND manager_id = 'm1'"
    ).fetchone()
    assert row["round_points"] == 7.0
    assert row["total_points"] == 11.0


def test_standings_created_for_every_manager(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_manager(db_conn, "m2", name="Second Manager")
    _insert_player(db_conn, "p1")
    _insert_squad(db_conn, "s1", "m1")
    _insert_squad(db_conn, "s2", "m2")
    _insert_squad_player(db_conn, "s1", "p1", is_starting=True)
    _insert_round(db_conn, "r1")
    _insert_event(db_conn, "r1", "p1", 3.0)
    db_conn.commit()

    compute_round_standings(db_conn, "r1")

    rows = db_conn.execute("SELECT manager_id FROM standings WHERE round_id = 'r1'").fetchall()
    manager_ids = {r["manager_id"] for r in rows}
    assert manager_ids == {"m1", "m2"}
