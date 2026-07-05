import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.constants import SQUAD_QUOTAS
from app.league.transfers import TransferError, release_player, sign_player


@pytest.fixture
def seeded_conn(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    return db_conn


def _bot_manager_id(conn, exclude=()):
    # "default" (My Team) starts empty since defect #8 — these tests exercise
    # transfers' general behavior, so run them against a bot manager, which
    # is still auto-drafted with a full squad.
    placeholders = ",".join("?" for _ in exclude)
    query = "SELECT id FROM managers WHERE is_bot = 1"
    if exclude:
        query += f" AND id NOT IN ({placeholders})"
    return conn.execute(query + " LIMIT 1", exclude).fetchone()["id"]


def _not_owned_by(conn, manager_id, position=None):
    """A player not currently in manager_id's own squad. The player pool is
    not exclusively owned (planning/PLAN.md section 6) — another manager may
    already hold this same player, and that's fine; only self-ownership
    (already in *this* manager's squad) blocks a sign."""
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    query = (
        "SELECT id, position FROM players WHERE id NOT IN "
        "(SELECT player_id FROM squad_players WHERE squad_id = ?)"
    )
    rows = conn.execute(query, (squad_id,)).fetchall()
    if position:
        rows = [r for r in rows if r["position"] == position]
    return rows[0]["id"]


def _owned_player_id(conn, manager_id):
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    row = conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? LIMIT 1", (squad_id,)
    ).fetchone()
    return row["player_id"]


def test_release_then_sign_swaps_a_player_and_adjusts_budget(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    owned_id = _owned_player_id(seeded_conn, manager_id)
    owned_price = seeded_conn.execute(
        "SELECT price FROM players WHERE id = ?", (owned_id,)
    ).fetchone()["price"]
    budget_before = seeded_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]

    release_player(seeded_conn, manager_id, owned_id)

    budget_after_release = seeded_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]
    assert budget_after_release == budget_before + owned_price

    free_agent_position = seeded_conn.execute(
        "SELECT position FROM players WHERE id = ?", (owned_id,)
    ).fetchone()["position"]
    new_player_id = _not_owned_by(seeded_conn, manager_id, free_agent_position)
    new_player_price = seeded_conn.execute(
        "SELECT price FROM players WHERE id = ?", (new_player_id,)
    ).fetchone()["price"]

    sign_player(seeded_conn, manager_id, new_player_id)

    budget_after_sign = seeded_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]
    assert budget_after_sign == budget_after_release - new_player_price

    roster_ids = {
        r["player_id"]
        for r in seeded_conn.execute(
            "SELECT player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
            "WHERE s.manager_id = ?",
            (manager_id,),
        ).fetchall()
    }
    assert new_player_id in roster_ids
    assert owned_id not in roster_ids
    assert len(roster_ids) == 15


def test_sign_player_already_owned_by_another_manager_succeeds(seeded_conn):
    """The player pool is not exclusively owned — two managers can hold the
    same real player at once. Only self-ownership blocks a sign (the next test)."""
    manager_id = _bot_manager_id(seeded_conn)
    other_manager = _bot_manager_id(seeded_conn, exclude=(manager_id,))
    owned_by_manager = {
        r["player_id"]
        for r in seeded_conn.execute(
            "SELECT sp.player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
            "WHERE s.manager_id = ?",
            (manager_id,),
        ).fetchall()
    }
    manager_position_counts = {
        row["position"]: row["c"]
        for row in seeded_conn.execute(
            """
            SELECT p.position, COUNT(*) AS c FROM squad_players sp
            JOIN squads s ON s.id = sp.squad_id
            JOIN players p ON p.id = sp.player_id
            WHERE s.manager_id = ?
            GROUP BY p.position
            """,
            (manager_id,),
        ).fetchall()
    }
    other_squad_players = seeded_conn.execute(
        """
        SELECT p.id, p.position FROM squad_players sp
        JOIN squads s ON s.id = sp.squad_id
        JOIN players p ON p.id = sp.player_id
        WHERE s.manager_id = ?
        """,
        (other_manager,),
    ).fetchall()

    # Pick a player the other manager owns, that `manager_id` does NOT already
    # own, and whose position isn't already at `manager_id`'s quota — this
    # test is about cross-manager overlap being allowed, not about quota
    # limits (that's covered by test_sign_player_position_quota_full_raises).
    owned_by_other = None
    for row in other_squad_players:
        if row["id"] in owned_by_manager:
            continue
        if manager_position_counts.get(row["position"], 0) >= SQUAD_QUOTAS[row["position"]]:
            continue
        owned_by_other = row["id"]
        break
    if owned_by_other is None:
        pytest.skip("no room in any position manager_id doesn't already share with the other manager")

    sign_player(seeded_conn, manager_id, owned_by_other)

    roster_ids = {
        r["player_id"]
        for r in seeded_conn.execute(
            "SELECT sp.player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
            "WHERE s.manager_id = ?",
            (manager_id,),
        ).fetchall()
    }
    assert owned_by_other in roster_ids


def test_sign_player_already_in_my_own_squad_raises(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    owned_id = _owned_player_id(seeded_conn, manager_id)
    with pytest.raises(TransferError):
        sign_player(seeded_conn, manager_id, owned_id)


def test_sign_player_insufficient_budget_raises(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    seeded_conn.execute("UPDATE managers SET budget_remaining = 0 WHERE id = ?", (manager_id,))
    candidate_id = _not_owned_by(seeded_conn, manager_id)

    with pytest.raises(TransferError):
        sign_player(seeded_conn, manager_id, candidate_id)


def test_sign_player_position_quota_full_raises(seeded_conn):
    # every bot already has its full GK quota (2) from the initial draft.
    manager_id = _bot_manager_id(seeded_conn)
    candidate_gk_id = _not_owned_by(seeded_conn, manager_id, position="GK")

    with pytest.raises(TransferError):
        sign_player(seeded_conn, manager_id, candidate_gk_id)


def test_release_player_not_owned_raises(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    candidate_id = _not_owned_by(seeded_conn, manager_id)
    with pytest.raises(TransferError):
        release_player(seeded_conn, manager_id, candidate_id)


def test_release_captain_clears_captain_field(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    owned_id = _owned_player_id(seeded_conn, manager_id)
    seeded_conn.execute(
        "UPDATE squads SET captain_player_id = ? WHERE id = ?", (owned_id, squad_id)
    )
    seeded_conn.commit()

    release_player(seeded_conn, manager_id, owned_id)

    captain = seeded_conn.execute(
        "SELECT captain_player_id FROM squads WHERE id = ?", (squad_id,)
    ).fetchone()["captain_player_id"]
    assert captain is None
