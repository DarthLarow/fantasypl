import random

import pytest

from app.league.constants import POSITIONS, SQUAD_QUOTAS, STARTING_BUDGET
from app.league.draft import RANK_KEYS, draft_squad
from app.league.models import Player
from app.league.seed_players import build_player_pool


def test_rank_keys_has_three_personas():
    assert set(RANK_KEYS) == {"richards", "carragher", "henry"}


def test_richards_rank_key_orders_by_price():
    cheap = Player("a", "Cheap", "FWD", "Club", 500.0, 60.0)
    pricey = Player("b", "Pricey", "FWD", "Club", 1000.0, 60.0)
    assert RANK_KEYS["richards"](pricey) > RANK_KEYS["richards"](cheap)


def test_carragher_rank_key_orders_by_skill_rating():
    weak = Player("a", "Weak", "FWD", "Club", 1000.0, 60.0)
    strong = Player("b", "Strong", "FWD", "Club", 500.0, 90.0)
    assert RANK_KEYS["carragher"](strong) > RANK_KEYS["carragher"](weak)


def test_henry_rank_key_orders_by_value_ratio():
    poor_value = Player("a", "PoorValue", "FWD", "Club", 1000.0, 60.0)
    good_value = Player("b", "GoodValue", "FWD", "Club", 500.0, 60.0)
    assert RANK_KEYS["henry"](good_value) > RANK_KEYS["henry"](poor_value)


def test_draft_squad_respects_quotas_and_budget():
    pool = build_player_pool()
    rng = random.Random(42)
    squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["henry"], top_n=3, rng=rng)

    assert len(squad) == 15
    counts = {position: 0 for position in POSITIONS}
    for player in squad:
        counts[player.position] += 1
    assert counts == SQUAD_QUOTAS

    total_spent = sum(player.price for player in squad)
    assert total_spent <= STARTING_BUDGET

    ids = [player.id for player in squad]
    assert len(ids) == len(set(ids))  # no duplicates


def test_draft_squad_is_deterministic_given_same_seed():
    pool = build_player_pool()
    squad_a = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["richards"], top_n=3, rng=random.Random(7))
    squad_b = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["richards"], top_n=3, rng=random.Random(7))
    assert [p.id for p in squad_a] == [p.id for p in squad_b]


def test_four_independent_drafts_from_the_full_pool_all_succeed():
    """Simulates seeding: 3 bots + human each draft independently from the
    same full, untouched pool — the pool is not exclusively owned, so
    managers' squads may legitimately overlap (see planning/PLAN.md section 6:
    "The pool is not exclusively owned")."""
    pool = build_player_pool()
    rng = random.Random(0)
    for rank_key_name in ["richards", "carragher", "henry", "henry"]:
        squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS[rank_key_name], top_n=3, rng=rng)
        assert len(squad) == 15


def test_draft_squad_raises_when_pool_too_small():
    tiny_pool = [Player("a", "OnlyGK", "GK", "Club", 500.0, 70.0)]
    with pytest.raises(ValueError):
        draft_squad(tiny_pool, STARTING_BUDGET, RANK_KEYS["henry"], top_n=3, rng=random.Random(0))
