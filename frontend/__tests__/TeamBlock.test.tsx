import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TeamBlock } from "@/components/TeamBlock";
import type { Squad, StandingsEntry } from "@/lib/types";

const squad: Squad = {
  manager_id: "default", formation: "4-4-2", budget_remaining: 500,
  captain_player_id: "p1",
  players: [
    { id: "p1", name: "Starter One", position: "MID", club: "Arsenal", price: 900, skill_rating: 88, is_starting: true },
    { id: "p2", name: "Bench One", position: "MID", club: "Chelsea", price: 500, skill_rating: 74, is_starting: false },
  ],
};

const dndSquad: Squad = {
  manager_id: "default", formation: "4-4-2", budget_remaining: 500,
  captain_player_id: null,
  players: [
    { id: "s1", name: "Left Winger", position: "MID", club: "Arsenal", price: 800, skill_rating: 85, is_starting: true },
    { id: "s2", name: "Right Winger", position: "MID", club: "Chelsea", price: 750, skill_rating: 84, is_starting: true },
    { id: "b1", name: "Bench Mid", position: "MID", club: "Liverpool", price: 400, skill_rating: 70, is_starting: false },
    { id: "b2", name: "Bench Def", position: "DEF", club: "Everton", price: 400, skill_rating: 65, is_starting: false },
  ],
};

function makeDataTransfer() {
  const store: Record<string, string> = {};
  return {
    setData: (key: string, value: string) => {
      store[key] = value;
    },
    getData: (key: string) => store[key] ?? "",
  };
}

function cardFor(name: string) {
  return screen.getByText(name).closest("[data-testid='squad-player-card']") as HTMLElement;
}

const managers: StandingsEntry[] = [
  { manager_id: "default", name: "You", is_bot: false, budget_remaining: 500, total_points: 10 },
  { manager_id: "bot-1", name: 'Micah "Big Spender" Richards', is_bot: true, budget_remaining: 100, total_points: 8 },
];

