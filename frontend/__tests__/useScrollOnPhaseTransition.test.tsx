import { render } from "@testing-library/react";
import { useRef } from "react";
import { useScrollOnPhaseTransition } from "@/hooks/useScrollOnPhaseTransition";
import type { RoundState } from "@/lib/types";

function Harness({ phase }: { phase: RoundState["phase"] }) {
  const liveMatchesRef = useRef<HTMLDivElement>(null);
  const analyticsRef = useRef<HTMLDivElement>(null);
  useScrollOnPhaseTransition(phase, liveMatchesRef, analyticsRef);
  return (
    <div>
      <div ref={liveMatchesRef} data-testid="live" />
      <div ref={analyticsRef} data-testid="analytics" />
    </div>
  );
}

describe("useScrollOnPhaseTransition (#11)", () => {
  beforeEach(() => {
    // jsdom doesn't implement scrollIntoView at all, so it must be stubbed
    // before it can be spied on.
    Element.prototype.scrollIntoView = jest.fn();
  });

  it("does not scroll on initial mount", () => {
    render(<Harness phase="planning" />);
    expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
  });

  it("scrolls to Live Matches only once the phase has actually settled to live_round", () => {
    const { rerender, getByTestId } = render(<Harness phase="planning" />);
    rerender(<Harness phase="live_round" />);
    const spy = Element.prototype.scrollIntoView as jest.Mock;
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy.mock.instances[0]).toBe(getByTestId("live"));
  });

  it("scrolls to Analytics once the phase has actually settled to results", () => {
    const { rerender, getByTestId } = render(<Harness phase="live_round" />);
    rerender(<Harness phase="results" />);
    const spy = Element.prototype.scrollIntoView as jest.Mock;
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy.mock.instances[0]).toBe(getByTestId("analytics"));
  });

  it("does not scroll for an unrelated transition (results -> next round's planning)", () => {
    const { rerender } = render(<Harness phase="results" />);
    rerender(<Harness phase="planning" />);
    expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
  });
});
