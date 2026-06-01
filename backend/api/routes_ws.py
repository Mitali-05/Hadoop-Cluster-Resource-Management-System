"""
api/routes_ws.py — WebSocket Streaming Endpoint
=================================================
Pushes live node metrics to connected dashboard clients.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from aggregator.consumer import get_latest_metrics, get_metrics_queue

logger = logging.getLogger("api.websocket")
router = APIRouter()

# Active WebSocket connections
_connections: Set[WebSocket] = set()


class ConnectionManager:
    def __init__(self):
        self.active: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.add(ws)
        logger.info(f"WS connected | total={len(self.active)}")

    def disconnect(self, ws: WebSocket):
        self.active.discard(ws)
        logger.info(f"WS disconnected | total={len(self.active)}")

    async def broadcast(self, data: dict):
        if not self.active:
            return
        payload = json.dumps(data)
        dead = set()
        for ws in self.active:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self.active.discard(ws)


manager = ConnectionManager()


@router.websocket("/ws/metrics")
async def websocket_metrics(websocket: WebSocket):
    """
    WebSocket endpoint that streams live node metrics.

    Message types:
      - snapshot: Full cluster state on connect
      - node_metric: Individual node update
      - heartbeat: Keep-alive every 5s
    """
    await manager.connect(websocket)

    try:
        # Send initial snapshot of all nodes
        latest = get_latest_metrics()
        await websocket.send_text(
            json.dumps({
                "type": "snapshot",
                "data": latest,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        )

        queue = get_metrics_queue()

        # Start heartbeat task
        async def heartbeat():
            while True:
                await asyncio.sleep(5)
                try:
                    await websocket.send_text(
                        json.dumps({
                            "type": "heartbeat",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        })
                    )
                except Exception:
                    break

        hb_task = asyncio.create_task(heartbeat())

        # Stream incoming metrics
        while True:
            try:
                # Wait for new metric from queue (timeout to allow heartbeat)
                msg = await asyncio.wait_for(queue.get(), timeout=1.0)
                await websocket.send_text(json.dumps({
                    "type": msg["type"],
                    "data": msg["data"],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }))
            except asyncio.TimeoutError:
                continue
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"WS send error: {e}")
                break

        hb_task.cancel()

    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
