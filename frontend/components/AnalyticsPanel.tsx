import type { ManagerHistory, Squad, StandingsEntry } from "@/lib/types";

interface AnalyticsPanelProps {
  squad: Squad;
  standings: StandingsEntry[];
  history: ManagerHistory[];
  playerPoints: Record<string, number>;
}

const HUMAN_MANAGER_ID = "default";

// Stable per-manager line colors — brand is always the human's own line;
// the rest are assigned by manager order below, not by current rank, so a
// manager's color never changes round to round as standings reorder.
const LINE_COLORS = ["var(--brand)", "var(--accent)", "var(--positive)", "var(--caution)"];

// 5-shade scale relative to THIS squad's own point spread (#26, refined to 5
// tiers in #31): top performer vivid green, good-but-not-top light green,
// average yellow, below-average-but-not-worst light red, worst red. Falls
// back to a neutral tile when there's no data yet or every player is tied
// (no meaningful low/high to contrast).
function bandClass(points: number | undefined, minPoints: number, maxPoints: number): string {
  if (points === undefined || maxPoints === minPoints) {
    return "bg-bg-subtle border-border text-text-muted";
  }
  const ratio = (points - minPoints) / (maxPoints - minPoints);
  if (ratio >= 0.8) return "bg-positive-strong border-positive text-text-inverse"; // top — vivid green
  if (ratio >= 0.6) return "bg-positive-tint border-positive text-positive"; // good — light green
  if (ratio >= 0.4) return "bg-caution-bright border-caution text-text-primary"; // average — yellow
  if (ratio >= 0.2) return "bg-negative-tint border-negative text-negative"; // below average — light red
  return "bg-negative-strong border-negative-strong text-text-inverse"; // worst — red
}

// 5 tiers scaled to this player's price relative to the squad's priciest
// player (#26) — tile area reflects spend, independent of the point-based
// color above.
function tierRowSpan(value: number | undefined, maxValue: number): string {
  if (!value || maxValue <= 0) return "row-span-1";
  const ratio = value / maxValue;
  if (ratio >= 0.8) return "row-span-5";
  if (ratio >= 0.6) return "row-span-4";
  if (ratio >= 0.4) return "row-span-3";
  if (ratio >= 0.2) return "row-span-2";
  return "row-span-1";
}

