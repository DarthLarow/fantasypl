import type {
  ChatResponse,
  Fixture,
  HistoryEntry,
  PlayerHistoryEntry,
  PlayerSummary,
  RoundState,
  Squad,
  StandingsEntry,
} from "./types";

// output: 'export' (next.config.ts) doesn't support rewrites(), so `next dev`
// (served on its own port) can't proxy /api/* to the backend the way the
// production static export can (FastAPI serves both from one origin — see
// planning/PLAN.md section 11). Target the backend directly in dev instead.
export const API_BASE =
  process.env.NODE_ENV === "development" ? "http://localhost:8000/api" : "/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: options?.body ? { "Content-Type": "application/json" } : undefined,
    ...options,
  });

  if (!response.ok) {
    let detail: string | undefined;
    try {
      const body = await response.json();
      detail = body?.detail;
    } catch {
      // response body wasn't JSON — fall back to status text below
    }
    throw new Error(detail ?? response.statusText);
  }

  return response.json();
}

export async function getRound(): Promise<RoundState> {
  return request<RoundState>("/round");
}

export async function getFixtures(): Promise<{ fixtures: Fixture[] }> {
  return request("/round/fixtures");
}

export async function advanceRound(): Promise<{ round_index: number; phase: string }> {
  return request("/round/advance", { method: "POST" });
}

export async function resetSeason(): Promise<RoundState> {
  return request("/season/reset", { method: "POST" });
}

export async function getSquad(managerId: string): Promise<Squad> {
  return request(`/squad?manager_id=${encodeURIComponent(managerId)}`);
}

export async function setFormation(formation: string): Promise<Squad> {
  return request("/squad/formation", {
    method: "POST",
    body: JSON.stringify({ formation }),
  });
}

export async function setCaptain(playerId: string): Promise<Squad> {
  return request("/squad/captain", {
    method: "POST",
    body: JSON.stringify({ player_id: playerId }),
  });
}

export async function rotate(playerIn: string, playerOut: string): Promise<Squad> {
  return request("/squad/rotate", {
    method: "POST",
    body: JSON.stringify({ player_in: playerIn, player_out: playerOut }),
  });
}

export async function signPlayer(playerId: string): Promise<Squad> {
  return request("/squad/sign", {
    method: "POST",
    body: JSON.stringify({ player_id: playerId }),
  });
}

export async function releasePlayer(playerId: string): Promise<Squad> {
  return request("/squad/release", {
    method: "POST",
    body: JSON.stringify({ player_id: playerId }),
  });
}

export async function getPlayers(): Promise<{ players: PlayerSummary[] }> {
  return request("/players");
}

export async function getPlayerHistory(
  playerId: string,
): Promise<{ history: PlayerHistoryEntry[] }> {
  return request(`/players/${encodeURIComponent(playerId)}/history`);
}

export async function watchPlayer(
  playerId: string,
): Promise<{ player_id: string; is_watched: boolean }> {
  return request(`/watchlist/${encodeURIComponent(playerId)}`, { method: "POST" });
}

export async function unwatchPlayer(
  playerId: string,
): Promise<{ player_id: string; is_watched: boolean }> {
  return request(`/watchlist/${encodeURIComponent(playerId)}`, { method: "DELETE" });
}

export async function getStandings(): Promise<{ standings: StandingsEntry[] }> {
  return request("/league/standings");
}

export async function getSquadHistory(managerId = "default"): Promise<{ history: HistoryEntry[] }> {
  return request(`/squad/history?manager_id=${encodeURIComponent(managerId)}`);
}

export async function sendChatMessage(message: string): Promise<ChatResponse> {
  return request("/chat", {
    method: "POST",
    body: JSON.stringify({ message }),
  });
}
