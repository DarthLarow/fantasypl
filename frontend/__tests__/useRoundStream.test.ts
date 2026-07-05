import { renderHook, act } from "@testing-library/react";
import { useRoundStream } from "@/hooks/useRoundStream";

class MockEventSource {
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public url: string) {
    MockEventSource.instances.push(this);
  }
  static instances: MockEventSource[] = [];
  close() {}
}

beforeEach(() => {
  MockEventSource.instances = [];
  // @ts-expect-error test override
  global.EventSource = MockEventSource;
});

describe("useRoundStream", () => {
  it("starts disconnected and becomes connected on open", () => {
    const { result } = renderHook(() => useRoundStream());
    expect(result.current.connectionStatus).not.toBe("connected");

    act(() => {
      MockEventSource.instances[0].onopen?.();
    });
    expect(result.current.connectionStatus).toBe("connected");
  });

  it("appends parsed events as messages arrive", () => {
    const { result } = renderHook(() => useRoundStream());
    const event = { player_id: "p1", player_name: "Saka", event_type: "goal", points: 4, minute: 23, occurred_at: "now" };

    act(() => {
      MockEventSource.instances[0].onmessage?.({ data: JSON.stringify(event) } as MessageEvent);
    });

    expect(result.current.events).toEqual([event]);
  });

  it("reports reconnecting on an error", () => {
    const { result } = renderHook(() => useRoundStream());
    act(() => {
      MockEventSource.instances[0].onerror?.();
    });
    expect(result.current.connectionStatus).toBe("reconnecting");
  });

  it("clears accumulated events when resetEvents is called", () => {
    const { result } = renderHook(() => useRoundStream());
    const event = { player_id: "p1", player_name: "Saka", event_type: "goal", points: 4, minute: 23, occurred_at: "now" };

    act(() => {
      MockEventSource.instances[0].onmessage?.({ data: JSON.stringify(event) } as MessageEvent);
    });
    expect(result.current.events).toEqual([event]);

    act(() => {
      result.current.resetEvents();
    });
    expect(result.current.events).toEqual([]);
  });
});
