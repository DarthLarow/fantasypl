import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.lineup import compute_starting_lineup, persist_starting_lineup, promote_if_slot_open
from app.league.models import Player
from app.league.transfers import release_player, sign_player


def _player(id_, position, price):
    return Player(id=id_, name=id_, position=position, club="Test", price=price, skill_rating=70.0)


def _squad():
    # 2 GK, 5 DEF, 5 MID, 3 FWD — matches SQUAD_QUOTAS
    return [
        _player("gk1", "GK", 600), _player("gk2", "GK", 500),
        _player("def1", "DEF", 700), _player("def2", "DEF", 650),
        _player("def3", "DEF", 600), _player("def4", "DEF", 550),
        _player("def5", "DEF", 500),
        _player("mid1", "MID", 900), _player("mid2", "MID", 850),
        _player("mid3", "MID", 800), _player("mid4", "MID", 750),
        _player("mid5", "MID", 700),
        _player("fwd1", "FWD", 1200), _player("fwd2", "FWD", 900),
        _player("fwd3", "FWD", 700),
    ]


def test_unknown_formation_raises():
    with pytest.raises(ValueError):
        compute_starting_lineup(_squad(), "2-2-2")


def test_4_4_2_starts_one_gk_four_def_four_mid_two_fwd():
    lineup = compute_starting_lineup(_squad(), "4-4-2")
    starting = [pid for pid, is_starting in lineup.items() if is_starting]
    assert len(starting) == 11
    assert sum(pid.startswith("gk") for pid in starting) == 1
    assert sum(pid.startswith("def") for pid in starting) == 4
    assert sum(pid.startswith("mid") for pid in starting) == 4
    assert sum(pid.startswith("fwd") for pid in starting) == 2


def test_5_4_1_starts_five_def_and_benches_zero_def():
    lineup = compute_starting_lineup(_squad(), "5-4-1")
    starting_def = [pid for pid, is_starting in lineup.items() if is_starting and pid.startswith("def")]
    assert len(starting_def) == 5


def test_higher_priced_players_preferred_within_position():
    lineup = compute_starting_lineup(_squad(), "4-4-2")
    # 4-4-2 starts 4 of 5 DEF — the single cheapest (def5, price 500) must be benched
    assert lineup["def5"] is False


def test_every_squad_member_has_an_entry():
    lineup = compute_starting_lineup(_squad(), "4-3-3")
    assert set(lineup) == {p.id for p in _squad()}


def test_persist_starting_lineup_updates_db_after_a_transfer(db_conn):
    reset_and_seed(db_conn, rng=random.Random(2))
    # "default" (My Team) starts empty since defect #8 — this test is about
    # persist_starting_lineup's general behavior, so exercise it against a
    # bot manager, which is still auto-drafted with a full squad.
    manager_id = db_conn.execute("SELECT id FROM managers WHERE is_bot = 1 LIMIT 1").fetchone()["id"]
    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]

    owned = db_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 1 LIMIT 1",
        (squad_id,),
    ).fetchone()["player_id"]
    owned_position = db_conn.execute(
        "SELECT position FROM players WHERE id = ?", (owned,)
    ).fetchone()["position"]
    free_agent = db_conn.execute(
        "SELECT id FROM players WHERE position = ? AND id NOT IN "
        "(SELECT player_id FROM squad_players) LIMIT 1",
        (owned_position,),
    ).fetchone()["id"]

    release_player(db_conn, manager_id, owned)
    sign_player(db_conn, manager_id, free_agent)
    persist_starting_lineup(db_conn, manager_id)

    starting_count = db_conn.execute(
        "SELECT COUNT(*) AS c FROM squad_players WHERE squad_id = ? AND is_starting = 1",
        (squad_id,),
    ).fetchone()["c"]
    assert starting_count == 11


def test_promote_if_slot_open_starts_a_new_signee_when_no_one_of_that_position_is_starting(db_conn):
    reset_and_seed(db_conn, rng=random.Random(2))
    manager_id = db_conn.execute("SELECT id FROM managers WHERE is_bot = 1 LIMIT 1").fetchone()["id"]
    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]

    # Release every GK the bot owns, deliberately bypassing
    # persist_starting_lineup/rotate, so the starting GK slot is genuinely
    # empty (0 starting GKs) before signing a replacement.
    gk_ids = [
        r["player_id"] for r in db_conn.execute(
            "SELECT sp.player_id FROM squad_players sp JOIN players p ON p.id = sp.player_id "
            "WHERE sp.squad_id = ? AND p.position = 'GK'",
            (squad_id,),
        ).fetchall()
    ]
    for gk_id in gk_ids:
        release_player(db_conn, manager_id, gk_id)

    free_agent_gk = db_conn.execute(
        "SELECT id FROM players WHERE position = 'GK' AND id NOT IN "
        "(SELECT player_id FROM squad_players) LIMIT 1"
    ).fetchone()["id"]
    sign_player(db_conn, manager_id, free_agent_gk)
    promote_if_slot_open(db_conn, manager_id, free_agent_gk)

    is_starting = db_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, free_agent_gk),
    ).fetchone()["is_starting"]
    assert is_starting == 1


def test_promote_if_slot_open_benches_a_new_signee_without_displacing_the_existing_starter(db_conn):
    reset_and_seed(db_conn, rng=random.Random(2))
    manager_id = db_conn.execute("SELECT id FROM managers WHERE is_bot = 1 LIMIT 1").fetchone()["id"]
    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]

    starting_gk = db_conn.execute(
        "SELECT sp.player_id FROM squad_players sp JOIN players p ON p.id = sp.player_id "
        "WHERE sp.squad_id = ? AND p.position = 'GK' AND sp.is_starting = 1",
        (squad_id,),
    ).fetchone()["player_id"]
    bench_gk = db_conn.execute(
        "SELECT sp.player_id FROM squad_players sp JOIN players p ON p.id = sp.player_id "
        "WHERE sp.squad_id = ? AND p.position = 'GK' AND sp.is_starting = 0",
        (squad_id,),
    ).fetchone()["player_id"]
    release_player(db_conn, manager_id, bench_gk)  # frees quota room, not the starting slot

    # The priciest *affordable* free-agent GK — proves price doesn't matter
    # once the position's starting slots are already full (KNOWN_ISSUES.md #15).
    budget = db_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]
    affordable_free_gk = db_conn.execute(
        "SELECT id FROM players WHERE position = 'GK' AND price <= ? AND id NOT IN "
        "(SELECT player_id FROM squad_players) ORDER BY price DESC LIMIT 1",
        (budget,),
    ).fetchone()["id"]
    sign_player(db_conn, manager_id, affordable_free_gk)
    promote_if_slot_open(db_conn, manager_id, affordable_free_gk)

    new_is_starting = db_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, affordable_free_gk),
    ).fetchone()["is_starting"]
    existing_is_starting = db_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, starting_gk),
    ).fetchone()["is_starting"]
    assert new_is_starting == 0
    assert existing_is_starting == 1
