from .constants import FORMATIONS
from .models import Player


def compute_starting_lineup(squad: list[Player], formation: str) -> dict[str, bool]:
    if formation not in FORMATIONS:
        raise ValueError(f"Unknown formation: {formation}")

    required = {"GK": 1, **FORMATIONS[formation]}
    starting: dict[str, bool] = {}

    for position, count in required.items():
        position_players = sorted(
            (p for p in squad if p.position == position),
            key=lambda p: (-p.price, p.id),
        )
        for index, player in enumerate(position_players):
            starting[player.id] = index < count

    return starting
