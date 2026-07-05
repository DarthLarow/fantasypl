import random


def generate_round_robin_schedule(
    clubs: list[str], rng: random.Random
) -> list[list[tuple[str, str]]]:
    if len(clubs) % 2 != 0:
        raise ValueError("Round-robin scheduling requires an even number of clubs")

    teams = list(clubs)
    rng.shuffle(teams)
    n = len(teams)
    schedule: list[list[tuple[str, str]]] = []

    for _ in range(n - 1):
        round_pairings = [(teams[i], teams[n - 1 - i]) for i in range(n // 2)]
        schedule.append(round_pairings)
        teams = [teams[0]] + [teams[-1]] + teams[1:-1]

    return schedule
