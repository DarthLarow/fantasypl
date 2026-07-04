import pytest

from app.league.lineup import compute_starting_lineup
from app.league.models import Player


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
