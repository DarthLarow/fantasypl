import math
import random
import sqlite3
import uuid
from datetime import datetime, timezone

from .models import Player

EVENT_POINTS = {
    "goal": {"GK": 6, "DEF": 6, "MID": 5, "FWD": 4},
    "assist": {"GK": 3, "DEF": 3, "MID": 3, "FWD": 3},
    "clean_sheet": {"GK": 4, "DEF": 4, "MID": 1, "FWD": 0},
    "yellow_card": {"GK": -1, "DEF": -1, "MID": -1, "FWD": -1},
    "red_card": {"GK": -3, "DEF": -3, "MID": -3, "FWD": -3},
}

GOAL_LAMBDA_BASE = {"GK": 0.01, "DEF": 0.12, "MID": 0.35, "FWD": 0.85}
ASSIST_LAMBDA_BASE = {"GK": 0.005, "DEF": 0.08, "MID": 0.30, "FWD": 0.20}
SAVE_LAMBDA_GK = 3.0
# Fraction of goals that come with an assist at all (real football has
# unassisted goals too — penalties, solo runs, own goals) — assists are
# derived from actual goals below, never rolled independently, so a club
# can never log more assists than goals.
ASSIST_PROBABILITY = 0.75
YELLOW_CARD_PROB = 0.08
RED_CARD_PROB = 0.01
SKILL_NORMALIZER = 80.0


def _poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    threshold = math.exp(-lam)
    count = 0
    product = 1.0
    while True:
        count += 1
        product *= rng.random()
        if product <= threshold:
            return count - 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_event(player: Player, event_type: str, points: float, minute: int) -> dict:
    return {
        "player_id": player.id,
        "player_name": player.name,
        "event_type": event_type,
        "points": points,
        "minute": minute,
        "occurred_at": _now(),
    }


def simulate_round(conn: sqlite3.Connection, round_id: str, rng: random.Random) -> list[dict]:
    round_row = conn.execute(
        "SELECT round_index FROM rounds WHERE id = ?", (round_id,)
    ).fetchone()
    fixture_rows = conn.execute(
        "SELECT club_a, club_b FROM fixtures WHERE round_index = ?",
        (round_row["round_index"],),
    ).fetchall()
    pairings = [(row["club_a"], row["club_b"]) for row in fixture_rows]

    rows = conn.execute("SELECT * FROM players").fetchall()
    players = [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]

    events: list[dict] = []

    for club_a, club_b in pairings:
        goals_by_club = {club_a: 0, club_b: 0}
        club_players = {
            club_a: [p for p in players if p.club == club_a],
            club_b: [p for p in players if p.club == club_b],
        }
        club_goal_events: dict[str, list[dict]] = {club_a: [], club_b: []}

        for club in (club_a, club_b):
            for player in club_players[club]:
                scale = player.skill_rating / SKILL_NORMALIZER

                goals = _poisson(rng, GOAL_LAMBDA_BASE[player.position] * scale)
                for _ in range(goals):
                    goal_event = _make_event(
                        player, "goal", EVENT_POINTS["goal"][player.position], rng.randint(1, 90)
                    )
                    events.append(goal_event)
                    club_goal_events[club].append(goal_event)
                goals_by_club[club] += goals

                if player.position == "GK":
                    saves = _poisson(rng, SAVE_LAMBDA_GK * scale)
                    save_points = (saves // 3) * 1
                    if save_points > 0:
                        events.append(_make_event(player, "save", save_points, rng.randint(1, 90)))

                if rng.random() < YELLOW_CARD_PROB:
                    events.append(
                        _make_event(
                            player,
                            "yellow_card",
                            EVENT_POINTS["yellow_card"][player.position],
                            rng.randint(1, 90),
                        )
                    )
                if rng.random() < RED_CARD_PROB:
                    events.append(
                        _make_event(
                            player,
                            "red_card",
                            EVENT_POINTS["red_card"][player.position],
                            rng.randint(1, 90),
                        )
                    )

        # Assists are derived from actual goals, never rolled independently —
        # each goal may be credited with an assist from a teammate (never the
        # scorer), sharing that goal's minute, weighted by the same position
        # tendencies the old independent roll used.
        for club in (club_a, club_b):
            for goal_event in club_goal_events[club]:
                if rng.random() >= ASSIST_PROBABILITY:
                    continue
                candidates = [p for p in club_players[club] if p.id != goal_event["player_id"]]
                weights = [
                    ASSIST_LAMBDA_BASE[p.position] * (p.skill_rating / SKILL_NORMALIZER)
                    for p in candidates
                ]
                if not candidates or sum(weights) <= 0:
                    continue
                assister = rng.choices(candidates, weights=weights, k=1)[0]
                events.append(
                    _make_event(
                        assister,
                        "assist",
                        EVENT_POINTS["assist"][assister.position],
                        goal_event["minute"],
                    )
                )

        for club, opponent in ((club_a, club_b), (club_b, club_a)):
            if goals_by_club[opponent] == 0:
                for player in club_players[club]:
                    points = EVENT_POINTS["clean_sheet"][player.position]
                    if points > 0:
                        # A clean sheet is a full-time fact, not an in-play
                        # moment — always lands at the final whistle (minute 90).
                        events.append(_make_event(player, "clean_sheet", points, 90))

    conn.executemany(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (
                str(uuid.uuid4()),
                round_id,
                e["player_id"],
                e["event_type"],
                e["points"],
                e["minute"],
                e["occurred_at"],
            )
            for e in events
        ],
    )
    conn.commit()
    return events
