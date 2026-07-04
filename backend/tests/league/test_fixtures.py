import random

import pytest

from app.league.fixtures import generate_round_robin_schedule

CLUBS = [
    "Arsenal",
    "Manchester City",
    "Liverpool",
    "Manchester United",
    "Chelsea",
    "Tottenham Hotspur",
]


def test_schedule_has_clubs_minus_one_rounds():
    schedule = generate_round_robin_schedule(CLUBS, random.Random(1))
    assert len(schedule) == len(CLUBS) - 1


def test_every_round_uses_every_club_exactly_once():
    schedule = generate_round_robin_schedule(CLUBS, random.Random(2))
    for round_pairings in schedule:
        clubs_in_round = [club for pair in round_pairings for club in pair]
        assert sorted(clubs_in_round) == sorted(CLUBS)


def test_every_pair_meets_exactly_once_across_the_season():
    schedule = generate_round_robin_schedule(CLUBS, random.Random(3))
    all_pairs = [frozenset(pair) for round_pairings in schedule for pair in round_pairings]
    assert len(all_pairs) == 15  # 6 choose 2
    assert len(set(all_pairs)) == 15  # no repeats


def test_odd_number_of_clubs_raises():
    with pytest.raises(ValueError):
        generate_round_robin_schedule(CLUBS[:-1], random.Random(4))


def test_schedule_varies_with_different_rng_seeds():
    schedule_a = generate_round_robin_schedule(CLUBS, random.Random(5))
    schedule_b = generate_round_robin_schedule(CLUBS, random.Random(6))
    assert schedule_a != schedule_b
