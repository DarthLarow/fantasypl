import type { ComponentProps } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TransferMarket } from "@/components/TransferMarket";
import type { PlayerSummary, PositionFilter } from "@/lib/types";

const players: PlayerSummary[] = [
  { id: "p1", name: "Cheap Player", position: "MID", club: "Chelsea", price: 500, skill_rating: 70, season_points: 20, is_available: true, is_watched: false },
  { id: "p2", name: "Pricey Player", position: "MID", club: "Arsenal", price: 1200, skill_rating: 90, season_points: 5, is_available: true, is_watched: true },
  { id: "p3", name: "Owned Player", position: "MID", club: "Liverpool", price: 800, skill_rating: 80, season_points: 15, is_available: false, is_watched: false },
  { id: "p4", name: "Keeper Player", position: "GK", club: "Everton", price: 400, skill_rating: 60, season_points: 8, is_available: true, is_watched: false },
];

function renderMarket(overrides: Partial<ComponentProps<typeof TransferMarket>> = {}) {
  return render(
    <TransferMarket
      players={players}
      positionFilter="ALL"
      onPositionFilterChange={jest.fn()}
      onSign={jest.fn()}
      onWatch={jest.fn()}
      onUnwatch={jest.fn()}
      budgetRemaining={0}
      {...overrides}
    />
  );
}

describe("TransferMarket", () => {
  it("shows the budget remaining readout in the panel header (#29)", () => {
    renderMarket({ budgetRemaining: 2410 });
    const header = screen.getByRole("heading", { name: /transfer market/i }).closest("div")!;
    expect(header).toHaveTextContent("$2,410");
  });

  it("All tab shows only available players, not owned ones", () => {
    renderMarket();
    expect(screen.getByText("Cheap Player")).toBeInTheDocument();
    expect(screen.queryByText("Owned Player")).not.toBeInTheDocument();
  });

  it("Watchlist tab shows only watched, available players", async () => {
    renderMarket();
    await userEvent.click(screen.getByRole("tab", { name: /watchlist/i }));
    expect(screen.getByText("Pricey Player")).toBeInTheDocument();
    expect(screen.queryByText("Cheap Player")).not.toBeInTheDocument();
  });

  it("sorting by price descending puts the most expensive player first", async () => {
    renderMarket();
    await userEvent.click(screen.getByRole("columnheader", { name: /price/i }));
    await userEvent.click(screen.getByRole("columnheader", { name: /price/i })); // second click = descending
    const rows = screen.getAllByRole("row").slice(1); // skip header row
    expect(rows[0]).toHaveTextContent("Pricey Player");
  });

  it("clicking the star toggles watch state via the correct callback", async () => {
    const onWatch = jest.fn();
    const onUnwatch = jest.fn();
    renderMarket({ onWatch, onUnwatch });
    await userEvent.click(screen.getByLabelText(/watch cheap player/i));
    expect(onWatch).toHaveBeenCalledWith("p1");
    expect(onUnwatch).not.toHaveBeenCalled();
  });

  it("the active position filter narrows the list to that position only", () => {
    renderMarket({ positionFilter: "GK" as PositionFilter });
    expect(screen.getByText("Keeper Player")).toBeInTheDocument();
    expect(screen.queryByText("Cheap Player")).not.toBeInTheDocument();
  });

  it("the All position filter is active by default and shows every position", () => {
    renderMarket();
    expect(screen.getByRole("button", { name: /^all positions$/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Cheap Player")).toBeInTheDocument();
    expect(screen.getByText("Keeper Player")).toBeInTheDocument();
  });

  it("clicking a position chip reports the new filter via onPositionFilterChange", async () => {
    const onPositionFilterChange = jest.fn();
    renderMarket({ onPositionFilterChange });
    await userEvent.click(screen.getByRole("button", { name: /^gk$/i }));
    expect(onPositionFilterChange).toHaveBeenCalledWith("GK");
  });
});
