import asyncio
import json
import random
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.db import chat_repository
from app.db.connection import get_connection
from app.db.init_db import reset_and_seed
from app.league import lineup, squad_management, transfers
from app.league.points import compute_season_points
from app.league.round_lifecycle import (
    IncompleteSquad,
    NoCaptainSet,
    SeasonComplete,
    advance_round,
    get_current_round,
    is_season_complete,
    total_rounds,
)
from app.live.event_bus import event_bus
from app.llm import context as llm_context
from app.llm.client import call_llm

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
HUMAN_MANAGER_ID = "default"


class PlayerIdRequest(BaseModel):
    player_id: str


class ChatRequest(BaseModel):
    message: str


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

    # The production build is a static export served by this same app (single
    # origin, no CORS needed — see planning/PLAN.md section 11). This only
    # matters for `next dev` (its own port, see frontend/lib/api.ts), which
    # talks to this backend cross-origin.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
            except IncompleteSquad as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except NoCaptainSet as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if result["events"]:
                event_bus.publish(result["round_index"], result["events"])
            elif result["phase"] == "results":
                # #30: finalize immediately even if the 30s playback window
                # hasn't fully elapsed — flush every remaining event so the
                # live feed doesn't keep trickling in after results are shown.
                event_bus.fast_forward(result["round_index"])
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
            lineup.promote_if_slot_open(conn, HUMAN_MANAGER_ID, body.player_id)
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
        conn = get_connection()
        try:
            try:
                squad_management.set_formation(conn, HUMAN_MANAGER_ID, body.formation)
            except squad_management.SquadManagementError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/squad/captain")
    def post_squad_captain(body: CaptainRequest) -> dict:
        conn = get_connection()
        try:
            try:
                squad_management.set_captain(conn, HUMAN_MANAGER_ID, body.player_id)
            except squad_management.SquadManagementError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return _squad_response(conn, HUMAN_MANAGER_ID)
        finally:
            conn.close()

    @app.post("/api/squad/rotate")
    def post_squad_rotate(body: RotateRequest) -> dict:
        conn = get_connection()
        try:
            try:
                squad_management.rotate(conn, HUMAN_MANAGER_ID, body.player_in, body.player_out)
            except squad_management.SquadManagementError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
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
    def get_squad_history(manager_id: str = HUMAN_MANAGER_ID) -> dict:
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
                (manager_id,),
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

    @app.post("/api/chat")
    def post_chat(body: ChatRequest) -> dict:
        conn = get_connection()
        try:
            chat_repository.save_message(conn, HUMAN_MANAGER_ID, "user", body.message)

            squad_context = llm_context.build_squad_context(conn, HUMAN_MANAGER_ID)
            system_prompt = llm_context.build_system_prompt(squad_context)
            history = chat_repository.load_recent_messages(conn, HUMAN_MANAGER_ID, limit=10)
            messages = [{"role": "system", "content": system_prompt}, *history]

            llm_response = call_llm(messages)

            errors: list[str] = []
            applied_transfers: list[dict] = []
            applied_rotations: list[dict] = []
            applied_captain_id: str | None = None
            applied_formation: str | None = None

            squad_id = conn.execute(
                "SELECT id FROM squads WHERE manager_id = ?", (HUMAN_MANAGER_ID,)
            ).fetchone()["id"]

            def _find_in_squad(name: str) -> str | None:
                row = conn.execute(
                    """
                    SELECT p.id FROM squad_players sp
                    JOIN players p ON p.id = sp.player_id
                    WHERE sp.squad_id = ? AND LOWER(p.name) = LOWER(?)
                    """,
                    (squad_id, name),
                ).fetchone()
                return row["id"] if row else None

            def _find_in_pool(name: str) -> str | None:
                row = conn.execute(
                    "SELECT id FROM players WHERE LOWER(name) = LOWER(?)", (name,)
                ).fetchone()
                return row["id"] if row else None

            for transfer in llm_response.transfers:
                out_id = _find_in_squad(transfer.player_out_name)
                in_id = _find_in_pool(transfer.player_in_name)
                if out_id is None:
                    errors.append(f"Could not find player named '{transfer.player_out_name}'")
                    continue
                if in_id is None:
                    errors.append(f"Could not find player named '{transfer.player_in_name}'")
                    continue
                try:
                    transfers.release_player(conn, HUMAN_MANAGER_ID, out_id)
                    transfers.sign_player(conn, HUMAN_MANAGER_ID, in_id)
                except transfers.TransferError as exc:
                    errors.append(str(exc))
                    continue
                lineup.promote_if_slot_open(conn, HUMAN_MANAGER_ID, in_id)
                applied_transfers.append(
                    {"player_out": transfer.player_out_name, "player_in": transfer.player_in_name}
                )

            for rotation in llm_response.rotations:
                in_id = _find_in_squad(rotation.player_in_name)
                out_id = _find_in_squad(rotation.player_out_name)
                if in_id is None:
                    errors.append(f"Could not find player named '{rotation.player_in_name}'")
                    continue
                if out_id is None:
                    errors.append(f"Could not find player named '{rotation.player_out_name}'")
                    continue
                try:
                    squad_management.rotate(conn, HUMAN_MANAGER_ID, in_id, out_id)
                except squad_management.SquadManagementError as exc:
                    errors.append(str(exc))
                    continue
                applied_rotations.append(
                    {"player_in": rotation.player_in_name, "player_out": rotation.player_out_name}
                )

            if llm_response.captain_name is not None:
                captain_id = _find_in_squad(llm_response.captain_name)
                if captain_id is None:
                    errors.append(f"Could not find player named '{llm_response.captain_name}'")
                else:
                    try:
                        squad_management.set_captain(conn, HUMAN_MANAGER_ID, captain_id)
                        applied_captain_id = captain_id
                    except squad_management.SquadManagementError as exc:
                        errors.append(str(exc))

            if llm_response.formation is not None:
                try:
                    squad_management.set_formation(conn, HUMAN_MANAGER_ID, llm_response.formation)
                    applied_formation = llm_response.formation
                except squad_management.SquadManagementError as exc:
                    errors.append(str(exc))

            result = {
                "message": llm_response.message,
                "transfers": applied_transfers,
                "rotations": applied_rotations,
                "captain_player_id": applied_captain_id,
                "formation": applied_formation,
                "errors": errors,
            }

            chat_repository.save_message(
                conn,
                HUMAN_MANAGER_ID,
                "assistant",
                llm_response.message,
                actions={
                    "transfers": applied_transfers,
                    "rotations": applied_rotations,
                    "captain_player_id": applied_captain_id,
                    "formation": applied_formation,
                    "errors": errors,
                },
            )

            return result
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

    if _STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=str(_STATIC_DIR), html=True), name="static")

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
