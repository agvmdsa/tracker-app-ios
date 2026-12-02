"use client";

import { useEffect, useRef, useState } from "react";
import { config } from "@/lib/config";
import { mockFixes } from "@/lib/mock";
import type { Fix } from "@/lib/types";

export interface FixStreamState {
  data: Fix[] | null;
  /** True once the snapshot (or, in mock mode, the first sample) has arrived. */
  connected: boolean;
  error: Error | null;
  lastUpdated: Date | null;
}

/** How many fixes to keep in memory for the trail — bounds growth on a long-running tab. */
const MAX_FIXES = 500;

/** Wait before opening a new stream after the browser gave up on one: 1 s, doubling up to 30 s. */
const RETRY_BASE_MS = 1_000;
const RETRY_MAX_MS = 30_000;

/**
 * Event-driven position feed: subscribes to `GET /fixes/stream` (Server-Sent Events) instead of
 * polling `GET /fixes/recent` on an interval. When the connection drops, the browser's
 * EventSource reconnects on its own. It gives up for good, though, on an HTTP error or a CORS
 * failure (e.g. while the API redeploys, or before its CORS_ORIGINS lists this site): then this
 * opens a new one, waiting longer each time, until the stream answers again.
 */
export function useFixStream(): FixStreamState {
  const [data, setData] = useState<Fix[] | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const fixesRef = useRef<Fix[]>([]);

  useEffect(() => {
    if (config.useMock) {
      const tick = () => {
        fixesRef.current = mockFixes();
        setData(fixesRef.current);
        setConnected(true);
        setLastUpdated(new Date());
      };
      tick();
      const id = setInterval(tick, config.pollIntervalMs);
      return () => clearInterval(id);
    }

    let source: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;
    let unmounted = false;

    const connect = () => {
      const current = new EventSource(`${config.apiBaseUrl}/fixes/stream`);
      source = current;

      current.addEventListener("snapshot", (event) => {
        fixesRef.current = JSON.parse((event as MessageEvent<string>).data) as Fix[];
        attempts = 0;
        setData(fixesRef.current);
        setConnected(true);
        setError(null);
        setLastUpdated(new Date());
      });

      current.addEventListener("fix", (event) => {
        const fix = JSON.parse((event as MessageEvent<string>).data) as Fix;
        fixesRef.current = [...fixesRef.current, fix].slice(-MAX_FIXES);
        attempts = 0;
        setData(fixesRef.current);
        setConnected(true);
        setError(null);
        setLastUpdated(new Date());
      });

      current.onerror = () => {
        setConnected(false);
        setError(new Error("Lost connection to the position stream — reconnecting…"));
        // While the browser is retrying by itself (CONNECTING), leave it be. CLOSED means it gave
        // up: only a new EventSource brings the stream back.
        if (current.readyState !== EventSource.CLOSED || unmounted) return;
        current.close();
        const delay = Math.min(RETRY_BASE_MS * 2 ** attempts, RETRY_MAX_MS);
        attempts += 1;
        retryTimer = setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      unmounted = true;
      clearTimeout(retryTimer);
      source?.close();
    };
  }, []);

  return { data, connected, error, lastUpdated };
}
