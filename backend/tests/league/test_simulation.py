import random

from app.db.connection import get_connection
from app.db.schema import create_schema
from app.league.simulation import EVENT_POINTS, simulate_round

VALID_EVENT_TYPES = {"goal", "assist", "clean_sheet", "yellow_card", "red_card", "save"}


def _seed_minimal_players(conn):
    """Two clubs, one player per position each, paired for round 1 via a
    fixtures row — enough to exercise pairing, goal/assist/save/card
    generation, and clean-sheet logic without needing the full 90-player pool."""
    rows = []
    for club in ("Club A", "Club B"):
        for position in ("GK", "DEF", "MID", "FWD"):
            rows.append(
                (f"{club}-{position}", f"{club} {position}", position, club, 600.0, 80.0)
            )
    conn.executemany(
        "INSERT INTO players (id, name, position, club, price, skill_rating) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES ('r1', 1, 'live_round', 'now')"
    )
    conn.execute(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES ('f1', 1, 'Club A', 'Club B')"
    )
    conn.commit()


def test_simulate_round_persists_events_matching_return_value(db_conn):
    _seed_minimal_players(db_conn)
    events = simulate_round(db_conn, "r1", random.Random(1))

    db_rows = db_conn.execute("SELECT * FROM round_events WHERE round_id = 'r1'").fetchall()
    assert len(db_rows) == len(events)


def test_simulate_round_event_types_and_points_are_valid(db_conn):
    _seed_minimal_players(db_conn)
    events = simulate_round(db_conn, "r1", random.Random(2))

    assert len(events) > 0
    for event in events:
        assert event["event_type"] in VALID_EVENT_TYPES
        if event["event_type"] in ("goal", "assist"):
            position = event["player_id"].split("-")[1]
            assert event["points"] == EVENT_POINTS[event["event_type"]][position]


def test_events_carry_valid_minutes_for_live_playback(db_conn):
    _seed_minimal_players(db_conn)
    events = simulate_round(db_conn, "r1", random.Random(3))

    assert len(events) > 0
    for event in events:
        assert "minute" in event
        if event["event_type"] == "clean_sheet":
            assert event["minute"] == 90  # a full-time fact, not an in-play moment
        else:
            assert 1 <= event["minute"] <= 90


def test_forward_never_gets_a_zero_point_clean_sheet_event(db_conn):
    _seed_minimal_players(db_conn)
    # Run many seeds — clean sheets are probabilistic, so check across a spread.
    for seed in range(30):
        events = simulate_round(db_conn, "r1", random.Random(seed))
        for event in events:
            if event["event_type"] == "clean_sheet":
                position = event["player_id"].split("-")[1]
                assert position != "FWD"


def test_simulate_round_clean_sheets_align_with_fixture_pairings(db_conn):
    """Four clubs, two independent fixtures for round 1: A-B and C-D. A club's
    clean sheet must be tied to whether its OWN fixture opponent (per the
    fixtures table) scored 0 goals — proving pairing came from fixtures, not
    an internal random shuffle that might have paired, say, A against C instead."""
    rows = []
    for club in ("Club A", "Club B", "Club C", "Club D"):
        for position in ("GK", "DEF", "MID", "FWD"):
            rows.append(
                (f"{club}-{position}", f"{club} {position}", position, club, 600.0, 80.0)
            )
    db_conn.executemany(
        "INSERT INTO players (id, name, position, club, price, skill_rating) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES ('r1', 1, 'live_round', 'now')"
    )
    db_conn.execute(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES ('f1', 1, 'Club A', 'Club B')"
    )
    db_conn.execute(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES ('f2', 1, 'Club C', 'Club D')"
    )
    db_conn.commit()

    fixture_opponent = {
        "Club A": "Club B", "Club B": "Club A",
        "Club C": "Club D", "Club D": "Club C",
    }

    for seed in range(30):
        events = simulate_round(db_conn, "r1", random.Random(seed))
        goals_by_club = {"Club A": 0, "Club B": 0, "Club C": 0, "Club D": 0}
        clean_sheet_clubs = set()
        for event in events:
            club = event["player_id"].rsplit("-", 1)[0]
            if event["event_type"] == "goal":
                goals_by_club[club] += 1
            elif event["event_type"] == "clean_sheet":
                clean_sheet_clubs.add(club)

        for club in clean_sheet_clubs:
            assert goals_by_club[fixture_opponent[club]] == 0


def test_simulate_round_same_seed_same_event_shape(tmp_path):
    conn_a = get_connection(tmp_path / "a.db")
    conn_b = get_connection(tmp_path / "b.db")
    create_schema(conn_a)
    create_schema(conn_b)
    _seed_minimal_players(conn_a)
    _seed_minimal_players(conn_b)

    events_a = simulate_round(conn_a, "r1", random.Random(42))
    events_b = simulate_round(conn_b, "r1", random.Random(42))

    shape_a = [(e["player_id"], e["event_type"], e["points"], e["minute"]) for e in events_a]
    shape_b = [(e["player_id"], e["event_type"], e["points"], e["minute"]) for e in events_b]
    assert shape_a == shape_b

    conn_a.close()
    conn_b.close()


def test_assist_count_per_club_never_exceeds_goal_count(db_conn):
    """An assist can only exist because a goal was scored — a club can never
    log more assists than goals in the same match. Run many seeds since both
    are probabilistic."""
    _seed_minimal_players(db_conn)
    for seed in range(50):
        events = simulate_round(db_conn, "r1", random.Random(seed))
        goals_by_club: dict[str, int] = {}
        assists_by_club: dict[str, int] = {}
        for event in events:
            club = event["player_id"].rsplit("-", 1)[0]
            if event["event_type"] == "goal":
                goals_by_club[club] = goals_by_club.get(club, 0) + 1
            elif event["event_type"] == "assist":
                assists_by_club[club] = assists_by_club.get(club, 0) + 1

        for club, assist_count in assists_by_club.items():
            assert assist_count <= goals_by_club.get(club, 0), (
                f"seed={seed} club={club} had {assist_count} assists but only "
                f"{goals_by_club.get(club, 0)} goals"
            )


def test_assist_shares_a_real_goal_s_minute_and_is_never_self_credited(db_conn):
    _seed_minimal_players(db_conn)
    for seed in range(50):
        events = simulate_round(db_conn, "r1", random.Random(seed))
        goals = [e for e in events if e["event_type"] == "goal"]

        for assist in (e for e in events if e["event_type"] == "assist"):
            club = assist["player_id"].rsplit("-", 1)[0]
            club_goals = [g for g in goals if g["player_id"].rsplit("-", 1)[0] == club]
            same_minute_goals = [g for g in club_goals if g["minute"] == assist["minute"]]
            # The assist must be tied to an actual goal by the same club, at
            # that goal's minute — not an independent event floating free.
            assert same_minute_goals
            # A player never assists their own goal — only checkable when
            # exactly one goal shares this minute (an unambiguous pairing);
            # with two unrelated goals coincidentally landing on the same
            # minute in the same club, the event data alone can't say which
            # one this assist belongs to.
            if len(same_minute_goals) == 1:
                assert same_minute_goals[0]["player_id"] != assist["player_id"]
