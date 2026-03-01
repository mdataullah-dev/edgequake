# WebSocket endpoints (1:1 with Rust handlers/websocket: pipeline progress, track progress)

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["WebSocket"])

HEARTBEAT_INTERVAL = 30.0


async def _send_json(ws: WebSocket, obj: dict) -> None:
    text = json.dumps(obj) if isinstance(obj, dict) else obj
    await ws.send_text(text)


async def _send_heartbeat(ws: WebSocket) -> None:
    await _send_json(
        ws,
        {"type": "Heartbeat", "data": {"timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")}},
    )


async def _pipeline_loop(ws: WebSocket) -> None:
    """Handle pipeline progress WebSocket: send Connected, StatusSnapshot, then heartbeats."""
    await _send_json(ws, {"type": "Connected", "data": {"message": "Connected to pipeline progress stream"}})
    await _send_json(
        ws,
        {
            "type": "StatusSnapshot",
            "data": {
                "is_busy": False,
                "job_name": None,
                "processed_documents": 0,
                "total_documents": 0,
                "current_batch": 0,
                "total_batches": 0,
            },
        },
    )
    last_heartbeat = asyncio.get_event_loop().time()
    while True:
        try:
            wait_sec = max(0.01, HEARTBEAT_INTERVAL - (asyncio.get_event_loop().time() - last_heartbeat))
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=wait_sec)
                if msg.strip() == "status":
                    await _send_json(
                        ws,
                        {
                            "type": "StatusSnapshot",
                            "data": {
                                "is_busy": False,
                                "job_name": None,
                                "processed_documents": 0,
                                "total_documents": 0,
                                "current_batch": 0,
                                "total_batches": 0,
                            },
                        },
                    )
            except asyncio.TimeoutError:
                pass
            if asyncio.get_event_loop().time() - last_heartbeat >= HEARTBEAT_INTERVAL:
                await _send_heartbeat(ws)
                last_heartbeat = asyncio.get_event_loop().time()
        except WebSocketDisconnect:
            break
        except Exception:
            break


@router.websocket("/ws/pipeline/progress")
async def ws_pipeline_progress(websocket: WebSocket) -> None:
    """WebSocket /ws/pipeline/progress — 1:1 with Rust ws_pipeline_progress."""
    await websocket.accept()
    try:
        await _pipeline_loop(websocket)
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@router.websocket("/ws/progress/{track_id}")
async def ws_progress_by_track_id(websocket: WebSocket, track_id: str) -> None:
    """WebSocket /ws/progress/{track_id} — 1:1 with Rust ws_progress_by_track_id."""
    await websocket.accept()
    try:
        await _send_json(
            websocket,
            {"type": "Connected", "data": {"message": f"Connected to progress stream for {track_id}"}},
        )
        # Optional: if app has pipeline_state.get_pdf_progress(track_id), send ProgressSnapshot
        await _pipeline_loop(websocket)
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
