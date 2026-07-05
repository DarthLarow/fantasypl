import type { Fixture, PlayerSummary, RoundEvent, RoundState } from "@/lib/types";

interface LiveMatchesProps {
  fixtures: Fixture[];
  events: RoundEvent[];
  players: PlayerSummary[];
  roundPhase: RoundState["phase"];
}

const EVENT_LABEL: Record<RoundEvent["event_type"], string> = {
  goal: "Goal",
  assist: "Assist",
  clean_sheet: "Clean Sheet",
  yellow_card: "Yellow",
  red_card: "Red",
  save: "Save",
};

const EVENT_BADGE_CLASS: Record<RoundEvent["event_type"], string> = {
  goal: "bg-positive-tint text-positive",
  assist: "bg-brand-tint text-brand",
  clean_sheet: "bg-positive-tint text-positive",
  yellow_card: "bg-caution-tint text-caution",
  red_card: "bg-negative-tint text-negative",
  save: "bg-bg-subtle text-text-secondary",
};

function clubOf(players: PlayerSummary[], playerId: string): string | undefined {
  return players.find((p) => p.id === playerId)?.club;
}

function scoreFor(fixture: Fixture, events: RoundEvent[], players: PlayerSummary[]) {
  let home = 0;
  let away = 0;
  for (const event of events) {
    if (event.event_type !== "goal") continue;
    const club = clubOf(players, event.player_id);
    if (club === fixture.club_a) home += 1;
    else if (club === fixture.club_b) away += 1;
  }
  return { home, away };
}

export function LiveMatches({ fixtures, events, players, roundPhase }: LiveMatchesProps) {
  const feed = events.slice().reverse();

  return (
    <section className="bg-surface rounded-xl border border-border shadow-md overflow-hidden">
      <div className="p-4 border-b border-border-muted bg-surface-alt">
        <h2 className="font-display font-bold text-lg uppercase tracking-tight text-text-primary">
          Live Matches
        </h2>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1.6fr_1fr] gap-0">
        <div className="p-6 grid grid-cols-1 sm:grid-cols-2 gap-4 border-r border-border-muted">
          {fixtures.map((fixture, index) => {
            const { home, away } = scoreFor(fixture, events, players);
            return (
              <article
                key={`${fixture.club_a}-${fixture.club_b}-${index}`}
                data-testid="match-card"
                className="bg-surface border border-border rounded-lg shadow-sm overflow-hidden"
              >
                <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 p-4">
                  <span className="font-display font-bold text-sm uppercase tracking-tight text-text-primary truncate">
                    {fixture.club_a}
                  </span>
                  <span className="font-display font-black text-2xl text-text-primary [font-feature-settings:var(--num-features)]">
                    {home} – {away}
                  </span>
                  <span className="font-display font-bold text-sm uppercase tracking-tight text-text-primary text-right truncate">
                    {fixture.club_b}
                  </span>
                </div>
                {roundPhase === "live_round" && (
                  <div className="flex items-center justify-center gap-1.5 pb-3">
                    <span className="w-1.5 h-1.5 rounded-full bg-negative pulse-dot" />
                    <span className="font-mono text-2xs font-bold uppercase tracking-wider text-negative">Live</span>
                  </div>
                )}
                {roundPhase === "results" && (
                  <div className="flex items-center justify-center pb-3">
                    <span className="font-mono text-2xs font-bold uppercase tracking-wider text-text-muted bg-bg-subtle rounded-full px-2 py-0.5">
                      FT
                    </span>
                  </div>
                )}
              </article>
            );
          })}
        </div>

        <aside className="p-6 bg-surface-alt flex flex-col gap-3 min-w-0">
          <div className="flex items-center justify-between">
            <span className="font-mono text-2xs uppercase tracking-wider text-text-muted">
              Event feed · newest first
            </span>
            <span className="font-display font-bold text-sm text-brand">{events.length} events</span>
          </div>
          {/* Fixed height from the very first render — not a max-height that
              grows with the event count — so the block (and everything
              below it) doesn't shift as events stream in during the round. */}
          <div className="h-[420px] overflow-y-auto">
            {feed.length === 0 ? (
              <p className="h-full flex items-center justify-center text-xs text-text-muted italic text-center border border-dashed border-border-strong rounded-md bg-surface">
                Waiting for kick-off
              </p>
            ) : (
              <ul className="flex flex-col gap-2">
                {feed.map((event, index) => (
                  <li
                    key={`${event.player_id}-${event.minute}-${index}`}
                    className="grid grid-cols-[44px_1fr_auto] items-center gap-3 p-3 bg-surface border border-border rounded-md"
                  >
                    <span className="font-mono font-semibold text-xs text-text-muted bg-bg-subtle rounded-sm text-center py-0.5">
                      {event.minute}&apos;
                    </span>
                    <span className="font-display font-bold text-sm uppercase tracking-tight text-text-primary truncate">
                      {event.player_name}
                    </span>
                    <span
                      className={`font-mono text-2xs uppercase tracking-wide px-2 py-0.5 rounded-full ${EVENT_BADGE_CLASS[event.event_type]}`}
                    >
                      {EVENT_LABEL[event.event_type]}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </div>
    </section>
  );
}
