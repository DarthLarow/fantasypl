"use client";

import { useEffect, useState } from "react";
import type { PlayerSummary, Position, PositionFilter } from "@/lib/types";

interface TransferMarketProps {
  players: PlayerSummary[];
  positionFilter: PositionFilter;
  onPositionFilterChange: (filter: PositionFilter) => void;
  onSign: (playerId: string) => Promise<void>;
  onWatch: (playerId: string) => Promise<void>;
  onUnwatch: (playerId: string) => Promise<void>;
  budgetRemaining: number;
}

type Tab = "all" | "watchlist";
type SortKey = "name" | "price" | "season_points";
type SortDir = "asc" | "desc";

const POSITION_BG: Record<Position, string> = {
  GK: "bg-pos-gk",
  DEF: "bg-pos-def",
  MID: "bg-pos-mid",
  FWD: "bg-pos-fwd",
};

const POSITION_FILTERS: PositionFilter[] = ["ALL", "GK", "DEF", "MID", "FWD"];

export function TransferMarket({
  players,
  positionFilter,
  onPositionFilterChange,
  onSign,
  onWatch,
  onUnwatch,
  budgetRemaining,
}: TransferMarketProps) {
  const [tab, setTab] = useState<Tab>("all");
  const [sortKey, setSortKey] = useState<SortKey>("season_points");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [error, setError] = useState<string | null>(null);
  const [flashIds, setFlashIds] = useState<Set<string>>(new Set());
  const [prevPlayers, setPrevPlayers] = useState(players);

  // Derived-state-during-render pattern (react.dev/learn/you-might-not-need-an-effect):
  // detect point changes vs. the last-seen players prop and flag rows to flash,
  // without a setState-in-effect cascade.
  if (players !== prevPlayers) {
    const prevPoints = new Map(prevPlayers.map((p) => [p.id, p.season_points]));
    const changed = new Set<string>();
    for (const player of players) {
      const before = prevPoints.get(player.id);
      if (before !== undefined && before !== player.season_points) {
        changed.add(player.id);
      }
    }
    setPrevPlayers(players);
    if (changed.size > 0) {
      setFlashIds(changed);
    }
  }

  useEffect(() => {
    if (flashIds.size === 0) return;
    const timeout = setTimeout(() => setFlashIds(new Set()), 520);
    return () => clearTimeout(timeout);
  }, [flashIds]);

  const available = players.filter((p) => p.is_available);
  const visible = (tab === "watchlist" ? available.filter((p) => p.is_watched) : available)
    .filter((p) => positionFilter === "ALL" || p.position === positionFilter)
    .slice()
    .sort((a, b) => {
      const dir = sortDir === "asc" ? 1 : -1;
      if (sortKey === "name") return a.name.localeCompare(b.name) * dir;
      return (a[sortKey] - b[sortKey]) * dir;
    });

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const handleWatchToggle = async (player: PlayerSummary) => {
    setError(null);
    try {
      await (player.is_watched ? onUnwatch(player.id) : onWatch(player.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update watchlist.");
    }
  };

  const handleSign = async (playerId: string) => {
    setError(null);
    try {
      await onSign(playerId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign player.");
    }
  };

  const chev = (key: SortKey) => (sortKey === key ? (sortDir === "asc" ? "▴" : "▾") : "▾");
  // Active sort column gets the brand text color + a full-opacity accent
  // chevron (per design/market-block.html's .is-sorted treatment) — every
  // other column stays muted, so it's visible at a glance which column is
  // currently driving the sort.
  const headerClass = (key: SortKey) =>
    `px-4 py-3 font-mono text-2xs uppercase tracking-wider cursor-pointer select-none hover:bg-bg-subtle ${
      sortKey === key ? "text-brand" : "text-text-muted"
    }`;
  const chevClass = (key: SortKey) => (sortKey === key ? "ml-1 opacity-100 text-accent" : "ml-1 opacity-60");

  return (
    <section className="bg-surface rounded-xl border border-border shadow-md overflow-hidden">
      <div className="p-4 flex items-center gap-4 flex-wrap border-b border-border-muted bg-surface-alt">
        <h2 className="font-display font-bold text-lg uppercase tracking-tight text-text-primary">
          Transfer Market
        </h2>
        <div className="flex gap-2" role="tablist" aria-label="Market filter">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "all"}
            onClick={() => setTab("all")}
            className={`px-4 py-2 rounded-md text-sm font-semibold border transition-colors ${
              tab === "all"
                ? "bg-brand border-brand text-text-on-brand"
                : "border-border-strong text-brand hover:bg-bg-subtle"
            }`}
          >
            All <span className="font-mono text-2xs ml-1">{available.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "watchlist"}
            onClick={() => setTab("watchlist")}
            className={`px-4 py-2 rounded-md text-sm font-semibold border transition-colors ${
              tab === "watchlist"
                ? "bg-brand border-brand text-text-on-brand"
                : "border-border-strong text-brand hover:bg-bg-subtle"
            }`}
          >
            Watchlist{" "}
            <span className="font-mono text-2xs ml-1">
              {available.filter((p) => p.is_watched).length}
            </span>
          </button>
        </div>
        <div className="flex gap-1.5" role="group" aria-label="Position filter">
          {POSITION_FILTERS.map((position) => {
            const isActive = positionFilter === position;
            return (
              <button
                key={position}
                type="button"
                aria-pressed={isActive}
                onClick={() => onPositionFilterChange(position)}
                className={`px-3 py-1 rounded-md text-xs font-semibold border transition-colors ${
                  isActive
                    ? "bg-brand border-brand text-text-on-brand"
                    : "border-border-strong text-text-secondary hover:bg-bg-subtle"
                }`}
              >
                {position === "ALL" ? "All positions" : position}
              </button>
            );
          })}
        </div>
        {error && <p className="text-xs text-negative">{error}</p>}
        <div className="ml-auto flex flex-col items-end gap-0.5">
          <span className="font-mono text-[length:var(--text-2xs)] uppercase tracking-wider text-text-muted">
            Budget remaining
          </span>
          <span className="font-display font-bold text-base text-text-primary [font-feature-settings:var(--num-features)]">
            ${budgetRemaining.toLocaleString("en-US")}
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        {/* table-fixed + explicit widths on every column: without this, the
            browser recomputes optimal column widths from each tab's actual
            row content, so switching All <-> Watchlist (a different set of
            rows) visibly reflowed/jumped the whole table. */}
        <table className="w-full text-sm table-fixed" aria-label="Transfer market">
          <thead>
            <tr>
              <th
                role="columnheader"
                aria-label="Player"
                onClick={() => handleSort("name")}
                className={`w-auto text-left ${headerClass("name")}`}
              >
                Player <span className={chevClass("name")}>{chev("name")}</span>
              </th>
              <th
                role="columnheader"
                aria-label="Price"
                onClick={() => handleSort("price")}
                className={`w-24 text-right ${headerClass("price")}`}
              >
                Price <span className={chevClass("price")}>{chev("price")}</span>
              </th>
              <th
                role="columnheader"
                aria-label="Points"
                onClick={() => handleSort("season_points")}
                className={`w-24 text-right ${headerClass("season_points")}`}
              >
                Points <span className={chevClass("season_points")}>{chev("season_points")}</span>
              </th>
              <th
                role="columnheader"
                aria-label="Watchlist"
                className="w-16 text-center px-4 py-3 font-mono text-2xs uppercase tracking-wider text-text-muted"
              >
                ★
              </th>
              <th
                role="columnheader"
                aria-label="Sign"
                className="w-24 text-center px-4 py-3 font-mono text-2xs uppercase tracking-wider text-text-muted"
              >
                Sign
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-6 py-12 text-center text-text-muted text-sm">
                  {tab === "watchlist" ? "Watchlist empty" : "No players available"}
                </td>
              </tr>
            ) : (
              visible.map((player) => (
                <tr
                  key={player.id}
                  className={`border-b border-border-muted last:border-b-0 transition-colors ${
                    flashIds.has(player.id) ? "bg-positive-tint" : ""
                  }`}
                >
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <span
                        className={`w-[30px] h-[30px] rounded-sm inline-flex items-center justify-center font-display font-black text-2xs text-text-inverse flex-none ${POSITION_BG[player.position]}`}
                      >
                        {player.position}
                      </span>
                      <span className="flex flex-col gap-0.5 min-w-0">
                        <span className="font-display font-bold text-sm uppercase tracking-tight text-text-primary truncate">
                          {player.name}
                        </span>
                        <span className="font-mono text-2xs text-text-muted uppercase truncate">{player.club}</span>
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-text-primary [font-feature-settings:var(--num-features)]">
                    ${player.price.toLocaleString("en-US")}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-text-primary [font-feature-settings:var(--num-features)]">
                    {player.season_points}
                  </td>
                  <td className="px-4 py-3 text-center">
                    <button
                      type="button"
                      aria-label={`${player.is_watched ? "Unwatch" : "Watch"} ${player.name}`}
                      aria-pressed={player.is_watched}
                      onClick={() => handleWatchToggle(player)}
                      className={`w-8 h-8 inline-flex items-center justify-center rounded-full transition-colors ${
                        player.is_watched ? "bg-caution-tint text-caution" : "text-text-muted hover:bg-caution-tint hover:text-caution"
                      }`}
                    >
                      ★
                    </button>
                  </td>
                  <td className="px-4 py-3 text-center">
                    <button
                      type="button"
                      onClick={() => handleSign(player.id)}
                      className="px-3 py-1.5 rounded-md text-xs font-semibold bg-accent text-text-on-accent hover:bg-accent-hover transition-colors"
                    >
                      Sign
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
