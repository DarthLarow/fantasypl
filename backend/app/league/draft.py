import random
from typing import Callable

from .constants import POSITIONS, SQUAD_QUOTAS
from .models import Player

RANK_KEYS: dict[str, Callable[[Player], float]] = {
    "richards": lambda p: p.price,
    "carragher": lambda p: p.skill_rating,
    "henry": lambda p: p.skill_rating / p.price,
}


def _min_cost_to_fill(available: list[Player], position: str, count: int) -> float:
    if count <= 0:
        return 0.0
    prices = sorted(p.price for p in available if p.position == position)
    if len(prices) < count:
        return float("inf")
    return sum(prices[:count])


def draft_squad(
    pool: list[Player],
    budget: float,
    rank_key: Callable[[Player], float],
    top_n: int,
    rng: random.Random,
) -> list[Player]:
    """Greedily drafts a 15-player squad from pool within budget, respecting
    SQUAD_QUOTAS, picking randomly among the top_n ranked candidates at each
    slot. Reserve budget for remaining slots is recomputed fresh at every
    slot from the currently available pool — see the design note in the plan
    that introduced this function for why a cached snapshot is unsafe."""
    remaining_quota = dict(SQUAD_QUOTAS)
    remaining_budget = budget
    drafted_ids: set[str] = set()
    squad: list[Player] = []

    for position in POSITIONS:
        for _ in range(SQUAD_QUOTAS[position]):
            remaining_quota[position] -= 1
            available = [p for p in pool if p.id not in drafted_ids]
            reserve = sum(
                _min_cost_to_fill(available, pos, remaining_quota[pos])
                for pos in POSITIONS
            )
            candidates = [
                p
                for p in available
                if p.position == position and remaining_budget - p.price >= reserve
            ]
            if not candidates:
                raise ValueError(f"No affordable {position} candidates remain")
            candidates.sort(key=rank_key, reverse=True)
            chosen = rng.choice(candidates[: min(top_n, len(candidates))])
            squad.append(chosen)
            drafted_ids.add(chosen.id)
            remaining_budget -= chosen.price

    return squad
