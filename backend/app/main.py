import asyncio
import json
import random
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.db.connection import get_connection
from app.db.init_db import reset_and_seed
from app.league import lineup, transfers
from app.league.constants import FORMATIONS
from app.league.points import compute_season_points
from app.league.round_lifecycle import (
    SeasonComplete,
    advance_round,
    get_current_round,
    is_season_complete,
    total_rounds,
)
from app.live.event_bus import event_bus

HUMAN_MANAGER_ID = "default"


class PlayerIdRequest(BaseModel):
    player_id: str


class FormationRequest(BaseModel):
    formation: str


class CaptainRequest(BaseModel):
    player_id: str


class RotateRequest(BaseModel):
    player_in: str
    player_out: str

PLAYBACK_SECONDS = 30.0
SSE_POLL_INTERVAL_SECONDS = 0.1


@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = get_connection()
    try:
        reset_and_seed(conn)
    finally:
        conn.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="FantasyPL", lifespan=lifespan)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/squad")
    def get_squad(manager_id: str = "default") -> dict:
        conn = get_connection()
        try:
            return _squad_response(conn, manager_id)
        finally:
            conn.close()

    @app.get("/api/league/standings")
    def get_standings() -> dict:
        conn = get_connection()
        try:
            managers = conn.execute(
                "SELECT id, name, is_bot, budget_remaining FROM managers"
            ).fetchall()
            result = []
            for manager in managers:
                latest = conn.execute(
                    "SELECT total_points FROM standings WHERE manager_id = ? "
                    "ORDER BY recorded_at DESC LIMIT 1",
                    (manager["id"],),
                ).fetchone()
                result.append(
                    {
                        "manager_id": manager["id"],
                        "name": manager["name"],
                        "is_bot": bool(manager["is_bot"]),
                        "budget_remaining": manager["budget_remaining"],
                        "total_points": latest["total_points"] if latest else 0.0,
                    }
                )
            result.sort(key=lambda row: row["total_points"], reverse=True)
            return {"standings": result}
        finally:
            conn.close()

    @app.get("/api/round")
    def get_round() -> dict:
        conn = get_connection()
        try:
            row = get_current_round(conn)
            return {
                "round_index": row["round_index"],
                "phase": row["phase"],
                "season_complete": is_season_complete(conn),
                "total_rounds": total_rounds(conn),
            }
        finally:
            conn.close()

    @app.post("/api/round/advance")
    def post_advance_round() -> dict:
        conn = get_connection()
        try:
            try:
                result = advance_round(conn)
            except SeasonComplete as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if result["events"]:
                event_bus.publish(result["round_index"], result["events"])
            return {"round_index": result["round_index"], "phase": result["phase"]}
        finally:
            conn.close()

    @app.post("/api/season/reset")
    def post_reset_season() -> dict:
        conn = get_connection()
        try:
            reset_and_seed(conn, rng=random.Random())
            row = get_current_round(conn)
            return {
                "round_index": row["round_index"],
                "phase": row["phase"],
                "season_complete": is_season_complete(conn),
                "total_rounds": total_rounds(conn),
            }
        finally:
            conn.close()

    @app.get("/api/round/fixtures")
    def get_round_fixtures() -> dict:
        conn = get_connection()
        try:
            current = get_current_round(conn)
            rows = conn.execute(
                "SELECT club_a, club_b FROM fixtures WHERE round_index = ?",
                (current["round_index"],),
            ).fetchall()
            return {"fixtures": [{"club_a": r["club_a"], "club_b": r["club_b"]} for r in rows]}
        finally:
            conn.close()

    @app.get("/api/players")
    def get_players() -> dict:
        conn = get_connection()
        try:
            my_squad_ids = {
                row["player_id"]
                for row in conn.execute(
                    """
                    SELECT sp.player_id FROM squad_players sp
                    JOIN squads s ON s.id = sp.squad_id
                    WHERE s.manager_id = 'default'
                    """
                ).fetchall()
            }
            watched_ids = {
                row["player_id"] for row in conn.execute("SELECT player_id FROM watchlist").fetchall()
            }
            season_points = compute_season_points(conn)

            rows = conn.execute("SELECT * FROM players").fetchall()
            return {
                "players": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "position": row["position"],
                        "club": row["club"],
                        "price": row["price"],
                        "skill_rating": row["skill_rating"],
                        "season_points": season_points.get(row["id"], 0.0),
                        "is_available": row["id"] not in my_squad_ids,
                        "is_watched": row["id"] in watched_ids,
                    }
                    for row in rows
                ]
            }
        finally:
            conn.close()

    @app.get("/api/players/{player_id}/history")
    def get_player_history(player_id: str) -> dict:
        conn = get_connection()
        try:
            exists = conn.execute("SELECT 1 FROM players WHERE id = ?", (player_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="Player not found")

            rows = conn.execute(
                """
                SELECT r.round_index AS round_index, SUM(re.points) AS points
                FROM round_events re
                JOIN rounds r ON r.id = re.round_id
                WHERE re.player_id = ? AND r.phase = 'results'
                GROUP BY r.round_index
                ORDER BY r.round_index ASC
                """,
                (player_id,),
            ).fetchall()
            return {
                "history": [
                    {"round_index": row["round_index"], "points": row["points"]} for row in rows
                ]
            }
        finally:
            conn.close()

    @app.post("/api/squad/sign")
    def post_squad_sign(body: PlayerIdRequest) -> dict:
        conn = get_connection()
        try:
            try:
                transfers.sign_player(conn, HUMAN_MANAGER_ID, body.player_id)
            except transfers.TransferError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            lineup.persist_starting_lineup(conn, HUMAN_MANAGER_ID)
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/squad/release")
    def post_squad_release(body: PlayerIdRequest) -> dict:
        conn = get_connection()
        try:
            try:
                transfers.release_player(conn, HUMAN_MANAGER_ID, body.player_id)
            except transfers.TransferError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            lineup.persist_starting_lineup(conn, HUMAN_MANAGER_ID)
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/squad/formation")
    def post_squad_formation(body: FormationRequest) -> dict:
        if body.formation not in FORMATIONS:
            raise HTTPException(status_code=400, detail=f"Unknown formation: {body.formation}")
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE squads SET formation = ? WHERE manager_id = ?",
                (body.formation, HUMAN_MANAGER_ID),
            )
            conn.commit()
            lineup.persist_starting_lineup(conn, HUMAN_MANAGER_ID)
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/squad/captain")
    def post_squad_captain(body: CaptainRequest) -> dict:
        conn = get_connection()
        try:
            squad_id = conn.execute(
                "SELECT id FROM squads WHERE manager_id = ?", (HUMAN_MANAGER_ID,)
            ).fetchone()["id"]
            row = conn.execute(
                "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
                (squad_id, body.player_id),
            ).fetchone()
            if row is None or row["is_starting"] != 1:
                raise HTTPException(
                    status_code=400, detail="Player is not a starter in this squad"
                )
            conn.execute(
                "UPDATE squads SET captain_player_id = ? WHERE manager_id = ?",
                (body.player_id, HUMAN_MANAGER_ID),
            )
            conn.commit()
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/squad/rotate")
    def post_squad_rotate(body: RotateRequest) -> dict:
        conn = get_connection()
        try:
            squad_id = conn.execute(
                "SELECT id FROM squads WHERE manager_id = ?", (HUMAN_MANAGER_ID,)
            ).fetchone()["id"]

            row_in = conn.execute(
                "SELECT id, is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
                (squad_id, body.player_in),
            ).fetchone()
            row_out = conn.execute(
                "SELECT id, is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
                (squad_id, body.player_out),
            ).fetchone()
            if row_in is None or row_out is None:
                raise HTTPException(
                    status_code=400, detail="Both players must be in this squad"
                )
            if row_in["is_starting"] == 1:
                raise HTTPException(status_code=400, detail="player_in is already starting")
            if row_out["is_starting"] == 0:
                raise HTTPException(status_code=400, detail="player_out is not starting")

            position_in = conn.execute(
                "SELECT position FROM players WHERE id = ?", (body.player_in,)
            ).fetchone()["position"]
            position_out = conn.execute(
                "SELECT position FROM players WHERE id = ?", (body.player_out,)
            ).fetchone()["position"]
            if position_in != position_out:
                raise HTTPException(
                    status_code=400, detail="player_in and player_out must be the same position"
                )

            conn.execute("UPDATE squad_players SET is_starting = 1 WHERE id = ?", (row_in["id"],))
            conn.execute("UPDATE squad_players SET is_starting = 0 WHERE id = ?", (row_out["id"],))
            conn.commit()
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/watchlist/{player_id}")
    def post_watchlist(player_id: str) -> dict:
        conn = get_connection()
        try:
            exists = conn.execute("SELECT 1 FROM players WHERE id = ?", (player_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="Player not found")
            conn.execute(
                "INSERT OR IGNORE INTO watchlist (id, player_id, added_at) VALUES (?, ?, ?)",
                (str(uuid.uuid4()), player_id, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
            return {"player_id": player_id, "is_watched": True}
        finally:
            conn.close()

    @app.delete("/api/watchlist/{player_id}")
    def delete_watchlist(player_id: str) -> dict:
        conn = get_connection()
        try:
            exists = conn.execute("SELECT 1 FROM players WHERE id = ?", (player_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="Player not found")
            conn.execute("DELETE FROM watchlist WHERE player_id = ?", (player_id,))
            conn.commit()
            return {"player_id": player_id, "is_watched": False}
        finally:
            conn.close()

    @app.get("/api/squad/history")
    def get_squad_history() -> dict:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT r.round_index AS round_index, s.round_points AS round_points,
                       s.total_points AS total_points
                FROM standings s
                JOIN rounds r ON r.id = s.round_id
                WHERE s.manager_id = ?
                ORDER BY r.round_index ASC
                """,
                (HUMAN_MANAGER_ID,),
            ).fetchall()
            return {
                "history": [
                    {
                        "round_index": row["round_index"],
                        "round_points": row["round_points"],
                        "total_points": row["total_points"],
                    }
                    for row in rows
                ]
            }
        finally:
            conn.close()

    @app.get("/api/stream/round")
    async def stream_round() -> StreamingResponse:
        async def event_generator():
            last_round_index = None
            delivered_indices: set[int] = set()
            while True:
                round_index, events, published_at = event_bus.get_latest()
                if round_index != last_round_index:
                    last_round_index = round_index
                    delivered_indices = set()

                if published_at is not None:
                    now = time.monotonic()
                    due = [
                        (i, e)
                        for i, e in enumerate(events)
                        if i not in delivered_indices
                        and now >= published_at + (e["minute"] / 90.0) * PLAYBACK_SECONDS
                    ]
                    due.sort(key=lambda pair: pair[1]["minute"])
                    for i, event in due:
                        yield f"data: {json.dumps(event)}\n\n"
                        delivered_indices.add(i)

                await asyncio.sleep(SSE_POLL_INTERVAL_SECONDS)

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    return app


def _manager_budget(conn, manager_id: str) -> float:
    row = conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()
    return row["budget_remaining"] if row else 0.0


def _squad_response(conn, manager_id: str) -> dict:
    squad_row = conn.execute(
        "SELECT * FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()
    if squad_row is None:
        raise HTTPException(status_code=404, detail="Manager not found")

    roster_rows = conn.execute(
        """
        SELECT p.id, p.name, p.position, p.club, p.price, p.skill_rating, sp.is_starting
        FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ?
        """,
        (squad_row["id"],),
    ).fetchall()

    return {
        "manager_id": manager_id,
        "formation": squad_row["formation"],
        "captain_player_id": squad_row["captain_player_id"],
        "budget_remaining": _manager_budget(conn, manager_id),
        "players": [
            {
                "id": row["id"],
                "name": row["name"],
                "position": row["position"],
                "club": row["club"],
                "price": row["price"],
                "skill_rating": row["skill_rating"],
                "is_starting": bool(row["is_starting"]),
            }
            for row in roster_rows
        ],
    }


app = create_app()