describe("TeamBlock", () => {
  it("keeps manager tabs in a fixed order (My Team first, then bots stable) regardless of standings rank (#27)", () => {
    const rankSorted: StandingsEntry[] = [
      { manager_id: "bot-2", name: "Zed Bot", is_bot: true, budget_remaining: 100, total_points: 30 },
      { manager_id: "bot-1", name: "Ada Bot", is_bot: true, budget_remaining: 100, total_points: 20 },
      { manager_id: "default", name: "You", is_bot: false, budget_remaining: 500, total_points: 5 },
    ];
    const { rerender } = render(
      <TeamBlock
        managers={rankSorted} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    const tabs = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(tabs[0]).toBe("My Team");
    expect(tabs.slice(1)).toEqual(["Ada Bot", "Zed Bot"]);

    // Re-render with the SAME managers but reordered by rank (as if points
    // changed) — the tab order must not move.
    const reRanked: StandingsEntry[] = [
      { manager_id: "bot-1", name: "Ada Bot", is_bot: true, budget_remaining: 100, total_points: 99 },
      { manager_id: "default", name: "You", is_bot: false, budget_remaining: 500, total_points: 50 },
      { manager_id: "bot-2", name: "Zed Bot", is_bot: true, budget_remaining: 100, total_points: 1 },
    ];
    rerender(
      <TeamBlock
        managers={reRanked} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    const tabsAfter = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(tabsAfter[0]).toBe("My Team");
    expect(tabsAfter.slice(1)).toEqual(["Ada Bot", "Zed Bot"]);
  });

  it("doesn't clip the captain badge inside the card's own overflow-hidden (#20)", () => {
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    const card = cardFor("Starter One");
    expect(card.className).not.toContain("overflow-hidden");
    const badge = screen.getByText("C");
    expect(card).toContainElement(badge);
  });

  it("shows the formation selector and drag affordance for the own squad", () => {
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    expect(screen.getByRole("combobox", { name: /formation/i })).toBeInTheDocument();
  });

  it("hides the formation selector for a read-only bot squad", () => {
    render(
      <TeamBlock
        managers={managers} selectedManagerId="bot-1" onSelectManager={jest.fn()}
        squad={{ ...squad, manager_id: "bot-1" }} isOwnSquad={false}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    expect(screen.queryByRole("combobox", { name: /formation/i })).not.toBeInTheDocument();
  });

  it("calls onSetCaptain when a starting player is clicked on the own squad", async () => {
    const onSetCaptain = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={onSetCaptain} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    await userEvent.click(screen.getByText("Starter One"));
    expect(onSetCaptain).toHaveBeenCalledWith("p1");
  });

  it("calls onSelectManager when a different manager tab is clicked", async () => {
    const onSelectManager = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={onSelectManager}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
      />
    );
    await userEvent.click(screen.getByText('Micah "Big Spender" Richards'));
    expect(onSelectManager).toHaveBeenCalledWith("bot-1");
  });

  it("shows a release control on own-squad cards and calls onRelease without also triggering onSetCaptain", async () => {
    const onRelease = jest.fn();
    const onSetCaptain = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={onSetCaptain} onRotate={jest.fn()}
        onRelease={onRelease}
      />
    );
    await userEvent.click(screen.getByRole("button", { name: /release starter one/i }));
    expect(onRelease).toHaveBeenCalledWith("p1");
    expect(onSetCaptain).not.toHaveBeenCalled();
  });

  it("hides the release control for a read-only bot squad", () => {
    render(
      <TeamBlock
        managers={managers} selectedManagerId="bot-1" onSelectManager={jest.fn()}
        squad={{ ...squad, manager_id: "bot-1" }} isOwnSquad={false}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()}
        onRelease={jest.fn()}
      />
    );
    expect(screen.queryByRole("button", { name: /release/i })).not.toBeInTheDocument();
  });

  it("renders a placeholder for every empty starting-XI and bench slot", () => {
    // formation 4-4-2 needs GK 1, DEF 4, MID 4, FWD 2 starting; squad only has
    // one MID starter, so every other starting slot should show a placeholder.
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
        onEmptySlotClick={jest.fn()}
      />
    );
    expect(screen.getByLabelText(/empty starting gk slot/i)).toBeInTheDocument();
    expect(screen.getAllByLabelText(/empty starting def slot/i)).toHaveLength(4);
    // 1 of 4 MID starting slots is filled by "Starter One"
    expect(screen.getAllByLabelText(/empty starting mid slot/i)).toHaveLength(3);
    expect(screen.getAllByLabelText(/empty starting fwd slot/i)).toHaveLength(2);
    // bench capacity per position is SQUAD_QUOTAS - starting slots: GK 1, DEF 1, MID 1, FWD 1;
    // 1 of the MID bench slots is filled by "Bench One".
    expect(screen.getByLabelText(/empty bench gk slot/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/empty bench def slot/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/empty bench mid slot/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/empty bench fwd slot/i)).toBeInTheDocument();
  });

  it("clicking a starting-XI placeholder reports isStarting=true with its position", async () => {
    const onEmptySlotClick = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
        onEmptySlotClick={onEmptySlotClick}
      />
    );
    await userEvent.click(screen.getByLabelText(/empty starting gk slot/i));
    expect(onEmptySlotClick).toHaveBeenCalledWith("GK", true);
  });

  it("clicking a bench placeholder reports isStarting=false with its position", async () => {
    const onEmptySlotClick = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={squad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
        onEmptySlotClick={onEmptySlotClick}
      />
    );
    await userEvent.click(screen.getByLabelText(/empty bench def slot/i));
    expect(onEmptySlotClick).toHaveBeenCalledWith("DEF", false);
  });

  it("does not call onEmptySlotClick from a read-only bot squad's placeholders", async () => {
    const onEmptySlotClick = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="bot-1" onSelectManager={jest.fn()}
        squad={{ ...squad, manager_id: "bot-1" }} isOwnSquad={false}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={jest.fn()} onRelease={jest.fn()}
        onEmptySlotClick={onEmptySlotClick}
      />
    );
    await userEvent.click(screen.getByLabelText(/empty starting gk slot/i));
    expect(onEmptySlotClick).not.toHaveBeenCalled();
  });

  it("dragging one starting player onto another starting player of the same position reorders them without calling onRotate", () => {
    const onRotate = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={dndSquad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={onRotate} onRelease={jest.fn()}
      />
    );
    const dt = makeDataTransfer();
    fireEvent.dragStart(cardFor("Left Winger"), { dataTransfer: dt });
    fireEvent.dragOver(cardFor("Right Winger"), { dataTransfer: dt });
    fireEvent.drop(cardFor("Right Winger"), { dataTransfer: dt });

    expect(onRotate).not.toHaveBeenCalled();
    const names = screen.getAllByTestId("squad-player-card").map((c) => c.textContent);
    const rightIndex = names.findIndex((n) => n?.includes("Right Winger"));
    const leftIndex = names.findIndex((n) => n?.includes("Left Winger"));
    expect(rightIndex).toBeLessThan(leftIndex);
  });

  it("dragging a starting player onto a bench player of the same position calls onRotate", () => {
    const onRotate = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={dndSquad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={onRotate} onRelease={jest.fn()}
      />
    );
    const dt = makeDataTransfer();
    fireEvent.dragStart(cardFor("Left Winger"), { dataTransfer: dt });
    fireEvent.dragOver(cardFor("Bench Mid"), { dataTransfer: dt });
    fireEvent.drop(cardFor("Bench Mid"), { dataTransfer: dt });

    expect(onRotate).toHaveBeenCalledWith("b1", "s1");
  });

  it("dragging a starting player onto a bench player of a different position does not call onRotate", () => {
    const onRotate = jest.fn();
    render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={dndSquad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={onRotate} onRelease={jest.fn()}
      />
    );
    const dt = makeDataTransfer();
    fireEvent.dragStart(cardFor("Left Winger"), { dataTransfer: dt });
    fireEvent.dragOver(cardFor("Bench Def"), { dataTransfer: dt });
    fireEvent.drop(cardFor("Bench Def"), { dataTransfer: dt });

    expect(onRotate).not.toHaveBeenCalled();
  });

  it("still reorders correctly after a sign/release replaces one of a previously-swapped pair (#22)", () => {
    const onRotate = jest.fn();
    const { rerender } = render(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={dndSquad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={onRotate} onRelease={jest.fn()}
      />
    );

    // First swap succeeds and populates the internal orderedPlayerIds state.
    const dt1 = makeDataTransfer();
    fireEvent.dragStart(cardFor("Left Winger"), { dataTransfer: dt1 });
    fireEvent.dragOver(cardFor("Right Winger"), { dataTransfer: dt1 });
    fireEvent.drop(cardFor("Right Winger"), { dataTransfer: dt1 });

    // Simulate releasing "Right Winger" and signing a brand-new starter in
    // their place — a squad prop update the swap-state reconciliation must
    // track, not just the initial empty-state fallback.
    const updatedSquad: Squad = {
      ...dndSquad,
      players: [
        dndSquad.players[0],
        { id: "s3", name: "New Winger", position: "MID", club: "Everton", price: 700, skill_rating: 80, is_starting: true },
        dndSquad.players[2],
        dndSquad.players[3],
      ],
    };
    rerender(
      <TeamBlock
        managers={managers} selectedManagerId="default" onSelectManager={jest.fn()}
        squad={updatedSquad} isOwnSquad={true}
        onSetFormation={jest.fn()} onSetCaptain={jest.fn()} onRotate={onRotate} onRelease={jest.fn()}
      />
    );

    const dt2 = makeDataTransfer();
    fireEvent.dragStart(cardFor("Left Winger"), { dataTransfer: dt2 });
    fireEvent.dragOver(cardFor("New Winger"), { dataTransfer: dt2 });
    fireEvent.drop(cardFor("New Winger"), { dataTransfer: dt2 });

    const names = screen.getAllByTestId("squad-player-card").map((c) => c.textContent);
    const newIndex = names.findIndex((n) => n?.includes("New Winger"));
    const leftIndex = names.findIndex((n) => n?.includes("Left Winger"));
    expect(newIndex).toBeLessThan(leftIndex);
  });
});
