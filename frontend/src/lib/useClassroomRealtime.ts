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

  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  const onPollRef = useRef(onPoll);
  onPollRef.current = onPoll;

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

  const connect = useCallback(() => {
    if (!classroomId) return;
    const token = getStoredToken();
    if (!token) {
      setUsingFallback(true);
      return;
    }

    const wsBase = resolveWsBaseUrl();
    const wsUrl = `${wsBase}/classrooms/${classroomId}?token=${encodeURIComponent(token)}`;

    try {
      const ws = new WebSocket(wsUrl);
      socketRef.current = ws;

      ws.onopen = () => {
        setIsConnected(true);
        setIsReconnecting(false);
        setUsingFallback(false);

        // Start ping heartbeat every 20s
        if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
        pingIntervalRef.current = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 20000);
      };

      ws.onmessage = (messageEvent) => {
        try {
          const data = JSON.parse(messageEvent.data);
          if (data.type === "pong") return;
          handleEvent(data);
        } catch {
          // ignore non-json messages
        }
      };

      ws.onerror = () => {
        // Fall back to polling on connection error
        setUsingFallback(true);
      };

      ws.onclose = (closeEvent) => {
        setIsConnected(false);
        if (pingIntervalRef.current) {
          clearInterval(pingIntervalRef.current);
          pingIntervalRef.current = null;
        }

        // Only reconnect if not a policy violation (e.g. 1008 = unauth)
        if (closeEvent.code !== 1008 && classroomId) {
          setIsReconnecting(true);
          setUsingFallback(true);
          reconnectTimeoutRef.current = window.setTimeout(() => {
            connect();
          }, 3000);
        } else {
          setUsingFallback(true);
        }
      };
    } catch {
      setUsingFallback(true);
    }
  }, [classroomId, handleEvent]);

  // Establish connection when classroom changes
  useEffect(() => {
    if (!classroomId) {
      setIsConnected(false);
      setUsingFallback(false);
      return;
    }

    connect();

    return () => {
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
      if (socketRef.current) {
        socketRef.current.close();
        socketRef.current = null;
      }
    };
  }, [classroomId, connect]);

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
