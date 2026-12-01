import { useEffect, useRef, useState, useCallback } from "react";
import { getStoredToken } from "./api";

export interface WebSocketEvent {
  type: string;
  [key: string]: any;
}

interface UseClassroomRealtimeOptions {
  classroomId: string | null;
  onEvent?: (event: WebSocketEvent) => void;
  pollingFallbackMs?: number;
  onPoll?: () => void;
}

export function resolveWsBaseUrl(): string {
  const envWs = import.meta.env.VITE_WS_BASE_URL;
  if (envWs && envWs.trim()) {
    return envWs.trim().replace(/\/+$/, "");
  }
  const envApi = import.meta.env.VITE_API_BASE_URL;
  if (envApi && envApi.trim().startsWith("http")) {
    const wsScheme = envApi.trim().startsWith("https:") ? "wss:" : "ws:";
    const clean = envApi.trim().replace(/^https?:/, wsScheme).replace(/\/+$/, "");
    if (clean.endsWith("/api/v1")) {
      return `${clean}/ws`;
    }
    return `${clean}/api/v1/ws`;
  }
  // Default same-origin WebSocket URL
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const host = window.location.host;
  return `${protocol}//${host}/api/v1/ws`;
}

const BASE_RECONNECT_DELAY_MS = 2000;
const MAX_RECONNECT_DELAY_MS = 30000;
const MAX_PREOPEN_FAILURES = 3;
const MAX_RECONNECT_ATTEMPTS = 8;

export function isDemoPlaceholderClassroom(classroomId: string | null): boolean {
  return !classroomId || classroomId.startsWith("cls-");
}

export function computeReconnectDelayMs(attempt: number): number {
  const exp = Math.min(MAX_RECONNECT_DELAY_MS, BASE_RECONNECT_DELAY_MS * Math.pow(2, attempt));
  const jitter = Math.floor(Math.random() * 500);
  return exp + jitter;
}

