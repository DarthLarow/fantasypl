from app.league.constants import (
    BOT_MANAGERS,
    DEFAULT_FORMATION,
    FORMATIONS,
    POSITIONS,
    SQUAD_QUOTAS,
    STARTING_BUDGET,
)


def test_squad_quotas_sum_to_fifteen():
    assert sum(SQUAD_QUOTAS.values()) == 15
    assert SQUAD_QUOTAS == {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}


def test_starting_budget_is_ten_thousand():
    assert STARTING_BUDGET == 10000.0


def test_formations_have_seven_options_summing_to_ten_outfield():
    assert len(FORMATIONS) == 7
    for name, counts in FORMATIONS.items():
        assert set(counts) == {"DEF", "MID", "FWD"}
        assert sum(counts.values()) == 10, f"{name} does not sum to 10"


def test_default_formation_is_valid():
    assert DEFAULT_FORMATION in FORMATIONS


def test_bot_managers_has_three_named_personas():
    assert len(BOT_MANAGERS) == 3
    personas = {b["persona"] for b in BOT_MANAGERS}
    assert personas == {"richards", "carragher", "henry"}
    names = {b["name"] for b in BOT_MANAGERS}
    assert 'Micah "Big Spender" Richards' in names
    assert 'Jamie "The Analyst" Carragher' in names
    assert 'Thierry "Balanced" Henry' in names


def test_positions_tuple():
    assert POSITIONS == ("GK", "DEF", "MID", "FWD")
