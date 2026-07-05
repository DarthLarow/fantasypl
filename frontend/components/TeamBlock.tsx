"use client";

import { useState } from "react";
import { FORMATIONS, SQUAD_QUOTAS, startingSlotsForPosition } from "@/lib/types";
import type { Position, Squad, SquadPlayer, StandingsEntry } from "@/lib/types";

interface TeamBlockProps {
  managers: StandingsEntry[];
  selectedManagerId: string;
  onSelectManager: (id: string) => void;
  squad: Squad;
  isOwnSquad: boolean;
  onSetFormation: (formation: string) => Promise<void>;
  onSetCaptain: (playerId: string) => Promise<void>;
  onRotate: (playerIn: string, playerOut: string) => Promise<void>;
  onRelease: (playerId: string) => Promise<void>;
  onEmptySlotClick?: (position: Position, isStarting: boolean) => void;
}

const POSITION_ORDER: Position[] = ["GK", "DEF", "MID", "FWD"];
const HUMAN_MANAGER_ID = "default";

const POSITION_BG: Record<Position, string> = {
  GK: "bg-pos-gk",
  DEF: "bg-pos-def",
  MID: "bg-pos-mid",
  FWD: "bg-pos-fwd",
};

function PlayerCard({
  player,
  isCaptain,
  isOwnSquad,
  draggable,
  onClick,
  onDragStart,
  onDragOver,
  onDragLeave,
  onDrop,
  isDragOver,
  isDragInvalid,
  onRelease,
}: {
  player: SquadPlayer;
  isCaptain: boolean;
  isOwnSquad: boolean;
  draggable?: boolean;
  onClick?: () => void;
  onDragStart?: (e: React.DragEvent) => void;
  onDragOver?: (e: React.DragEvent) => void;
  onDragLeave?: () => void;
  onDrop?: (e: React.DragEvent) => void;
  isDragOver?: boolean;
  isDragInvalid?: boolean;
  onRelease?: () => void;
}) {
  const clickable = isOwnSquad && player.is_starting && onClick;

  return (
    <div
      data-testid="squad-player-card"
      data-position={player.position}
      data-starting={player.is_starting}
      draggable={draggable}
      onClick={clickable ? onClick : undefined}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      className={`relative w-[158px] bg-surface border rounded-lg shadow-md transition-shadow ${
        clickable ? "cursor-pointer" : draggable ? "cursor-grab active:cursor-grabbing" : ""
      } ${
        isDragOver
          ? isDragInvalid
            ? "ring-2 ring-negative"
            : "ring-2 ring-accent"
          : "border-border"
      }`}
    >
      {isCaptain && (
        <span className="absolute -top-2.5 -right-2 w-[26px] h-[26px] rounded-full bg-accent text-text-on-accent border-2 border-text-inverse shadow-accent inline-flex items-center justify-center font-display font-black text-sm z-10">
          C
        </span>
      )}
      {isOwnSquad && onRelease && (
        <button
          type="button"
          aria-label={`Release ${player.name}`}
          onClick={(e) => {
            e.stopPropagation();
            onRelease();
          }}
          className="absolute top-1 left-1 z-10 w-5 h-5 rounded-full bg-overlay-white-16 text-text-on-brand hover:bg-negative hover:text-text-inverse inline-flex items-center justify-center text-xs leading-none transition-colors"
        >
          ✕
        </button>
      )}
      <div
        className={`pr-3 py-2 flex flex-col gap-0.5 text-text-on-brand rounded-t-lg overflow-hidden ${POSITION_BG[player.position]} ${
          isOwnSquad && onRelease ? "pl-7" : "pl-3"
        }`}
      >
        <span className="font-display font-bold text-xs uppercase tracking-tight truncate" title={player.name}>
          {player.name}
        </span>
        <span className="font-mono text-[length:var(--text-2xs)] opacity-80 truncate" title={player.club}>
          {player.club}
        </span>
      </div>
      <div className="p-3 flex items-end justify-between gap-2">
        <span className="font-mono text-xs text-text-secondary [font-feature-settings:var(--num-features)]">
          ${player.price.toLocaleString("en-US")}
        </span>
        <span className="font-mono text-[length:var(--text-2xs)] text-text-muted uppercase">{player.position}</span>
      </div>
    </div>
  );
}

function PlaceholderCard({
  position,
  isStarting,
  clickable,
  onClick,
}: {
  position: Position;
  isStarting: boolean;
  clickable: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      data-testid="squad-placeholder-card"
      data-position={position}
      data-starting={isStarting}
      disabled={!clickable}
      aria-label={`Empty ${isStarting ? "starting" : "bench"} ${position} slot`}
      onClick={clickable ? onClick : undefined}
      className={`w-[158px] py-6 rounded-lg border-2 border-dashed flex flex-col items-center justify-center gap-1 transition-colors ${
        clickable
          ? "bg-accent-tint border-accent text-accent cursor-pointer hover:bg-accent hover:text-text-on-accent"
          : "bg-surface border-border-strong text-text-muted cursor-default"
      }`}
    >
      <span className="font-display font-black text-2xl leading-none">+</span>
      <span className="font-mono text-[length:var(--text-2xs)] uppercase tracking-wide">{position} slot</span>
    </button>
  );
}

