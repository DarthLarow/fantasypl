"use client";

import { useEffect, useState } from "react";
import type { RoundEvent } from "@/lib/types";

type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

export function useRoundStream() {
  const [events, setEvents] = useState<RoundEvent[]>([]);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("disconnected");

  useEffect(() => {
    const source = new EventSource("/api/stream/round");

    source.onopen = () => setConnectionStatus("connected");
    source.onerror = () => setConnectionStatus("reconnecting");
    source.onmessage = (ev: MessageEvent) => {
      const parsed: RoundEvent = JSON.parse(ev.data);
      setEvents((prev) => [...prev, parsed]);
    };

    return () => source.close();
  }, []);

  return { events, connectionStatus };
}
