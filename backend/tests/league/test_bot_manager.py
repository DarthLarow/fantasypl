import random

from app.db.init_db import reset_and_seed
from app.league.bot_manager import run_bot_planning
from app.league.constants import BOT_MANAGERS, SQUAD_QUOTAS


def _bot_manager_ids(conn):
    names = [b["name"] for b in BOT_MANAGERS]
    rows = conn.execute(
        f"SELECT id FROM managers WHERE name IN ({','.join('?' for _ in names)})", names
    ).fetchall()
    return [r["id"] for r in rows]


def test_run_bot_planning_keeps_squads_valid(db_conn):
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(9))

    for manager_id in _bot_manager_ids(db_conn):
        squad_id = db_conn.execute(
            "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()["id"]
        roster = db_conn.execute(
            "SELECT p.position FROM squad_players sp JOIN players p ON p.id = sp.player_id "
            "WHERE sp.squad_id = ?",
            (squad_id,),
        ).fetchall()
        counts = {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0}
        for row in roster:
            counts[row["position"]] += 1
        assert counts == SQUAD_QUOTAS


def test_run_bot_planning_keeps_budget_non_negative(db_conn):
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(11))

    for manager_id in _bot_manager_ids(db_conn):
        budget = db_conn.execute(
            "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
        ).fetchone()["budget_remaining"]
        assert budget >= 0


def test_run_bot_planning_sets_a_captain_among_starters(db_conn):
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(13))

    for manager_id in _bot_manager_ids(db_conn):
        squad = db_conn.execute(
            "SELECT id, captain_player_id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()
        assert squad["captain_player_id"] is not None
        starter = db_conn.execute(
            "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
            (squad["id"], squad["captain_player_id"]),
        ).fetchone()
        assert starter["is_starting"] == 1


def test_run_bot_planning_transfers_never_duplicate_within_one_bots_own_squad(db_conn):
    """The player pool is not exclusively owned (planning/PLAN.md section 6) —
    two different bots may legitimately hold the same player. This only
    checks that a single bot's own 15-player squad has no self-duplicates
    after its transfers."""
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(17))

    for manager_id in _bot_manager_ids(db_conn):
        squad_id = db_conn.execute(
            "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()["id"]
        rows = db_conn.execute(
            "SELECT player_id FROM squad_players WHERE squad_id = ?", (squad_id,)
        ).fetchall()
        player_ids = [r["player_id"] for r in rows]
        assert len(player_ids) == len(set(player_ids))
        assert len(player_ids) == 15


def test_live_rank_keys_switch_from_skill_rating_to_season_points(db_conn):
    """planning/PLAN.md section 6: Carragher/Henry rank by skill_rating before
    any round has been played, then by real season points once it has."""
    import uuid

    from app.league.bot_manager import _live_rank_keys
    from app.league.models import Player

    reset_and_seed(db_conn, rng=random.Random(5))

    row = db_conn.execute("SELECT id, price, skill_rating FROM players LIMIT 1").fetchone()
    player = Player(row["id"], "Test", "MID", "Club", row["price"], row["skill_rating"])

    before = _live_rank_keys(db_conn)
    assert before["carragher"](player) == row["skill_rating"]

    round_id = str(uuid.uuid4())
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'live_round', 'now')",
        (round_id,),
    )
    db_conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', 42.0, 1, 'now')",
        (str(uuid.uuid4()), round_id, row["id"]),
    )
    db_conn.commit()

    after = _live_rank_keys(db_conn)
    assert after["carragher"](player) == 42.0
    assert after["henry"](player) == 42.0 / row["price"]
    assert after["richards"](player) == row["price"]  # unaffected by points history
