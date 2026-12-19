import asyncio
import logging
import secrets
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import api_settings
from services.identification import identify_bytes

logger = logging.getLogger(__name__)
router = APIRouter()

# One worker: frames are processed strictly in order and the model is not shared concurrently.
executor = ThreadPoolExecutor(max_workers=1)

MAX_FRAME_BYTES = api_settings.max_upload_mb * 1024 * 1024


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, api_key: str | None = None):
    """Real-time recognition over WebSocket.

    The client sends one encoded image (JPEG/PNG) per binary message and gets one
    JSON reply per frame: ``{"status": "ok", "faces": [...]}`` (same face payload
    as ``POST /api/identify``). Undecodable or oversized frames get
    ``{"status": "ok", "faces": []}`` so the client is never left waiting.
    If ``APP_API_KEY`` is set, pass it as ``?api_key=...``; otherwise the
    connection is closed with code 1008.
    """
    expected = api_settings.api_key
    if expected and not secrets.compare_digest(api_key or "", expected):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    loop = asyncio.get_running_loop()

    try:
        while True:
            data = await websocket.receive_bytes()
            result = None
            if len(data) <= MAX_FRAME_BYTES:
                result = await loop.run_in_executor(executor, identify_bytes, data)
            await websocket.send_json(result or {"status": "ok", "faces": []})
    except WebSocketDisconnect:
        logger.info("Client disconnesso")
    except Exception:
        logger.exception("Errore WebSocket")
