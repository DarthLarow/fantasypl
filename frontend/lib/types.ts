export type Position = "GK" | "DEF" | "MID" | "FWD";

export type PositionFilter = "ALL" | Position;

// The 7 classic formations (planning/PLAN.md section 6). GK count (1) is
// implied and never shown in the string.
export const FORMATIONS = [
  "4-4-2",
  "4-3-3",
  "3-5-2",
  "3-4-3",
  "4-5-1",
  "5-3-2",
  "5-4-1",
] as const;

// Total squad slots per position (backend/app/league/constants.py SQUAD_QUOTAS).
export const SQUAD_QUOTAS: Record<Position, number> = { GK: 2, DEF: 5, MID: 5, FWD: 3 };

// Outfield starting slots per formation (backend/app/league/constants.py
// FORMATIONS); GK's single starting slot is implied and handled separately
// since it's never part of the formation string.
export const FORMATION_OUTFIELD_SLOTS: Record<(typeof FORMATIONS)[number], Record<"DEF" | "MID" | "FWD", number>> = {
  "4-4-2": { DEF: 4, MID: 4, FWD: 2 },
  "4-3-3": { DEF: 4, MID: 3, FWD: 3 },
  "3-5-2": { DEF: 3, MID: 5, FWD: 2 },
  "3-4-3": { DEF: 3, MID: 4, FWD: 3 },
  "4-5-1": { DEF: 4, MID: 5, FWD: 1 },
  "5-3-2": { DEF: 5, MID: 3, FWD: 2 },
  "5-4-1": { DEF: 5, MID: 4, FWD: 1 },
};

export function startingSlotsForPosition(formation: string, position: Position): number {
  if (position === "GK") return 1;
  const shape = FORMATION_OUTFIELD_SLOTS[formation as (typeof FORMATIONS)[number]] ?? FORMATION_OUTFIELD_SLOTS["4-4-2"];
  return shape[position];
}

export interface PlayerSummary {
  id: string;
  name: string;
  position: Position;
  club: string;
  price: number;
  skill_rating: number;
  season_points: number;
  is_available: boolean;
  is_watched: boolean;
}

export interface SquadPlayer {
  id: string;
  name: string;
  position: Position;
  club: string;
  price: number;
  skill_rating: number;
  is_starting: boolean;
}

export interface Squad {
  manager_id: string;
  formation: string;
  budget_remaining: number;
  captain_player_id: string | null;
  players: SquadPlayer[];
}

export interface RoundState {
  round_index: number;
  phase: "planning" | "live_round" | "results";
  season_complete: boolean;
  total_rounds: number;
}

export interface Fixture {
  club_a: string;
  club_b: string;
}

export type RoundEventType =
  | "goal"
  | "assist"
  | "clean_sheet"
  | "yellow_card"
  | "red_card"
  | "save";

export interface RoundEvent {
  player_id: string;
  player_name: string;
  event_type: RoundEventType;
  points: number;
  minute: number;
  occurred_at: string;
}

export interface StandingsEntry {
  manager_id: string;
  name: string;
  is_bot: boolean;
  budget_remaining: number;
  total_points: number;
}

export interface HistoryEntry {
  round_index: number;
  round_points: number;
  total_points: number;
}

// One manager's points-history line for the AnalyticsPanel chart — composed
// client-side from per-manager GET /squad/history calls (see KNOWN_ISSUES.md
// #18), not a single API response shape of its own.
export interface ManagerHistory {
  manager_id: string;
  manager_name: string;
  entries: HistoryEntry[];
}

export interface PlayerHistoryEntry {
  round_index: number;
  points: number;
}

export interface ChatResponse {
  message: string;
  transfers: { player_out: string; player_in: string }[];
  rotations: { player_in: string; player_out: string }[];
  captain_player_id: string | null;
  formation: string | null;
  errors: string[];
}
