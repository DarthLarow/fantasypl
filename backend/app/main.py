from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.db.connection import get_connection
from app.db.init_db import reset_and_seed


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
        finally:
            conn.close()

    @app.get("/api/league/standings")
    def get_standings() -> dict:
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT id, name, is_bot, budget_remaining FROM managers "
                "ORDER BY budget_remaining DESC"
            ).fetchall()
            return {
                "standings": [
                    {
                        "manager_id": row["id"],
                        "name": row["name"],
                        "is_bot": bool(row["is_bot"]),
                        "budget_remaining": row["budget_remaining"],
                    }
                    for row in rows
                ]
            }
        finally:
            conn.close()

    return app


def _manager_budget(conn, manager_id: str) -> float:
    row = conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()
    return row["budget_remaining"] if row else 0.0


app = create_app()
