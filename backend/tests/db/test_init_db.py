import random

import pytest

import app.db.init_db as init_db_module
from app.db.init_db import reset_and_seed


def test_reset_and_seed_creates_four_managers(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    rows = db_conn.execute("SELECT * FROM managers").fetchall()
    assert len(rows) == 4
    human_rows = [r for r in rows if r["id"] == "default"]
    assert len(human_rows) == 1
    assert human_rows[0]["is_bot"] == 0
    bot_rows = [r for r in rows if r["is_bot"] == 1]
    assert len(bot_rows) == 3
    bot_names = {r["name"] for r in bot_rows}
    assert bot_names == {
        'Micah "Big Spender" Richards',
        'Jamie "The Analyst" Carragher',
        'Thierry "Balanced" Henry',
    }


def test_reset_and_seed_loads_ninety_players(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    count = db_conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
    assert count == 90


def test_reset_and_seed_drafts_fifteen_players_for_bot_managers(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    bot_managers = db_conn.execute("SELECT id FROM managers WHERE is_bot = 1").fetchall()
    assert len(bot_managers) == 3
    for manager in bot_managers:
        squad = db_conn.execute(
            "SELECT * FROM squads WHERE manager_id = ?", (manager["id"],)
        ).fetchone()
        assert squad is not None
        assert squad["formation"] == "4-4-2"
        roster = db_conn.execute(
            "SELECT * FROM squad_players WHERE squad_id = ?", (squad["id"],)
        ).fetchall()
        assert len(roster) == 15
        starting_count = sum(1 for r in roster if r["is_starting"] == 1)
        assert starting_count == 11


def test_reset_and_seed_leaves_the_human_squad_empty(db_conn):
    """Defect #8: only the 3 bots get auto-drafted — My Team starts empty so
    the screen shows placeholders (KNOWN_ISSUES.md #3) for the user to fill
    in themselves via the market, rather than a pre-built squad."""
    reset_and_seed(db_conn, rng=random.Random(1))
    squad = db_conn.execute(
        "SELECT * FROM squads WHERE manager_id = 'default'"
    ).fetchone()
    assert squad is not None
    assert squad["formation"] == "4-4-2"
    assert squad["captain_player_id"] is None
    roster = db_conn.execute(
        "SELECT * FROM squad_players WHERE squad_id = ?", (squad["id"],)
    ).fetchall()
    assert roster == []
    budget = db_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = 'default'"
    ).fetchone()["budget_remaining"]
    assert budget == 10000.0


def test_reset_and_seed_creates_initial_round(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    round_row = db_conn.execute("SELECT * FROM rounds").fetchone()
    assert round_row["round_index"] == 1
    assert round_row["phase"] == "planning"


def test_reset_and_seed_replaces_existing_data_on_every_call(db_conn):
    """The app always starts a fresh season at launch — calling this twice
    must not accumulate duplicates, and the second call's bot manager ids
    must be freshly generated, not left over from the first."""
    reset_and_seed(db_conn, rng=random.Random(1))
    first_bot_ids = {
        r["id"] for r in db_conn.execute("SELECT id FROM managers WHERE is_bot = 1").fetchall()
    }

    reset_and_seed(db_conn, rng=random.Random(2))
    second_bot_ids = {
        r["id"] for r in db_conn.execute("SELECT id FROM managers WHERE is_bot = 1").fetchall()
    }

    manager_count = db_conn.execute("SELECT COUNT(*) AS c FROM managers").fetchone()["c"]
    player_count = db_conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
    round_count = db_conn.execute("SELECT COUNT(*) AS c FROM rounds").fetchone()["c"]
    fixture_count = db_conn.execute("SELECT COUNT(*) AS c FROM fixtures").fetchone()["c"]
    assert manager_count == 4  # not 8 — old rows were wiped, not appended to
    assert player_count == 90
    assert round_count == 1
    assert fixture_count == 15  # not 30 — wiped and rebuilt, not appended to
    assert first_bot_ids != second_bot_ids  # proves a genuine fresh reseed happened


def test_each_manager_squad_is_drafted_from_the_seeded_pool(db_conn):
    """The player pool is not exclusively owned (planning/PLAN.md section 6) —
    squads may legitimately overlap. This only confirms every manager's own
    15 players are drawn from the seeded pool and contain no self-duplicates."""
    reset_and_seed(db_conn, rng=random.Random(3))
    all_player_ids = {
        r["id"] for r in db_conn.execute("SELECT id FROM players").fetchall()
    }
    managers = db_conn.execute("SELECT id FROM managers").fetchall()
    for manager in managers:
        squad_id = db_conn.execute(
            "SELECT id FROM squads WHERE manager_id = ?", (manager["id"],)
        ).fetchone()["id"]
        rows = db_conn.execute(
            "SELECT player_id FROM squad_players WHERE squad_id = ?", (squad_id,)
        ).fetchall()
        player_ids = [r["player_id"] for r in rows]
        assert len(player_ids) == len(set(player_ids))  # no self-duplicates
        assert set(player_ids).issubset(all_player_ids)


def test_reset_and_seed_rolls_back_all_deletes_and_inserts_on_mid_seed_failure(db_conn, monkeypatch):
    """If seeding fails partway through (e.g. a bot's draft_squad call raises),
    the whole delete+reseed must roll back atomically rather than leaving the
    database half-wiped. Regression test for the fix that removed the
    intermediate conn.commit() between the delete loop and the seeding steps
    (see task-7 code review)."""
    reset_and_seed(db_conn, rng=random.Random(1))

    def counts():
        return {
            table: db_conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
            for table in ("managers", "players", "squads", "squad_players", "fixtures", "rounds")
        }

    before = counts()
    assert before["managers"] == 4
    assert before["players"] == 90

    original_draft_squad = init_db_module.draft_squad
    call_count = {"n": 0}

    def flaky_draft_squad(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("simulated mid-seed failure")
        return original_draft_squad(*args, **kwargs)

    monkeypatch.setattr(init_db_module, "draft_squad", flaky_draft_squad)

    with pytest.raises(RuntimeError, match="simulated mid-seed failure"):
        reset_and_seed(db_conn, rng=random.Random(2))

    assert counts() == before


def test_reset_and_seed_creates_a_full_round_robin_fixture_schedule(db_conn):
    reset_and_seed(db_conn, rng=random.Random(4))
    fixture_rows = db_conn.execute(
        "SELECT round_index, club_a, club_b FROM fixtures"
    ).fetchall()
    assert len(fixture_rows) == 15  # 6 clubs choose 2

    round_indices = {r["round_index"] for r in fixture_rows}
    assert round_indices == {1, 2, 3, 4, 5}

    clubs = {
        r["club"] for r in db_conn.execute("SELECT DISTINCT club FROM players").fetchall()
    }
    all_pairs = {frozenset((r["club_a"], r["club_b"])) for r in fixture_rows}
    assert len(all_pairs) == 15  # every pair of the 6 clubs meets exactly once
    for pair in all_pairs:
        assert pair.issubset(clubs)
