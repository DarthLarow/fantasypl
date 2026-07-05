import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.round_lifecycle import (
    IncompleteSquad,
    NoCaptainSet,
    SeasonComplete,
    advance_round,
    get_current_round,
    is_season_complete,
    total_rounds,
)
from tests.helpers import sign_full_squad


def test_get_current_round_starts_at_planning(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    current = get_current_round(db_conn)
    assert current["round_index"] == 1
    assert current["phase"] == "planning"


def test_advance_from_planning_moves_to_live_round_with_events(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    result = advance_round(db_conn, rng=random.Random(2))

    assert result["phase"] == "live_round"
    assert result["round_index"] == 1
    assert len(result["events"]) > 0

    stored_events = db_conn.execute(
        "SELECT COUNT(*) AS c FROM round_events WHERE round_id = "
        "(SELECT id FROM rounds WHERE round_index = 1)"
    ).fetchone()["c"]
    assert stored_events == len(result["events"])


def test_advance_from_live_round_moves_to_results_with_standings(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    advance_round(db_conn, rng=random.Random(2))
    result = advance_round(db_conn, rng=random.Random(3))

    assert result["phase"] == "results"
    assert result["events"] == []

    standings_count = db_conn.execute(
        "SELECT COUNT(*) AS c FROM standings WHERE round_id = "
        "(SELECT id FROM rounds WHERE round_index = 1)"
    ).fetchone()["c"]
    assert standings_count == 4  # 1 human + 3 bots


def test_advance_from_results_starts_a_new_round_and_keeps_history(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    advance_round(db_conn, rng=random.Random(2))
    advance_round(db_conn, rng=random.Random(3))
    result = advance_round(db_conn, rng=random.Random(4))

    assert result["phase"] == "planning"
    assert result["round_index"] == 2

    all_rounds = db_conn.execute("SELECT round_index, phase FROM rounds ORDER BY round_index").fetchall()
    assert len(all_rounds) == 2
    assert all_rounds[0]["round_index"] == 1
    assert all_rounds[0]["phase"] == "results"
    assert all_rounds[1]["round_index"] == 2
    assert all_rounds[1]["phase"] == "planning"


def test_two_full_rounds_accumulate_total_points(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    for _ in range(3):
        advance_round(db_conn, rng=random.Random(1))  # planning -> live_round -> results -> planning

    advance_round(db_conn, rng=random.Random(1))  # planning -> live_round (round 2)
    advance_round(db_conn, rng=random.Random(1))  # live_round -> results (round 2)

    round_2_id = db_conn.execute(
        "SELECT id FROM rounds WHERE round_index = 2"
    ).fetchone()["id"]
    row = db_conn.execute(
        "SELECT total_points FROM standings WHERE round_id = ? AND manager_id = 'default'",
        (round_2_id,),
    ).fetchone()
    assert row is not None
    # total_points across 2 rounds should be a running sum, not just round 2's own points
    round_1_id = db_conn.execute(
        "SELECT id FROM rounds WHERE round_index = 1"
    ).fetchone()["id"]
    round_1_row = db_conn.execute(
        "SELECT total_points, round_points FROM standings WHERE round_id = ? AND manager_id = 'default'",
        (round_1_id,),
    ).fetchone()
    round_2_row = db_conn.execute(
        "SELECT total_points, round_points FROM standings WHERE round_id = ? AND manager_id = 'default'",
        (round_2_id,),
    ).fetchone()
    assert round_2_row["total_points"] == round_1_row["total_points"] + round_2_row["round_points"]


def test_total_rounds_is_one_round_robin_leg_for_the_seeded_pool(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    assert total_rounds(db_conn) == 5  # 6 clubs => one round-robin leg is 5 rounds


def test_is_season_complete_false_until_the_final_scheduled_round_finishes(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    total = total_rounds(db_conn)

    assert is_season_complete(db_conn) is False

    for round_number in range(total):
        advance_round(db_conn, rng=random.Random(round_number))  # planning -> live_round
        advance_round(db_conn, rng=random.Random(round_number))  # live_round -> results
        is_last_round = round_number == total - 1
        assert is_season_complete(db_conn) is is_last_round
        if not is_last_round:
            advance_round(db_conn, rng=random.Random(round_number))  # results -> next planning


def test_advance_round_raises_season_complete_after_the_final_round(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    total = total_rounds(db_conn)

    for round_number in range(total):
        advance_round(db_conn, rng=random.Random(round_number))
        advance_round(db_conn, rng=random.Random(round_number))
        if round_number < total - 1:
            advance_round(db_conn, rng=random.Random(round_number))

    with pytest.raises(SeasonComplete):
        advance_round(db_conn, rng=random.Random(99))

    # The attempted advance must not have mutated anything — still the last round, still "results".
    final = get_current_round(db_conn)
    assert final["round_index"] == total
    assert final["phase"] == "results"


def test_advance_round_rejects_planning_to_live_round_with_an_incomplete_squad(db_conn):
    from app.league.transfers import release_player

    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))

    player_id = db_conn.execute(
        "SELECT sp.player_id FROM squad_players sp "
        "JOIN squads s ON s.id = sp.squad_id WHERE s.manager_id = 'default' LIMIT 1"
    ).fetchone()["player_id"]
    release_player(db_conn, "default", player_id)

    with pytest.raises(IncompleteSquad):
        advance_round(db_conn, rng=random.Random(2))

    # The attempted advance must not have mutated anything — still planning.
    current = get_current_round(db_conn)
    assert current["phase"] == "planning"


def test_advance_round_rejects_planning_to_live_round_with_a_freshly_seeded_empty_human_squad(db_conn):
    """Defect #8: My Team starts empty on a fresh season — this is just the
    natural, most extreme case of the incomplete-squad guard above."""
    reset_and_seed(db_conn, rng=random.Random(1))

    with pytest.raises(IncompleteSquad):
        advance_round(db_conn, rng=random.Random(2))


def test_advance_round_rejects_planning_to_live_round_without_a_captain_selected(db_conn):
    """#28: a full 15-player squad with no captain could still start a round,
    silently losing the captain-doubling bonus with no warning."""
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    db_conn.execute("UPDATE squads SET captain_player_id = NULL WHERE manager_id = 'default'")
    db_conn.commit()

    with pytest.raises(NoCaptainSet):
        advance_round(db_conn, rng=random.Random(2))

    # The attempted advance must not have mutated anything — still planning.
    current = get_current_round(db_conn)
    assert current["phase"] == "planning"


def test_advance_round_succeeds_once_the_incomplete_squad_is_topped_back_up(db_conn):
    from app.league.transfers import release_player, sign_player

    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))

    row = db_conn.execute(
        "SELECT sp.player_id, p.position FROM squad_players sp "
        "JOIN squads s ON s.id = sp.squad_id "
        "JOIN players p ON p.id = sp.player_id "
        "WHERE s.manager_id = 'default' LIMIT 1"
    ).fetchone()
    released_id, position = row["player_id"], row["position"]
    release_player(db_conn, "default", released_id)


    replacement_id = db_conn.execute(
        "SELECT p.id FROM players p WHERE p.position = ? AND p.id NOT IN "
        "(SELECT player_id FROM squad_players) LIMIT 1",
        (position,),
    ).fetchone()["id"]
    sign_player(db_conn, "default", replacement_id)

    result = advance_round(db_conn, rng=random.Random(2))
    assert result["phase"] == "live_round"
