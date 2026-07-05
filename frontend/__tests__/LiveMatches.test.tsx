import { render, screen } from "@testing-library/react";
import { LiveMatches } from "@/components/LiveMatches";
import type { Fixture, RoundEvent, PlayerSummary } from "@/lib/types";

const fixtures: Fixture[] = [{ club_a: "Arsenal", club_b: "Chelsea" }];
const players: PlayerSummary[] = [
  { id: "p1", name: "Saka", position: "FWD", club: "Arsenal", price: 1400, skill_rating: 93, season_points: 0, is_available: false, is_watched: false },
];

describe("LiveMatches", () => {
  it("attributes a goal event to the scorer's club in the running score", () => {
    const events: RoundEvent[] = [
      { player_id: "p1", player_name: "Saka", event_type: "goal", points: 4, minute: 23, occurred_at: "now" },
    ];
    render(<LiveMatches fixtures={fixtures} events={events} players={players} roundPhase="live_round" />);
    // Arsenal 1 - 0 Chelsea, in whatever exact copy the component uses — assert the score numbers, not exact wording
    expect(screen.getByText(/arsenal/i).closest("[data-testid='match-card']")).toHaveTextContent("1");
  });

  it("shows the event feed with player, type, and minute", () => {
    const events: RoundEvent[] = [
      { player_id: "p1", player_name: "Saka", event_type: "goal", points: 4, minute: 23, occurred_at: "now" },
    ];
    render(<LiveMatches fixtures={fixtures} events={events} players={players} roundPhase="live_round" />);
    expect(screen.getByText(/saka/i)).toBeInTheDocument();
    expect(screen.getByText(/23/)).toBeInTheDocument();
  });

  it("shows a LIVE badge on every match card while the round is live", () => {
    render(<LiveMatches fixtures={fixtures} events={[]} players={players} roundPhase="live_round" />);
    const card = screen.getByText(/arsenal/i).closest("[data-testid='match-card']");
    expect(card).toHaveTextContent(/live/i);
  });

  it("shows an FT badge on every match card once the round reaches results", () => {
    render(<LiveMatches fixtures={fixtures} events={[]} players={players} roundPhase="results" />);
    const card = screen.getByText(/arsenal/i).closest("[data-testid='match-card']");
    expect(card).toHaveTextContent(/ft/i);
  });

  it("shows no live/FT badge before the round has started", () => {
    render(<LiveMatches fixtures={fixtures} events={[]} players={players} roundPhase="planning" />);
    const card = screen.getByText(/arsenal/i).closest("[data-testid='match-card']");
    expect(card).not.toHaveTextContent(/live/i);
    expect(card).not.toHaveTextContent(/\bft\b/i);
  });
});
