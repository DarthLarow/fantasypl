import uuid

from app.league.points import compute_recent_form, compute_season_points


def _insert_round(conn, round_id, round_index, phase="results"):
    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, ?, 'now')",
        (round_id, round_index, phase),
    )


def _insert_player_if_missing(conn, player_id):
    conn.execute(
        "INSERT OR IGNORE INTO players (id, name, position, club, price, skill_rating) "
        "VALUES (?, ?, 'MID', 'Club', 600.0, 80.0)",
        (player_id, player_id),
    )


def _insert_event(conn, round_id, player_id, points):
    # round_events.player_id has a FK to players(id) — the player row must
    # exist first (this fixture data doesn't care about a specific player's
    # attributes, just that the FK is satisfied).
    _insert_player_if_missing(conn, player_id)
    conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', ?, 1, 'now')",
        (str(uuid.uuid4()), round_id, player_id, points),
    )


def test_compute_season_points_sums_across_multiple_events(db_conn):
    _insert_round(db_conn, "r1", 1)
    _insert_event(db_conn, "r1", "p1", 6.0)
    _insert_event(db_conn, "r1", "p1", 3.0)
    _insert_event(db_conn, "r1", "p2", 4.0)
    db_conn.commit()

    points = compute_season_points(db_conn)

    assert points["p1"] == 9.0
    assert points["p2"] == 4.0


def test_compute_season_points_empty_before_any_events(db_conn):
    assert compute_season_points(db_conn) == {}


def test_compute_recent_form_only_includes_last_n_completed_rounds(db_conn):
    for i in range(1, 6):
        _insert_round(db_conn, f"r{i}", i)
    _insert_event(db_conn, "r1", "p1", 100.0)  # too old for a 3-round window
    _insert_event(db_conn, "r3", "p1", 5.0)
    _insert_event(db_conn, "r4", "p1", 6.0)
    _insert_event(db_conn, "r5", "p1", 7.0)
    db_conn.commit()

    form = compute_recent_form(db_conn, num_rounds=3)

    assert form["p1"] == 18.0  # only rounds 3, 4, 5


def test_compute_recent_form_empty_before_any_completed_round(db_conn):
    assert compute_recent_form(db_conn) == {}


def test_compute_recent_form_includes_everything_when_fewer_rounds_than_window(db_conn):
    _insert_round(db_conn, "r1", 1)
    _insert_round(db_conn, "r2", 2)
    _insert_event(db_conn, "r1", "p1", 4.0)
    _insert_event(db_conn, "r2", "p1", 5.0)
    db_conn.commit()

    form = compute_recent_form(db_conn, num_rounds=5)

    assert form["p1"] == 9.0


def test_compute_recent_form_excludes_a_round_still_in_progress(db_conn):
    _insert_round(db_conn, "r1", 1, phase="results")
    _insert_round(db_conn, "r2", 2, phase="live_round")  # not finalized yet
    _insert_event(db_conn, "r1", "p1", 4.0)
    _insert_event(db_conn, "r2", "p1", 100.0)
    db_conn.commit()

    form = compute_recent_form(db_conn, num_rounds=3)

    assert form["p1"] == 4.0
