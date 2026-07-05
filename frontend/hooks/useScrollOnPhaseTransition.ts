"use client";

import { useEffect, useRef, type RefObject } from "react";
import type { RoundState } from "@/lib/types";

// Scrolls only after the *new* phase has actually committed to the DOM,
// rather than firing the moment a transition is requested (the previous
// approach) — see KNOWN_ISSUES.md #11. Firing before the transition's own
// `await` resolves targets a still-pre-transition layout right as that same
// transition is about to reflow the page (new phase badges, unlocked/locked
// squad controls, etc.), racing the scroll animation against a moving
// target. Keying off the committed `phase` in an effect guarantees the
// layout has already settled before we calculate where to scroll.
export function useScrollOnPhaseTransition(
  phase: RoundState["phase"] | undefined,
  liveMatchesRef: RefObject<HTMLElement | null>,
  analyticsRef: RefObject<HTMLElement | null>
) {
  const previousPhaseRef = useRef<RoundState["phase"] | null>(null);

  useEffect(() => {
    const previousPhase = previousPhaseRef.current;
    previousPhaseRef.current = phase ?? null;
    if (!phase || previousPhase === null) return;

    if (previousPhase === "planning" && phase === "live_round") {
      liveMatchesRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (previousPhase === "live_round" && phase === "results") {
      analyticsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [phase, liveMatchesRef, analyticsRef]);
}
