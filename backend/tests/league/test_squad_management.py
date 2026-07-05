import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.squad_management import SquadManagementError, set_captain, set_formation


@pytest.fixture
def seeded_conn(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    return db_conn


def _bot_manager_id(conn):
    # "default" (My Team) starts empty since defect #8 — these tests exercise
    # squad_management's general behavior, so run them against a bot manager,
    # which is still auto-drafted with a full squad.
    return conn.execute("SELECT id FROM managers WHERE is_bot = 1 LIMIT 1").fetchone()["id"]


def test_set_captain_to_a_starter_succeeds(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    starter_id = seeded_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 1 LIMIT 1",
        (squad_id,),
    ).fetchone()["player_id"]

    set_captain(seeded_conn, manager_id, starter_id)

    captain = seeded_conn.execute(
        "SELECT captain_player_id FROM squads WHERE id = ?", (squad_id,)
    ).fetchone()["captain_player_id"]
    assert captain == starter_id


def test_set_captain_to_a_benched_player_raises(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    benched_id = seeded_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 0 LIMIT 1",
        (squad_id,),
    ).fetchone()["player_id"]

    with pytest.raises(SquadManagementError):
        set_captain(seeded_conn, manager_id, benched_id)


def test_set_captain_to_a_player_not_in_squad_raises(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    outside_id = seeded_conn.execute(
        "SELECT id FROM players WHERE id NOT IN "
        "(SELECT player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
        "WHERE s.manager_id = ?)",
        (manager_id,),
    ).fetchone()["id"]

    with pytest.raises(SquadManagementError):
        set_captain(seeded_conn, manager_id, outside_id)


def test_set_formation_updates_starting_split(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    set_formation(seeded_conn, manager_id, "3-4-3")

    squad = seeded_conn.execute(
        "SELECT id, formation FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()
    assert squad["formation"] == "3-4-3"

    starting_def = seeded_conn.execute(
        """
        SELECT COUNT(*) AS c FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1 AND p.position = 'DEF'
        """,
        (squad["id"],),
    ).fetchone()["c"]
    assert starting_def == 3


def test_set_unknown_formation_raises(seeded_conn):
    manager_id = _bot_manager_id(seeded_conn)
    with pytest.raises(SquadManagementError):
        set_formation(seeded_conn, manager_id, "6-6-6")


def test_rotate_swaps_starting_status(seeded_conn):
    from app.league.squad_management import rotate

    manager_id = _bot_manager_id(seeded_conn)
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    starter = seeded_conn.execute(
        """
        SELECT sp.player_id, p.position FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1
        """,
        (squad_id,),
    ).fetchone()
    benched = seeded_conn.execute(
        """
        SELECT sp.player_id FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 0 AND p.position = ?
        """,
        (squad_id, starter["position"]),
    ).fetchone()

    rotate(seeded_conn, manager_id, benched["player_id"], starter["player_id"])

    in_status = seeded_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, benched["player_id"]),
    ).fetchone()["is_starting"]
    out_status = seeded_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, starter["player_id"]),
    ).fetchone()["is_starting"]
    assert in_status == 1
    assert out_status == 0


def test_rotate_different_positions_raises(seeded_conn):
    from app.league.squad_management import rotate

    manager_id = _bot_manager_id(seeded_conn)
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    starter = seeded_conn.execute(
        """
        SELECT sp.player_id, p.position FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1
        """,
        (squad_id,),
    ).fetchone()
    benched_other_position = seeded_conn.execute(
        """
        SELECT sp.player_id FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 0 AND p.position != ?
        """,
        (squad_id, starter["position"]),
    ).fetchone()

    with pytest.raises(SquadManagementError):
        rotate(seeded_conn, manager_id, benched_other_position["player_id"], starter["player_id"])
