import sqlite3

from app.league.points import compute_recent_form, compute_season_points


def _player_stats(row, season_points: dict, recent_form: dict) -> dict:
    return {
        "name": row["name"],
        "position": row["position"],
        "club": row["club"],
        "price": row["price"],
        "skill_rating": row["skill_rating"],
        "season_points": season_points.get(row["id"], 0.0),
        "recent_form": recent_form.get(row["id"], 0.0),
    }


def build_squad_context(conn: sqlite3.Connection, manager_id: str = "default") -> dict:
    squad_row = conn.execute(
        "SELECT id, formation, captain_player_id FROM squads WHERE manager_id = ?",
        (manager_id,),
    ).fetchone()
    squad_id = squad_row["id"]

    captain_name = None
    if squad_row["captain_player_id"] is not None:
        captain_row = conn.execute(
            "SELECT name FROM players WHERE id = ?", (squad_row["captain_player_id"],)
        ).fetchone()
        captain_name = captain_row["name"] if captain_row else None

    budget_remaining = conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]

    season_points = compute_season_points(conn)
    recent_form = compute_recent_form(conn)

    roster_rows = conn.execute(
        """
        SELECT p.id, p.name, p.position, p.club, p.price, p.skill_rating, sp.is_starting
        FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ?
        """,
        (squad_id,),
    ).fetchall()
    roster = [
        {**_player_stats(row, season_points, recent_form), "is_starting": bool(row["is_starting"])}
        for row in roster_rows
    ]

    available_rows = conn.execute(
        """
        SELECT * FROM players WHERE id NOT IN (
            SELECT player_id FROM squad_players WHERE squad_id = ?
        )
        """,
        (squad_id,),
    ).fetchall()
    available_players = [_player_stats(row, season_points, recent_form) for row in available_rows]

    managers = conn.execute("SELECT id FROM managers ORDER BY id").fetchall()
    manager_totals = {}
    for row in managers:
        latest = conn.execute(
            "SELECT total_points FROM standings WHERE manager_id = ? "
            "ORDER BY recorded_at DESC LIMIT 1",
            (row["id"],),
        ).fetchone()
        manager_totals[row["id"]] = latest["total_points"] if latest else 0.0

    ranking = sorted(manager_totals.items(), key=lambda item: (-item[1], item[0]))
    league_rank = next(
        index + 1 for index, (mid, _) in enumerate(ranking) if mid == manager_id
    )
    total_points = manager_totals[manager_id]

    last_round_summary = None
    last_round = conn.execute(
        "SELECT id, round_index FROM rounds WHERE phase = 'results' "
        "ORDER BY round_index DESC LIMIT 1"
    ).fetchone()
    if last_round is not None:
        event_rows = conn.execute(
            """
            SELECT re.event_type, re.points, p.name AS player_name
            FROM round_events re
            JOIN players p ON p.id = re.player_id
            WHERE re.round_id = ? AND re.player_id IN (
                SELECT player_id FROM squad_players WHERE squad_id = ?
            )
            """,
            (last_round["id"], squad_id),
        ).fetchall()
        last_round_summary = {
            "round_index": last_round["round_index"],
            "events": [
                {
                    "player_name": row["player_name"],
                    "event_type": row["event_type"],
                    "points": row["points"],
                }
                for row in event_rows
            ],
        }

    return {
        "budget_remaining": budget_remaining,
        "formation": squad_row["formation"],
        "captain_name": captain_name,
        "league_rank": league_rank,
        "total_points": total_points,
        "roster": roster,
        "available_players": available_players,
        "last_round_summary": last_round_summary,
    }


def build_system_prompt(context: dict) -> str:
    lines = [
        "You are FantasyPL, an AI fantasy football manager assistant.",
        "Analyze the manager's squad composition, formation balance, and points "
        "performance. Suggest transfers and captain choices with reasoning. "
        "Execute transfers/captain/formation changes when the user asks or agrees. "
        "Be concise and data-driven.",
        "",
        "You MUST respond with ONLY raw JSON (no markdown code fences, no "
        "commentary before or after) matching EXACTLY this shape — use these "
        "exact key names, do not invent your own structure:",
        "{",
        '  "message": "<your conversational reply as a string>",',
        '  "transfers": [{"player_out_name": "<exact squad player name>", '
        '"player_in_name": "<exact available player name>"}],',
        '  "rotations": [{"player_in_name": "<exact benched squad player name>", '
        '"player_out_name": "<exact starting squad player name>"}],',
        '  "captain_name": "<exact squad player name>" or null,',
        '  "formation": "<one of the formation strings listed below>" or null',
        "}",
        "transfers/rotations are empty arrays [] when no change is suggested; "
        "captain_name/formation are null when not being changed. Use player "
        "names EXACTLY as they appear in the roster/available-players lists "
        "below — do not abbreviate, translate, or alter them.",
        "",
        f"Budget remaining: {context['budget_remaining']:.2f}",
        f"Formation: {context['formation']}",
        f"Captain: {context['captain_name'] or 'None set'}",
        f"League rank: {context['league_rank']} "
        f"(total points: {context['total_points']:.1f})",
        "",
        "Current squad (15 players):",
    ]
    for player in context["roster"]:
        status = "STARTING" if player["is_starting"] else "BENCH"
        lines.append(
            f"- {player['name']} ({player['position']}, {player['club']}) — "
            f"price {player['price']:.1f}, skill {player['skill_rating']:.1f}, "
            f"season points {player['season_points']:.1f}, "
            f"recent form {player['recent_form']:.1f} — {status}"
        )

    lines.append("")
    lines.append("Available players (not in this squad):")
    for player in context["available_players"]:
        lines.append(
            f"- {player['name']} ({player['position']}, {player['club']}) — "
            f"price {player['price']:.1f}, skill {player['skill_rating']:.1f}, "
            f"season points {player['season_points']:.1f}, "
            f"recent form {player['recent_form']:.1f}"
        )

    lines.append("")
    if context["last_round_summary"] is None:
        lines.append("No round has been played yet this season.")
    else:
        summary = context["last_round_summary"]
        lines.append(f"Last completed round (round {summary['round_index']}) events for your squad:")
        if not summary["events"]:
            lines.append("- (none of your players had events that round)")
        for event in summary["events"]:
            lines.append(
                f"- {event['player_name']}: {event['event_type']} ({event['points']:+.1f} pts)"
            )

    return "\n".join(lines)
