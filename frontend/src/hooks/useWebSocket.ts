// src/hooks/useWebSocket.ts
import { useEffect, useRef, useState, useCallback } from "react";

export type WsStatus = "connecting" | "connected" | "disconnected" | "error";

export interface WsMessage {
  type: "snapshot" | "node_metric" | "heartbeat";
  data?: any;
  timestamp: string;
}

export function useWebSocket(url: string) {
  const [status, setStatus] = useState<WsStatus>("connecting");
  const [lastMessage, setLastMessage] = useState<WsMessage | null>(null);
  const [liveMetrics, setLiveMetrics] = useState<Record<string, any>>({});
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectDelay = useRef(1000);

  const connect = useCallback(() => {
    try {
      const ws = new WebSocket(url);
      wsRef.current = ws;
      setStatus("connecting");

      ws.onopen = () => {
        setStatus("connected");
        reconnectDelay.current = 1000; // reset backoff
      };

      ws.onmessage = (event) => {
        try {
          const msg: WsMessage = JSON.parse(event.data);
          setLastMessage(msg);

          if (msg.type === "snapshot" && msg.data) {
            setLiveMetrics(msg.data);
          } else if (msg.type === "node_metric" && msg.data) {
            setLiveMetrics((prev) => ({
              ...prev,
              [msg.data.node_id]: msg.data,
            }));
          }
        } catch (e) {
          console.error("WS parse error:", e);
        }
      };

      ws.onclose = () => {
        setStatus("disconnected");
        // Exponential backoff reconnect
        reconnectTimer.current = setTimeout(() => {
          reconnectDelay.current = Math.min(reconnectDelay.current * 2, 30000);
          connect();
        }, reconnectDelay.current);
      };

      ws.onerror = () => {
        setStatus("error");
        ws.close();
      };
    } catch (e) {
      setStatus("error");
    }
  }, [url]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
      wsRef.current?.close();
    };
  }, [connect]);

  return { status, lastMessage, liveMetrics };
}
