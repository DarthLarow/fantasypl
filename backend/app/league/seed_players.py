"""Curated real Premier League player pool for the 2025-26 season.

Six well-known clubs, 15 players each (2 GK, 5 DEF, 5 MID, 3 FWD) — chosen for
name recognition over full-league coverage (see planning/PLAN.md section 6).
Prices and skill ratings are illustrative approximations for the fantasy
simulation, not real transfer valuations.
"""

import uuid

from .models import Player

# (name, position, club, price, skill_rating)
_RAW_PLAYERS = [
    # Arsenal
    ("David Raya", "GK", "Arsenal", 550.0, 84.0),
    ("Kepa Arrizabalaga", "GK", "Arsenal", 420.0, 72.0),
    ("William Saliba", "DEF", "Arsenal", 650.0, 87.0),
    ("Gabriel Magalhães", "DEF", "Arsenal", 620.0, 85.0),
    ("Jurriën Timber", "DEF", "Arsenal", 580.0, 82.0),
    ("Ben White", "DEF", "Arsenal", 560.0, 80.0),
    ("Riccardo Calafiori", "DEF", "Arsenal", 540.0, 79.0),
    ("Martin Ødegaard", "MID", "Arsenal", 950.0, 89.0),
    ("Declan Rice", "MID", "Arsenal", 900.0, 88.0),
    ("Mikel Merino", "MID", "Arsenal", 620.0, 78.0),
    ("Fabio Vieira", "MID", "Arsenal", 480.0, 71.0),
    ("Jorginho", "MID", "Arsenal", 450.0, 70.0),
    ("Bukayo Saka", "FWD", "Arsenal", 1400.0, 93.0),
    ("Kai Havertz", "FWD", "Arsenal", 850.0, 83.0),
    ("Gabriel Martinelli", "FWD", "Arsenal", 780.0, 81.0),
    # Manchester City
    ("Ederson", "GK", "Manchester City", 560.0, 85.0),
    ("Stefan Ortega", "GK", "Manchester City", 410.0, 71.0),
    ("Rúben Dias", "DEF", "Manchester City", 660.0, 87.0),
    ("John Stones", "DEF", "Manchester City", 580.0, 80.0),
    ("Joško Gvardiol", "DEF", "Manchester City", 640.0, 84.0),
    ("Nathan Aké", "DEF", "Manchester City", 550.0, 78.0),
    ("Rico Lewis", "DEF", "Manchester City", 490.0, 74.0),
    ("Rodri", "MID", "Manchester City", 980.0, 91.0),
    ("Bernardo Silva", "MID", "Manchester City", 880.0, 87.0),
    ("İlkay Gündoğan", "MID", "Manchester City", 700.0, 81.0),
    ("Mateo Kovačić", "MID", "Manchester City", 560.0, 77.0),
    ("Phil Foden", "MID", "Manchester City", 1050.0, 90.0),
    ("Erling Haaland", "FWD", "Manchester City", 1600.0, 96.0),
    ("Jérémy Doku", "FWD", "Manchester City", 820.0, 82.0),
    ("Savinho", "FWD", "Manchester City", 700.0, 79.0),
    # Liverpool
    ("Alisson", "GK", "Liverpool", 570.0, 86.0),
    ("Giorgi Mamardashvili", "GK", "Liverpool", 430.0, 73.0),
    ("Virgil van Dijk", "DEF", "Liverpool", 680.0, 88.0),
    ("Ibrahima Konaté", "DEF", "Liverpool", 590.0, 81.0),
    ("Andrew Robertson", "DEF", "Liverpool", 560.0, 79.0),
    ("Jeremie Frimpong", "DEF", "Liverpool", 600.0, 80.0),
    ("Milos Kerkez", "DEF", "Liverpool", 570.0, 78.0),
    ("Ryan Gravenberch", "MID", "Liverpool", 700.0, 83.0),
    ("Dominik Szoboszlai", "MID", "Liverpool", 780.0, 84.0),
    ("Alexis Mac Allister", "MID", "Liverpool", 750.0, 83.0),
    ("Curtis Jones", "MID", "Liverpool", 560.0, 76.0),
    ("Wataru Endo", "MID", "Liverpool", 460.0, 72.0),
    ("Mohamed Salah", "FWD", "Liverpool", 1500.0, 95.0),
    ("Darwin Núñez", "FWD", "Liverpool", 780.0, 80.0),
    ("Cody Gakpo", "FWD", "Liverpool", 820.0, 82.0),
    # Manchester United
    ("André Onana", "GK", "Manchester United", 500.0, 78.0),
    ("Altay Bayındır", "GK", "Manchester United", 400.0, 68.0),
    ("Lisandro Martínez", "DEF", "Manchester United", 570.0, 79.0),
    ("Matthijs de Ligt", "DEF", "Manchester United", 610.0, 81.0),
    ("Noussair Mazraoui", "DEF", "Manchester United", 510.0, 75.0),
    ("Diogo Dalot", "DEF", "Manchester United", 520.0, 76.0),
    ("Leny Yoro", "DEF", "Manchester United", 560.0, 77.0),
    ("Bruno Fernandes", "MID", "Manchester United", 1050.0, 88.0),
    ("Casemiro", "MID", "Manchester United", 600.0, 76.0),
    ("Manuel Ugarte", "MID", "Manchester United", 540.0, 74.0),
    ("Kobbie Mainoo", "MID", "Manchester United", 620.0, 78.0),
    ("Mason Mount", "MID", "Manchester United", 500.0, 71.0),
    ("Rasmus Højlund", "FWD", "Manchester United", 650.0, 76.0),
    ("Benjamin Šeško", "FWD", "Manchester United", 780.0, 80.0),
    ("Amad Diallo", "FWD", "Manchester United", 620.0, 75.0),
    # Chelsea
    ("Robert Sánchez", "GK", "Chelsea", 480.0, 76.0),
    ("Filip Jörgensen", "GK", "Chelsea", 420.0, 70.0),
    ("Levi Colwill", "DEF", "Chelsea", 560.0, 79.0),
    ("Wesley Fofana", "DEF", "Chelsea", 540.0, 77.0),
    ("Marc Cucurella", "DEF", "Chelsea", 570.0, 78.0),
    ("Reece James", "DEF", "Chelsea", 620.0, 82.0),
    ("Malo Gusto", "DEF", "Chelsea", 500.0, 74.0),
    ("Enzo Fernández", "MID", "Chelsea", 780.0, 84.0),
    ("Moisés Caicedo", "MID", "Chelsea", 750.0, 83.0),
    ("Romeo Lavia", "MID", "Chelsea", 540.0, 74.0),
    ("Cole Palmer", "MID", "Chelsea", 1250.0, 91.0),
    ("Andrey Santos", "MID", "Chelsea", 460.0, 70.0),
    ("Nicolas Jackson", "FWD", "Chelsea", 700.0, 78.0),
    ("Liam Delap", "FWD", "Chelsea", 620.0, 76.0),
    ("Pedro Neto", "FWD", "Chelsea", 720.0, 79.0),
    # Tottenham Hotspur
    ("Guglielmo Vicario", "GK", "Tottenham Hotspur", 520.0, 80.0),
    ("Antonín Kinský", "GK", "Tottenham Hotspur", 410.0, 69.0),
    ("Cristian Romero", "DEF", "Tottenham Hotspur", 620.0, 82.0),
    ("Micky van de Ven", "DEF", "Tottenham Hotspur", 600.0, 81.0),
    ("Destiny Udogie", "DEF", "Tottenham Hotspur", 540.0, 77.0),
    ("Pedro Porro", "DEF", "Tottenham Hotspur", 570.0, 78.0),
    ("Ben Davies", "DEF", "Tottenham Hotspur", 440.0, 70.0),
    ("James Maddison", "MID", "Tottenham Hotspur", 820.0, 85.0),
    ("Yves Bissouma", "MID", "Tottenham Hotspur", 560.0, 76.0),
    ("Rodrigo Bentancur", "MID", "Tottenham Hotspur", 540.0, 75.0),
    ("Pape Matar Sarr", "MID", "Tottenham Hotspur", 580.0, 77.0),
    ("Lucas Bergvall", "MID", "Tottenham Hotspur", 520.0, 74.0),
    ("Dominic Solanke", "FWD", "Tottenham Hotspur", 700.0, 79.0),
    ("Richarlison", "FWD", "Tottenham Hotspur", 650.0, 77.0),
    ("Brennan Johnson", "FWD", "Tottenham Hotspur", 620.0, 76.0),
]


def build_player_pool() -> list[Player]:
    """Builds the Player pool with deterministic UUIDs derived from name+club,
    so re-seeding an already-initialized database stays stable."""
    players = []
    for name, position, club, price, skill_rating in _RAW_PLAYERS:
        player_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}:{club}"))
        players.append(
            Player(
                id=player_id,
                name=name,
                position=position,
                club=club,
                price=price,
                skill_rating=skill_rating,
            )
        )
    return players