export function TeamBlock({
  managers,
  selectedManagerId,
  onSelectManager,
  squad,
  isOwnSquad,
  onSetFormation,
  onSetCaptain,
  onRotate,
  onRelease,
  onEmptySlotClick,
}: TeamBlockProps) {
  const [dragOverPlayerId, setDragOverPlayerId] = useState<string | null>(null);
  const [dragInvalid, setDragInvalid] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [orderedPlayerIds, setOrderedPlayerIds] = useState<string[]>([]);

  // Squad membership order has no server-side meaning (planning/PLAN.md has
  // no "slot" field) — orderedPlayerIds is a purely cosmetic, client-side
  // display order so a starting-XI drag-swap (e.g. flipping two wingers'
  // flanks) can persist across re-renders. Filtering to ids still present in
  // the current squad and appending any new ones keeps this safe across
  // squad changes and manager switches without an explicit reset effect.
  const currentIds = squad.players.map((p) => p.id);
  const currentIdSet = new Set(currentIds);
  const orderedIds = [
    ...orderedPlayerIds.filter((id) => currentIdSet.has(id)),
    ...currentIds.filter((id) => !orderedPlayerIds.includes(id)),
  ];

  // Fixed tab order — human manager first, then bots alphabetically by
  // name — independent of the rank-based order the `managers` (standings)
  // prop arrives in, so tabs don't visibly reshuffle as points change (#27).
  const orderedManagers = managers.slice().sort((a, b) => {
    if (a.manager_id === HUMAN_MANAGER_ID) return -1;
    if (b.manager_id === HUMAN_MANAGER_ID) return 1;
    return a.name.localeCompare(b.name);
  });
  const orderedPlayers = orderedIds
    .map((id) => squad.players.find((p) => p.id === id))
    .filter((p): p is SquadPlayer => !!p);

  const starters = orderedPlayers.filter((p) => p.is_starting);
  const bench = orderedPlayers.filter((p) => !p.is_starting);

  const handleCaptainClick = async (playerId: string) => {
    setError(null);
    try {
      await onSetCaptain(playerId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not set captain.");
    }
  };

  const handleFormationChange = async (formation: string) => {
    setError(null);
    try {
      await onSetFormation(formation);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change formation.");
    }
  };

  const handleRelease = async (playerId: string) => {
    setError(null);
    try {
      await onRelease(playerId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not release player.");
    }
  };

  const handleDragStart = (e: React.DragEvent, playerId: string) => {
    e.dataTransfer.setData("text/plain", playerId);
  };

  const handleDragOver = (e: React.DragEvent, target: SquadPlayer) => {
    if (!isOwnSquad) return;
    const draggedId = e.dataTransfer.getData("text/plain");
    const dragged = orderedPlayers.find((p) => p.id === draggedId);
    // dataTransfer isn't readable during dragover in all browsers, so fall
    // back to allowing the drop and letting handleDrop validate for real —
    // this local check is just for the visual same-position highlight.
    e.preventDefault();
    setDragOverPlayerId(target.id);
    setDragInvalid(dragged ? dragged.position !== target.position : false);
  };

  const handleDrop = async (e: React.DragEvent, target: SquadPlayer) => {
    e.preventDefault();
    setDragOverPlayerId(null);
    const draggedId = e.dataTransfer.getData("text/plain");
    const dragged = orderedPlayers.find((p) => p.id === draggedId);
    if (!dragged || dragged.id === target.id || dragged.position !== target.position) {
      return; // invalid drop target — no API call, per spec
    }

    if (dragged.is_starting === target.is_starting) {
      // Same starting/bench status: a purely cosmetic slot swap (e.g.
      // flipping two starting wingers' flanks) — no squad composition
      // change, so no API call, just reorder how they render.
      //
      // Base this on `orderedIds` (already reconciled against the *current*
      // squad.players above), not the raw `orderedPlayerIds` state — after an
      // earlier swap populates that state, a later sign/release can replace
      // one of the swapped pair with a new id the stale state doesn't know
      // about, silently no-opping every future swap involving it (#22).
      const a = orderedIds.indexOf(dragged.id);
      const b = orderedIds.indexOf(target.id);
      if (a !== -1 && b !== -1) {
        const next = [...orderedIds];
        [next[a], next[b]] = [next[b], next[a]];
        setOrderedPlayerIds(next);
      }
      return;
    }

    const benchPlayer = dragged.is_starting ? target : dragged;
    const starterPlayer = dragged.is_starting ? dragged : target;
    setError(null);
    try {
      await onRotate(benchPlayer.id, starterPlayer.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rotate players.");
    }
  };

  const handleEmptySlotClick = (position: Position, isStarting: boolean) => {
    if (!isOwnSquad) return;
    onEmptySlotClick?.(position, isStarting);
  };

  return (
    <section className="bg-surface rounded-xl border border-border shadow-md overflow-hidden">
      <div className="p-4 flex flex-col gap-4 border-b border-border-muted">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Manager">
          {orderedManagers.map((manager) => {
            const label = manager.manager_id === HUMAN_MANAGER_ID ? "My Team" : manager.name;
            const isActive = manager.manager_id === selectedManagerId;
            return (
              <button
                key={manager.manager_id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => onSelectManager(manager.manager_id)}
                className={`px-4 py-2 rounded-md text-sm font-semibold transition-colors ${
                  isActive
                    ? "bg-brand-tint text-brand border border-brand-tint-2"
                    : "text-text-secondary border border-transparent hover:bg-bg-subtle"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>

        {!isOwnSquad && (
          <p role="note" className="text-xs text-text-muted italic">
            Read-only — you can only manage your own squad.
          </p>
        )}

        <div className="flex items-center justify-between gap-4 flex-wrap">
          {isOwnSquad ? (
            <label className="flex items-center gap-2 text-sm text-text-secondary">
              Formation
              <select
                aria-label="Formation"
                value={squad.formation}
                onChange={(e) => handleFormationChange(e.target.value)}
                className="border border-border-strong rounded-md px-3 py-1.5 text-sm font-semibold text-brand bg-surface"
              >
                {FORMATIONS.map((formation) => (
                  <option key={formation} value={formation}>
                    {formation}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <span className="text-sm font-semibold text-text-secondary">
              Formation: {squad.formation}
            </span>
          )}
          <span className="font-mono text-sm text-text-secondary">
            Budget: ${squad.budget_remaining.toLocaleString("en-US")}
          </span>
        </div>
        {error && <p className="text-xs text-negative">{error}</p>}
      </div>

      {/* Pitch + Bench — one flush background gradient from pitch green into
          the bench's lavender, so there's no white gap or hard seam at the
          boundary, and the section's bottom edge is always a uniform color
          regardless of squad/bench size (previously the bench had its own
          margin, leaving the outer white surface showing on three sides). */}
      <div
        className="p-6 flex flex-col gap-6"
        style={{
          background:
            "linear-gradient(180deg, var(--pitch-turf-a) 0%, var(--pitch-turf-a) 60%, var(--surface-sunken) 100%)",
        }}
      >
        <div className="flex flex-col gap-4">
          {POSITION_ORDER.map((position) => {
            const rowPlayers = starters.filter((p) => p.position === position);
            const emptySlots = Math.max(0, startingSlotsForPosition(squad.formation, position) - rowPlayers.length);
            return (
              <div key={position} className="flex justify-center gap-3 flex-wrap">
                {rowPlayers.map((player) => (
                  <PlayerCard
                    key={player.id}
                    player={player}
                    isCaptain={player.id === squad.captain_player_id}
                    isOwnSquad={isOwnSquad}
                    onClick={() => handleCaptainClick(player.id)}
                    draggable={isOwnSquad}
                    onDragStart={(e) => handleDragStart(e, player.id)}
                    onDragOver={(e) => handleDragOver(e, player)}
                    onDragLeave={() => setDragOverPlayerId(null)}
                    onDrop={(e) => handleDrop(e, player)}
                    isDragOver={dragOverPlayerId === player.id}
                    isDragInvalid={dragOverPlayerId === player.id && dragInvalid}
                    onRelease={() => handleRelease(player.id)}
                  />
                ))}
                {Array.from({ length: emptySlots }, (_, i) => (
                  <PlaceholderCard
                    key={`starting-ph-${position}-${i}`}
                    position={position}
                    isStarting={true}
                    clickable={isOwnSquad}
                    onClick={() => handleEmptySlotClick(position, true)}
                  />
                ))}
              </div>
            );
          })}
        </div>

        <div className="pt-4 border-t border-border-muted">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold uppercase tracking-wide text-text-muted">Bench</span>
            {isOwnSquad && (
              <span className="text-xs text-brand-soft">
                Drag a card onto a same-position player to rotate, or swap two starters to reorder
              </span>
            )}
          </div>
          <div className="flex gap-3 flex-wrap">
            {bench.map((player) => (
              <PlayerCard
                key={player.id}
                player={player}
                isCaptain={false}
                isOwnSquad={isOwnSquad}
                draggable={isOwnSquad}
                onDragStart={(e) => handleDragStart(e, player.id)}
                onDragOver={(e) => handleDragOver(e, player)}
                onDragLeave={() => setDragOverPlayerId(null)}
                onDrop={(e) => handleDrop(e, player)}
                isDragOver={dragOverPlayerId === player.id}
                isDragInvalid={dragOverPlayerId === player.id && dragInvalid}
                onRelease={() => handleRelease(player.id)}
              />
            ))}
            {POSITION_ORDER.flatMap((position) => {
              const benchCapacity = SQUAD_QUOTAS[position] - startingSlotsForPosition(squad.formation, position);
              const filled = bench.filter((p) => p.position === position).length;
              const emptySlots = Math.max(0, benchCapacity - filled);
              return Array.from({ length: emptySlots }, (_, i) => (
                <PlaceholderCard
                  key={`bench-ph-${position}-${i}`}
                  position={position}
                  isStarting={false}
                  clickable={isOwnSquad}
                  onClick={() => handleEmptySlotClick(position, false)}
                />
              ));
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
