import random
import uuid

from app.db.init_db import reset_and_seed
from app.llm.context import build_squad_context, build_system_prompt
from tests.helpers import sign_full_squad


def test_build_squad_context_shape(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))
    context = build_squad_context(db_conn, "default")

    assert set(context) == {
        "budget_remaining", "formation", "captain_name", "league_rank",
        "total_points", "roster", "available_players", "last_round_summary",
    }
    assert len(context["roster"]) == 15
    assert sum(1 for p in context["roster"] if p["is_starting"]) == 11
    assert all(p["season_points"] == 0.0 for p in context["roster"])
    assert all(p["recent_form"] == 0.0 for p in context["roster"])
    assert context["league_rank"] in (1, 2, 3, 4)
    assert context["total_points"] == 0.0  # no rounds played yet
    assert len(context["available_players"]) == 90 - 15
    assert context["last_round_summary"] is None  # no round has completed yet


def test_build_squad_context_recent_form_reflects_only_completed_rounds(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))

    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    my_player_id = db_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? LIMIT 1", (squad_id,)
    ).fetchone()["player_id"]

    round_id = str(uuid.uuid4())
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'results', 'now')",
        (round_id,),
    )
    db_conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', 6.0, 23, 'now')",
        (str(uuid.uuid4()), round_id, my_player_id),
    )
    db_conn.commit()

    context = build_squad_context(db_conn, "default")
    mine = next(p for p in context["roster"] if p["name"] == db_conn.execute(
        "SELECT name FROM players WHERE id = ?", (my_player_id,)
    ).fetchone()["name"])
    assert mine["recent_form"] == 6.0
    assert mine["season_points"] == 6.0


def test_build_squad_context_includes_last_round_summary_for_my_own_players(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    sign_full_squad(db_conn, "default", random.Random(1))

    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    my_player_id = db_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? LIMIT 1", (squad_id,)
    ).fetchone()["player_id"]
    my_player_name = db_conn.execute(
        "SELECT name FROM players WHERE id = ?", (my_player_id,)
    ).fetchone()["name"]

    round_id = str(uuid.uuid4())
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'results', 'now')",
        (round_id,),
    )
    db_conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', 6.0, 23, 'now')",
        (str(uuid.uuid4()), round_id, my_player_id),
    )
    db_conn.commit()

    context = build_squad_context(db_conn, "default")

    assert context["last_round_summary"]["round_index"] == 1
    names = [e["player_name"] for e in context["last_round_summary"]["events"]]
    assert my_player_name in names


def test_build_system_prompt_mentions_fantasypl_and_key_context_values(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    context = build_squad_context(db_conn, "default")
    prompt = build_system_prompt(context)

    assert "FantasyPL" in prompt
    assert context["formation"] in prompt
    assert str(context["budget_remaining"]) in prompt or f"{context['budget_remaining']:.2f}" in prompt