export function useClassroomRealtime({
  classroomId,
  onEvent,
  pollingFallbackMs = 5000,
  onPoll,
}: UseClassroomRealtimeOptions) {
  const [isConnected, setIsConnected] = useState<boolean>(false);
  const [isReconnecting, setIsReconnecting] = useState<boolean>(false);
  const [usingFallback, setUsingFallback] = useState<boolean>(false);

  const socketRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<number | null>(null);
  const pingIntervalRef = useRef<number | null>(null);
  const pollIntervalRef = useRef<number | null>(null);
  const processedEventIdsRef = useRef<Set<string>>(new Set());
  const generationRef = useRef<number>(0);
  const reconnectAttemptsRef = useRef<number>(0);
  const preOpenFailuresRef = useRef<number>(0);

  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  const onPollRef = useRef(onPoll);
  onPollRef.current = onPoll;

  const clearTimers = useCallback(() => {
    if (reconnectTimeoutRef.current !== null) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
    if (pingIntervalRef.current !== null) {
      clearInterval(pingIntervalRef.current);
      pingIntervalRef.current = null;
    }
  }, []);

  const closeActiveSocket = useCallback(() => {
    const existing = socketRef.current;
    if (existing) {
      existing.onopen = null;
      existing.onmessage = null;
      existing.onerror = null;
      existing.onclose = null;
      if (
        existing.readyState === WebSocket.OPEN ||
        existing.readyState === WebSocket.CONNECTING
      ) {
        existing.close(1000, "Client cleanup");
      }
      socketRef.current = null;
    }
  }, []);

  // Handle deduplication of events
  const handleEvent = useCallback((event: WebSocketEvent) => {
    // Generate an event ID or hash based on type + doubt_id + reply_id + timestamp
    const eventId = `${event.type}_${event.doubt_id || ""}_${event.reply_id || ""}_${event.status || ""}`;
    if (eventId.length > 5 && processedEventIdsRef.current.has(eventId)) {
      return; // duplicate suppressed
    }
    if (eventId.length > 5) {
      processedEventIdsRef.current.add(eventId);
      // keep set size reasonable
      if (processedEventIdsRef.current.size > 200) {
        const arr = Array.from(processedEventIdsRef.current);
        processedEventIdsRef.current = new Set(arr.slice(100));
      }
    }

    if (onEventRef.current) {
      onEventRef.current(event);
    }
  }, []);

  const connect = useCallback(
    (expectedGeneration: number) => {
      if (generationRef.current !== expectedGeneration) return;
      if (isDemoPlaceholderClassroom(classroomId)) return;

      const token = getStoredToken();
      if (!token) {
        setUsingFallback(true);
        setIsReconnecting(false);
        return;
      }

      clearTimers();
      closeActiveSocket();

      const wsBase = resolveWsBaseUrl();
      const wsUrl = `${wsBase}/classrooms/${classroomId}?token=${encodeURIComponent(token)}`;
      let openedThisAttempt = false;

      try {
        const ws = new WebSocket(wsUrl);
        socketRef.current = ws;

        ws.onopen = () => {
          if (generationRef.current !== expectedGeneration) {
            ws.onclose = null;
            ws.close(1000, "Stale connection");
            return;
          }
          openedThisAttempt = true;
          reconnectAttemptsRef.current = 0;
          preOpenFailuresRef.current = 0;
          setIsConnected(true);
          setIsReconnecting(false);
          setUsingFallback(false);

          // Start ping heartbeat every 20s
          if (pingIntervalRef.current !== null) clearInterval(pingIntervalRef.current);
          pingIntervalRef.current = window.setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) {
              ws.send("ping");
            }
          }, 20000);
        };

        ws.onmessage = (messageEvent) => {
          if (generationRef.current !== expectedGeneration) return;
          try {
            const data = JSON.parse(messageEvent.data);
            if (data.type === "pong") return;
            handleEvent(data);
          } catch {
            // ignore non-json messages
          }
        };

        ws.onerror = () => {
          if (generationRef.current !== expectedGeneration) return;
          setUsingFallback(true);
        };

        ws.onclose = (closeEvent) => {
          if (generationRef.current !== expectedGeneration) return;

          if (socketRef.current === ws) {
            socketRef.current = null;
          }
          setIsConnected(false);
          if (pingIntervalRef.current !== null) {
            clearInterval(pingIntervalRef.current);
            pingIntervalRef.current = null;
          }

          if (!openedThisAttempt) {
            preOpenFailuresRef.current += 1;
          }

          // Stop reconnecting on explicit auth/policy closure (1008),
          // repeated handshake rejections before establishment, or retry cap.
          const hitPreOpenLimit = preOpenFailuresRef.current >= MAX_PREOPEN_FAILURES;
          const hitRetryLimit = reconnectAttemptsRef.current >= MAX_RECONNECT_ATTEMPTS;

          if (closeEvent.code === 1008 || hitPreOpenLimit || hitRetryLimit) {
            setIsReconnecting(false);
            setUsingFallback(true);
            return;
          }

          const delay = computeReconnectDelayMs(reconnectAttemptsRef.current);
          reconnectAttemptsRef.current += 1;
          setIsReconnecting(true);
          setUsingFallback(true);
          reconnectTimeoutRef.current = window.setTimeout(() => {
            connect(expectedGeneration);
          }, delay);
        };
      } catch {
        setIsReconnecting(false);
        setUsingFallback(true);
      }
    },
    [classroomId, clearTimers, closeActiveSocket, handleEvent]
  );

  // Establish connection when real classroom changes
  useEffect(() => {
    const nextGen = generationRef.current + 1;
    generationRef.current = nextGen;
    reconnectAttemptsRef.current = 0;
    preOpenFailuresRef.current = 0;

    clearTimers();
    closeActiveSocket();

    if (isDemoPlaceholderClassroom(classroomId)) {
      setIsConnected(false);
      setIsReconnecting(false);
      setUsingFallback(false);
      return;
    }

    connect(nextGen);

    return () => {
      generationRef.current += 1;
      clearTimers();
      closeActiveSocket();
    };
  }, [classroomId, clearTimers, closeActiveSocket, connect]);

  // Set up polling fallback
  useEffect(() => {
    if (!usingFallback || !classroomId || !pollingFallbackMs) {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
        pollIntervalRef.current = null;
      }
      return;
    }

    pollIntervalRef.current = window.setInterval(() => {
      if (onPollRef.current) {
        onPollRef.current();
      }
    }, pollingFallbackMs);

    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
        pollIntervalRef.current = null;
      }
    };
  }, [usingFallback, classroomId, pollingFallbackMs]);

  return {
    isConnected,
    isReconnecting,
    usingFallback,
  };
}
