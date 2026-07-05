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
});