export function AnalyticsPanel({ squad, standings, history, playerPoints }: AnalyticsPanelProps) {
  const sortedPlayers = squad.players.slice().sort((a, b) => b.price - a.price);
  const maxPlayerPrice = Math.max(0, ...squad.players.map((p) => p.price));
  const squadPointValues = squad.players.map((p) => playerPoints[p.id]).filter((v): v is number => v !== undefined);
  const minPlayerPoints = squadPointValues.length ? Math.min(...squadPointValues) : 0;
  const maxPlayerPoints = squadPointValues.length ? Math.max(...squadPointValues) : 0;
  const sortedStandings = standings.slice().sort((a, b) => b.total_points - a.total_points);

  // Human first, then bots alphabetically — a fixed order for color
  // assignment, independent of the rank-based order standings come back in.
  const orderedManagers = history.slice().sort((a, b) => {
    if (a.manager_id === HUMAN_MANAGER_ID) return -1;
    if (b.manager_id === HUMAN_MANAGER_ID) return 1;
    return a.manager_name.localeCompare(b.manager_name);
  });

  const allEntries = history.flatMap((m) => m.entries);
  const hasAnyData = allEntries.length > 0;
  const maxTotal = Math.max(1, ...allEntries.map((e) => e.total_points));
  const maxRound = Math.max(1, ...allEntries.map((e) => e.round_index));

  const W = 600;
  const H = 300;
  const padL = 44;
  const padR = 18;
  const padT = 18;
  const padB = 34;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  const xFor = (roundIndex: number) =>
    padL + (maxRound > 1 ? ((roundIndex - 1) / (maxRound - 1)) * innerW : innerW / 2);
  const yFor = (total: number) => padT + innerH - (total / maxTotal) * innerH;

  const roundTicks = Array.from({ length: maxRound }, (_, i) => i + 1);

  return (
    <section className="bg-surface rounded-xl border border-border shadow-md overflow-hidden">
      <div className="p-4 border-b border-border-muted bg-surface-alt">
        <h2 className="font-display font-bold text-lg uppercase tracking-tight text-text-primary">Analytics</h2>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1.4fr_1fr]">
        <div className="p-6 border-r border-border-muted">
          <div className="flex items-center gap-1.5 mb-3">
            <h3 className="font-display font-bold text-base uppercase tracking-tight text-text-primary">
              Squad Heatmap
            </h3>
            {/* These are each player's own raw season points (#25) — they will
                not sum to this manager's League Standings total, which only
                counts rounds a player started and doubles the captain's
                points, and stays fixed after a player is later transferred out. */}
            <span className="relative inline-flex group">
              <button
                type="button"
                aria-label="What do these points mean?"
                className="w-4 h-4 rounded-full border border-border-strong text-2xs font-mono text-text-muted flex items-center justify-center cursor-help focus:outline-none focus:ring-2 focus:ring-brand"
              >
                i
              </button>
              <span
                role="tooltip"
                className="pointer-events-none absolute left-1/2 -translate-x-1/2 bottom-full mb-2 w-56 rounded-md border border-border bg-surface p-2 text-2xs font-sans normal-case tracking-normal text-text-secondary shadow-md opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity z-10"
              >
                Personal player points — a player&apos;s final contribution to your total depends on the starting lineup and captain chosen each round.
              </span>
            </span>
          </div>
          <div className="grid grid-cols-5 auto-rows-[68px] gap-2 bg-bg-subtle border border-border rounded-lg p-3">
            {sortedPlayers.map((player) => (
              <div
                key={player.id}
                data-testid="heatmap-tile"
                className={`rounded-md border p-1.5 flex flex-col justify-between gap-0.5 overflow-hidden ${bandClass(
                  playerPoints[player.id],
                  minPlayerPoints,
                  maxPlayerPoints
                )} ${tierRowSpan(player.price, maxPlayerPrice)}`}
              >
                <span className="font-display font-bold text-2xs uppercase tracking-tight line-clamp-2">
                  {player.name}
                </span>
                <div className="flex items-end justify-between gap-2">
                  <span className="font-mono text-2xs opacity-75 truncate">${player.price.toLocaleString("en-US")}</span>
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
            {!hasAnyData ? (
              <p className="text-xs text-text-muted italic">No rounds played yet.</p>
            ) : (
              <>
                <svg
                  viewBox={`0 0 ${W} ${H}`}
                  preserveAspectRatio="none"
                  role="img"
                  aria-label="Cumulative points across rounds, one line per manager"
                  className="w-full h-auto"
                >
                  {/* Axes */}
                  <line x1={padL} y1={padT} x2={padL} y2={padT + innerH} stroke="var(--border)" strokeWidth={1} />
                  <line
                    x1={padL}
                    y1={padT + innerH}
                    x2={W - padR}
                    y2={padT + innerH}
                    stroke="var(--border)"
                    strokeWidth={1}
                  />

                  {/* Y-axis ticks (0 and max) */}
                  <text x={padL - 8} y={padT + innerH} fontSize="9" fill="var(--text-muted)" textAnchor="end" dominantBaseline="middle">
                    0
                  </text>
                  <text x={padL - 8} y={padT} fontSize="9" fill="var(--text-muted)" textAnchor="end" dominantBaseline="middle">
                    {maxTotal}
                  </text>
                  <text
                    x={12}
                    y={padT + innerH / 2}
                    fontSize="9"
                    fill="var(--text-muted)"
                    textAnchor="middle"
                    transform={`rotate(-90 12 ${padT + innerH / 2})`}
                  >
                    Points
                  </text>

                  {/* X-axis ticks (round numbers) */}
                  {roundTicks.map((r) => (
                    <text
                      key={r}
                      x={xFor(r)}
                      y={padT + innerH + 14}
                      fontSize="9"
                      fill="var(--text-muted)"
                      textAnchor="middle"
                    >
                      {r}
                    </text>
                  ))}
                  <text x={padL + innerW / 2} y={H - 4} fontSize="9" fill="var(--text-muted)" textAnchor="middle">
                    Round
                  </text>

                  {orderedManagers.map((manager, index) => {
                    const color = LINE_COLORS[index % LINE_COLORS.length];
                    const linePoints = manager.entries.map((e) => ({
                      x: xFor(e.round_index),
                      y: yFor(e.total_points),
                      round: e.round_index,
                    }));
                    const polyline = linePoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
                    return (
                      <g key={manager.manager_id}>
                        <polyline
                          points={polyline}
                          fill="none"
                          stroke={color}
                          strokeWidth={2.5}
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                        {linePoints.map((p) => (
                          <circle key={p.round} cx={p.x} cy={p.y} r={3.5} fill={color} stroke="var(--surface)" strokeWidth={1.5} />
                        ))}
                      </g>
                    );
                  })}
                </svg>

                <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2" aria-label="Chart legend">
                  {orderedManagers.map((manager, index) => (
                    <span key={manager.manager_id} className="inline-flex items-center gap-1.5 text-2xs font-mono text-text-secondary">
                      <span
                        className="w-2.5 h-2.5 rounded-full inline-block flex-none"
                        style={{ backgroundColor: LINE_COLORS[index % LINE_COLORS.length] }}
                      />
                      {manager.manager_name}
                    </span>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
