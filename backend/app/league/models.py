from dataclasses import dataclass


@dataclass(frozen=True)
class Player:
    id: str
    name: str
    position: str  # "GK" | "DEF" | "MID" | "FWD"
    club: str
    price: float
    skill_rating: float


@dataclass(frozen=True)
class Manager:
    id: str
    name: str
    is_bot: bool
    budget_remaining: float
