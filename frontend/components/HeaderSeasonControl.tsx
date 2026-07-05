"use client";

import { useState } from "react";
import type { RoundState, StandingsEntry } from "@/lib/types";

export type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

interface HeaderSeasonControlProps {
  round: RoundState;
  standings: StandingsEntry[];
  budgetRemaining: number;
  connectionStatus: ConnectionStatus;
  onAdvance: () => Promise<void>;
  onReset: () => Promise<void>;
}

const STEPS: { phase: RoundState["phase"]; label: string }[] = [
  { phase: "planning", label: "Planning" },
  { phase: "live_round", label: "Live Round" },
  { phase: "results", label: "Results" },
];

const ACTION_LABEL: Record<RoundState["phase"], string> = {
  planning: "Start Round",
  live_round: "Calculate Results",
  results: "Next Round",
};

const CONNECTION_COPY: Record<ConnectionStatus, { label: string; dotClass: string }> = {
  connected: { label: "Connected", dotClass: "bg-positive-strong pulse-dot" },
  reconnecting: { label: "Reconnecting", dotClass: "bg-caution-bright" },
  disconnected: { label: "Disconnected", dotClass: "bg-negative" },
};

export function HeaderSeasonControl({
  round,
  standings,
  budgetRemaining,
  connectionStatus,
  onAdvance,
  onReset,
}: HeaderSeasonControlProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const myRank = standings.findIndex((s) => s.manager_id === "default") + 1;
  const myTotalPoints =
    standings.find((s) => s.manager_id === "default")?.total_points ?? 0;

  const currentStepIndex = round.season_complete
    ? STEPS.length
    : STEPS.findIndex((s) => s.phase === round.phase);

  const handleAction = async (action: () => Promise<void>) => {
    setError(null);
    setIsSubmitting(true);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const connection = CONNECTION_COPY[connectionStatus];

  return (
    <header className="rounded-xl overflow-hidden shadow-lg border border-border">
      {/* Top bar: brand identity + live stats */}
      <div
        className="relative overflow-hidden text-text-inverse px-6 py-4"
        style={{
          background:
            "radial-gradient(120% 160% at 85% -20%, rgba(233,0,82,0.5) 0%, rgba(233,0,82,0) 55%), linear-gradient(135deg, var(--brand-deep) 0%, var(--brand) 58%, var(--brand-glow) 100%)",
        }}
      >
        <div className="relative flex items-center justify-between gap-6 flex-wrap">
          <div className="flex items-baseline gap-3">
            <span className="font-display font-black uppercase text-xl tracking-tight">
              Fantasy<span className="text-accent">PL</span>
            </span>
            <span className="hidden sm:inline text-[length:var(--text-2xs)] font-medium uppercase tracking-wide text-overlay-white-55">
              AI Fantasy Manager
            </span>
          </div>

          <div className="flex items-center gap-6 flex-wrap">
            <div
              data-testid="connection-status"
              data-status={connectionStatus}
              className="inline-flex items-center gap-2 text-[length:var(--text-2xs)] font-semibold uppercase tracking-wide bg-overlay-white-08 border border-overlay-white-16 rounded-full px-3 py-1"
            >
              <span className={`w-2 h-2 rounded-full inline-block ${connection.dotClass}`} />
              {connection.label}
            </div>

            <div className="flex flex-col gap-0.5 min-w-[84px]">
              <span className="font-mono text-[length:var(--text-2xs)] uppercase tracking-wider text-overlay-white-55">
                Budget remaining
              </span>
              <span className="font-display font-bold text-lg [font-feature-settings:var(--num-features)]">
                ${budgetRemaining.toLocaleString("en-US")}
              </span>
            </div>

            <div className="flex flex-col gap-0.5 min-w-[84px]">
              <span className="font-mono text-[length:var(--text-2xs)] uppercase tracking-wider text-overlay-white-55">
                League rank
              </span>
              <span className="font-display font-bold text-lg [font-feature-settings:var(--num-features)]">
                {myRank > 0 ? myRank : "—"}
                <span className="text-xs font-medium text-overlay-white-55"> of {standings.length}</span>
              </span>
            </div>

            <div className="flex flex-col gap-0.5 min-w-[84px]">
              <span className="font-mono text-[length:var(--text-2xs)] uppercase tracking-wider text-overlay-white-55">
                Total points
              </span>
              <span className="font-display font-bold text-lg [font-feature-settings:var(--num-features)]">
                {myTotalPoints}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Stage bar: stepper + single contextual action */}
      <div className="bg-surface border-t border-overlay-white-16 px-6 py-4">
        <div className="flex items-center justify-between gap-6 flex-wrap">
          <div className="flex items-center gap-4 flex-wrap">
            <span className="font-mono text-[length:var(--text-2xs)] font-medium uppercase tracking-wider text-text-muted">
              {round.season_complete
                ? `Round ${round.total_rounds} of ${round.total_rounds}`
                : `Round ${round.round_index} of ${round.total_rounds}`}
            </span>

            {round.season_complete && (
              <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wide px-3 py-1 rounded-full bg-positive-tint text-positive">
                Season Complete
              </span>
            )}

            <div className="flex items-center" aria-label="Round stage">
              {STEPS.map((step, index) => {
                const isDone = round.season_complete || index < currentStepIndex;
                const isCurrent = !round.season_complete && index === currentStepIndex;
                return (
                  <div key={step.phase} className="flex items-center">
                    <div
                      className={`flex items-center gap-2 px-4 py-2 rounded-full text-sm font-semibold whitespace-nowrap ${
                        isCurrent
                          ? "text-accent-strong bg-accent-tint"
                          : isDone
                            ? "text-text-secondary"
                            : "text-text-muted"
                      }`}
                    >
                      <span
                        className={`w-[22px] h-[22px] rounded-full inline-flex items-center justify-center font-mono text-[length:var(--text-2xs)] flex-none ${
                          isCurrent
                            ? "bg-accent text-text-inverse"
                            : isDone
                              ? "bg-positive-tint text-positive"
                              : "bg-bg-subtle text-text-muted"
                        }`}
                      >
                        {isDone ? "✓" : index + 1}
                      </span>
                      {step.label}
                    </div>
                    {index < STEPS.length - 1 && (
                      <div
                        className={`w-7 h-0.5 mx-1 flex-none ${
                          round.season_complete || index < currentStepIndex
                            ? "bg-positive"
                            : "bg-border-strong"
                        }`}
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex items-center gap-3">
            {error && <span className="text-xs text-negative">{error}</span>}
            {round.season_complete ? (
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => handleAction(onReset)}
                className="inline-flex items-center gap-2 font-semibold text-sm rounded-md px-5 py-3 border border-negative-tint text-negative hover:bg-negative-tint transition-colors disabled:opacity-60"
              >
                Reset Season
              </button>
            ) : (
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => handleAction(onAdvance)}
                className="inline-flex items-center gap-2 font-semibold text-sm rounded-md px-5 py-3 bg-accent text-text-on-accent shadow-accent hover:bg-accent-hover transition-colors disabled:opacity-60"
              >
                {ACTION_LABEL[round.phase]}
              </button>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
