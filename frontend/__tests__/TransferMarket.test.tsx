import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TransferMarket } from "@/components/TransferMarket";
import type { PlayerSummary } from "@/lib/types";

const players: PlayerSummary[] = [
  { id: "p1", name: "Cheap Player", position: "MID", club: "Chelsea", price: 500, skill_rating: 70, season_points: 20, is_available: true, is_watched: false },
  { id: "p2", name: "Pricey Player", position: "MID", club: "Arsenal", price: 1200, skill_rating: 90, season_points: 5, is_available: true, is_watched: true },
  { id: "p3", name: "Owned Player", position: "MID", club: "Liverpool", price: 800, skill_rating: 80, season_points: 15, is_available: false, is_watched: false },
];

describe("TransferMarket", () => {
  it("All tab shows only available players, not owned ones", () => {
    render(<TransferMarket players={players} onSign={jest.fn()} onWatch={jest.fn()} onUnwatch={jest.fn()} />);
    expect(screen.getByText("Cheap Player")).toBeInTheDocument();
    expect(screen.queryByText("Owned Player")).not.toBeInTheDocument();
  });

  it("Watchlist tab shows only watched, available players", async () => {
    render(<TransferMarket players={players} onSign={jest.fn()} onWatch={jest.fn()} onUnwatch={jest.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: /watchlist/i }));
    expect(screen.getByText("Pricey Player")).toBeInTheDocument();
    expect(screen.queryByText("Cheap Player")).not.toBeInTheDocument();
  });

  it("sorting by price descending puts the most expensive player first", async () => {
    render(<TransferMarket players={players} onSign={jest.fn()} onWatch={jest.fn()} onUnwatch={jest.fn()} />);
    await userEvent.click(screen.getByRole("columnheader", { name: /price/i }));
    await userEvent.click(screen.getByRole("columnheader", { name: /price/i })); // second click = descending
    const rows = screen.getAllByRole("row").slice(1); // skip header row
    expect(rows[0]).toHaveTextContent("Pricey Player");
  });

  it("clicking the star toggles watch state via the correct callback", async () => {
    const onWatch = jest.fn();
    const onUnwatch = jest.fn();
    render(<TransferMarket players={players} onSign={jest.fn()} onWatch={onWatch} onUnwatch={onUnwatch} />);
    await userEvent.click(screen.getByLabelText(/watch cheap player/i));
    expect(onWatch).toHaveBeenCalledWith("p1");
    expect(onUnwatch).not.toHaveBeenCalled();
  });
});
