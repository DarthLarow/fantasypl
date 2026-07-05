import type { HistoryEntry, Squad, StandingsEntry } from "@/lib/types";

interface AnalyticsPanelProps {
  squad: Squad;
  standings: StandingsEntry[];
  history: HistoryEntry[];
  playerPoints: Record<string, number>;
}

function bandClass(points: number | undefined): string {
  if (points === undefined) return "bg-bg-subtle border-border text-text-muted";
  if (points >= 8) return "bg-positive-tint border-positive text-positive-strong";
  if (points >= 4) return "bg-caution-tint border-caution text-caution";
  return "bg-negative-tint border-negative text-negative";
}

function tierRowSpan(sortedIndex: number, total: number): string {
  const third = Math.max(1, Math.ceil(total / 3));
  if (sortedIndex < third) return "row-span-3";
  if (sortedIndex < third * 2) return "row-span-2";
  return "row-span-1";
}

export function AnalyticsPanel({ squad, standings, history, playerPoints }: AnalyticsPanelProps) {
  const sortedPlayers = squad.players.slice().sort((a, b) => b.price - a.price);
  const sortedStandings = standings.slice().sort((a, b) => b.total_points - a.total_points);

  const maxTotal = Math.max(1, ...history.map((h) => h.total_points));
  const W = 600;
  const H = 300;
  const padL = 44;
  const padR = 18;
  const padT = 18;
  const padB = 30;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const points = history.map((h, i) => ({
    x: padL + (history.length > 1 ? (i / (history.length - 1)) * innerW : innerW / 2),
    y: padT + innerH - (h.total_points / maxTotal) * innerH,
    value: h.total_points,
    round: h.round_index,
  }));
  const polyline = points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  return (
    <section className="bg-surface rounded-xl border border-border shadow-md overflow-hidden">
      <div className="p-4 border-b border-border-muted bg-surface-alt">
        <h2 className="font-display font-bold text-lg uppercase tracking-tight text-text-primary">Analytics</h2>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1.4fr_1fr]">
        <div className="p-6 border-r border-border-muted">
          <h3 className="font-display font-bold text-base uppercase tracking-tight text-text-primary mb-3">
            Squad Heatmap
          </h3>
          <div className="grid grid-cols-5 auto-rows-[68px] gap-2 bg-bg-subtle border border-border rounded-lg p-3">
            {sortedPlayers.map((player, index) => (
              <div
                key={player.id}
                data-testid="heatmap-tile"
                className={`rounded-md border p-1.5 flex flex-col justify-between gap-0.5 overflow-hidden ${bandClass(
                  playerPoints[player.id]
                )} ${tierRowSpan(index, sortedPlayers.length)}`}
              >
                <span className="font-display font-bold text-2xs uppercase tracking-tight truncate">
                  {player.name}
                </span>
                <div className="flex items-end justify-between gap-2">
                  <span className="font-mono text-2xs text-text-muted truncate">${player.price.toLocaleString("en-US")}</span>
                  <span className="font-display font-black text-base [font-feature-settings:var(--num-features)] flex-none">
                    {playerPoints[player.id] ?? "–"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex flex-col">
          <div className="p-6 border-b border-border-muted">
            <h3 className="font-display font-bold text-base uppercase tracking-tight text-text-primary mb-3">
              League Standings
            </h3>
            <table className="w-full text-sm" aria-label="League standings">
              <thead>
                <tr>
                  <th className="text-right px-2 py-2 font-mono text-2xs uppercase text-text-muted">#</th>
                  <th className="text-left px-2 py-2 font-mono text-2xs uppercase text-text-muted">Manager</th>
                  <th className="text-right px-2 py-2 font-mono text-2xs uppercase text-text-muted">Total</th>
                </tr>
              </thead>
              <tbody>
                {sortedStandings.map((entry, index) => (
                  <tr key={entry.manager_id} data-testid="standings-row">
                    <td className="text-right px-2 py-2 font-display font-black text-brand">{index + 1}</td>
                    <td className="text-left px-2 py-2 font-display font-bold text-text-primary">{entry.name}</td>
                    <td className="text-right px-2 py-2 font-display font-bold text-text-primary [font-feature-settings:var(--num-features)]">
                      {entry.total_points}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="p-6">
            <h3 className="font-display font-bold text-base uppercase tracking-tight text-text-primary mb-3">
              Points History
            </h3>
            {history.length === 0 ? (
              <p className="text-xs text-text-muted italic">No rounds played yet.</p>
            ) : (
              <svg
                viewBox={`0 0 ${W} ${H}`}
                preserveAspectRatio="none"
                role="img"
                aria-label="Cumulative points across rounds"
                className="w-full h-auto"
              >
                <line
                  x1={padL}
                  y1={padT + innerH}
                  x2={W - padR}
                  y2={padT + innerH}
                  stroke="var(--border)"
                  strokeWidth={1}
                />
                <polyline points={polyline} fill="none" stroke="var(--brand)" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
                {points.map((p) => (
                  <circle key={p.round} cx={p.x} cy={p.y} r={4} fill="var(--brand)" stroke="var(--surface)" strokeWidth={2} />
                ))}
              </svg>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
