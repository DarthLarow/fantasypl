from app.league.constants import POSITIONS
from app.league.seed_players import build_player_pool


def test_pool_has_ninety_players():
    pool = build_player_pool()
    assert len(pool) == 90


def test_pool_composition_matches_six_clubs_of_full_quotas():
    pool = build_player_pool()
    counts = {position: 0 for position in POSITIONS}
    for player in pool:
        counts[player.position] += 1
    assert counts == {"GK": 12, "DEF": 30, "MID": 30, "FWD": 18}


def test_pool_covers_six_distinct_clubs():
    pool = build_player_pool()
    clubs = {player.club for player in pool}
    assert len(clubs) == 6


def test_all_player_ids_are_unique():
    pool = build_player_pool()
    ids = [player.id for player in pool]
    assert len(ids) == len(set(ids))


def test_all_prices_and_skill_ratings_are_positive():
    pool = build_player_pool()
    assert all(player.price > 0 for player in pool)
    assert all(player.skill_rating > 0 for player in pool)


def test_pool_is_deterministic_across_calls():
    first = {p.id for p in build_player_pool()}
    second = {p.id for p in build_player_pool()}
    assert first == second
