"use client";

import { useCallback, useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import type { RoundEvent } from "@/lib/types";

type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

export function useRoundStream() {
  const [events, setEvents] = useState<RoundEvent[]>([]);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("disconnected");

  useEffect(() => {
    const source = new EventSource(`${API_BASE}/stream/round`);

    source.onopen = () => setConnectionStatus("connected");
    source.onerror = () => setConnectionStatus("reconnecting");
    source.onmessage = (ev: MessageEvent) => {
      const parsed: RoundEvent = JSON.parse(ev.data);
      setEvents((prev) => [...prev, parsed]);
    };

    return () => source.close();
  }, []);

  const resetEvents = useCallback(() => setEvents([]), []);

  return { events, connectionStatus, resetEvents };
}
