import { render, screen } from "@testing-library/react";
import { AnalyticsPanel } from "@/components/AnalyticsPanel";
import type { Squad, StandingsEntry, ManagerHistory } from "@/lib/types";

const squad: Squad = {
  manager_id: "default", formation: "4-4-2", budget_remaining: 500, captain_player_id: null,
  players: [
    { id: "p1", name: "Player One", position: "MID", club: "Arsenal", price: 900, skill_rating: 88, is_starting: true },
  ],
};
const standings: StandingsEntry[] = [
  { manager_id: "default", name: "You", is_bot: false, budget_remaining: 500, total_points: 10 },
  { manager_id: "bot-1", name: "Bot", is_bot: true, budget_remaining: 100, total_points: 20 },
];
const history: ManagerHistory[] = [
  { manager_id: "default", manager_name: "You", entries: [{ round_index: 1, round_points: 10, total_points: 10 }] },
  { manager_id: "bot-1", manager_name: "Bot", entries: [{ round_index: 1, round_points: 20, total_points: 20 }] },
];

describe("AnalyticsPanel", () => {
  it("renders the standings sorted by total_points descending even if given unsorted", () => {
    const unsorted = [standings[0], standings[1]]; // You (10) before Bot (20)
    render(<AnalyticsPanel squad={squad} standings={unsorted} history={history} playerPoints={{ p1: 12 }} />);
    const names = screen.getAllByTestId("standings-row").map((el) => el.textContent);
    expect(names?.[0]).toContain("Bot"); // higher total_points first
  });

  it("renders one heatmap tile per squad player", () => {
    render(<AnalyticsPanel squad={squad} standings={standings} history={history} playerPoints={{ p1: 12 }} />);
    expect(screen.getAllByTestId("heatmap-tile")).toHaveLength(1);
  });

  it("shows a legend entry with every manager's name", () => {
    render(<AnalyticsPanel squad={squad} standings={standings} history={history} playerPoints={{ p1: 12 }} />);
    const legend = screen.getByLabelText(/chart legend/i);
    expect(legend).toHaveTextContent("You");
    expect(legend).toHaveTextContent("Bot");
  });

  it("plots one polyline per manager", () => {
    render(<AnalyticsPanel squad={squad} standings={standings} history={history} playerPoints={{ p1: 12 }} />);
    const chart = screen.getByRole("img", { name: /cumulative points/i });
    expect(chart.querySelectorAll("polyline")).toHaveLength(2);
  });

  it("labels both chart axes", () => {
    render(<AnalyticsPanel squad={squad} standings={standings} history={history} playerPoints={{ p1: 12 }} />);
    const chart = screen.getByRole("img", { name: /cumulative points/i });
    expect(chart).toHaveTextContent("Points");
    expect(chart).toHaveTextContent("Round");
  });

  it("shows the empty state when no manager has any history yet", () => {
    const emptyHistory: ManagerHistory[] = [
      { manager_id: "default", manager_name: "You", entries: [] },
      { manager_id: "bot-1", manager_name: "Bot", entries: [] },
    ];
    render(<AnalyticsPanel squad={squad} standings={standings} history={emptyHistory} playerPoints={{ p1: 12 }} />);
    expect(screen.getByText(/no rounds played yet/i)).toBeInTheDocument();
  });

  it("sizes heatmap tiles by each player's price relative to the squad's priciest player, not by points (#26)", () => {
    const multiSquad: Squad = {
      ...squad,
      players: [
        { id: "priciest", name: "Priciest", position: "FWD", club: "Arsenal", price: 900, skill_rating: 90, is_starting: true },
        { id: "mid", name: "Mid Price", position: "MID", club: "Chelsea", price: 360, skill_rating: 80, is_starting: true },
        { id: "cheapest", name: "Cheapest", position: "DEF", club: "Liverpool", price: 45, skill_rating: 70, is_starting: true },
      ],
    };
    render(
      <AnalyticsPanel
        squad={multiSquad} standings={standings} history={history}
        // Points deliberately don't track price rank, to prove size follows price, not points.
        playerPoints={{ priciest: 1, mid: 8, cheapest: 20 }}
      />
    );
    const tiles = screen.getAllByTestId("heatmap-tile");
    const priciestTile = tiles.find((t) => t.textContent?.includes("Priciest"))!;
    const midTile = tiles.find((t) => t.textContent?.includes("Mid Price"))!;
    const cheapestTile = tiles.find((t) => t.textContent?.includes("Cheapest"))!;
    expect(priciestTile.className).toContain("row-span-5"); // 900/900 = 1.0
    expect(midTile.className).toContain("row-span-3"); // 360/900 = 0.4
    expect(cheapestTile.className).toContain("row-span-1"); // 45/900 = 0.05
  });

  it("colors heatmap tiles by a vivid points scale: lowest scorer red, mid scorer yellow, top scorer green (#26)", () => {
    const multiSquad: Squad = {
      ...squad,
      players: [
        { id: "top", name: "Top Scorer", position: "FWD", club: "Arsenal", price: 900, skill_rating: 90, is_starting: true },
        { id: "mid", name: "Mid Scorer", position: "MID", club: "Chelsea", price: 500, skill_rating: 80, is_starting: true },
        { id: "low", name: "Low Scorer", position: "DEF", club: "Liverpool", price: 400, skill_rating: 70, is_starting: true },
      ],
    };
    render(
      <AnalyticsPanel
        squad={multiSquad} standings={standings} history={history}
        playerPoints={{ top: 20, mid: 10, low: 0 }}
      />
    );
    const tiles = screen.getAllByTestId("heatmap-tile");
    const topTile = tiles.find((t) => t.textContent?.includes("Top Scorer"))!;
    const midTile = tiles.find((t) => t.textContent?.includes("Mid Scorer"))!;
    const lowTile = tiles.find((t) => t.textContent?.includes("Low Scorer"))!;
    expect(topTile.className).toContain("bg-positive-strong");
    expect(midTile.className).toContain("bg-caution-bright");
    expect(lowTile.className).toContain("bg-negative");
  });

  it("shows an info tooltip explaining heatmap points are personal, not a manager-attributed total (#25)", () => {
    render(<AnalyticsPanel squad={squad} standings={standings} history={history} playerPoints={{ p1: 12 }} />);
    expect(screen.getByRole("tooltip")).toHaveTextContent(/personal player points/i);
    expect(screen.getByRole("tooltip")).toHaveTextContent(/starting lineup/i);
    expect(screen.getByRole("tooltip")).toHaveTextContent(/captain/i);
  });

  it("lets a long player name wrap onto multiple lines instead of a single truncated line", () => {
    const longNameSquad: Squad = {
      ...squad,
      players: [
        { id: "p1", name: "A Very Long Player Name That Would Overflow", position: "MID", club: "Arsenal", price: 900, skill_rating: 88, is_starting: true },
      ],
    };
    render(<AnalyticsPanel squad={longNameSquad} standings={standings} history={history} playerPoints={{ p1: 12 }} />);
    const nameEl = screen.getByText("A Very Long Player Name That Would Overflow");
    expect(nameEl.className).toContain("line-clamp-2");
    expect(nameEl.className).not.toContain("truncate");
  });
});
