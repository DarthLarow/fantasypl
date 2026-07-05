export type Position = "GK" | "DEF" | "MID" | "FWD";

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
