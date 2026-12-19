# WebSocket API

`ws://localhost:8000/ws` (`wss://` when TLS is on) identifies faces in a stream of frames.

## Protocol

1. Connect. If `APP_API_KEY` is set, connect to `/ws?api_key=<key>` (otherwise the server closes with code `1008`).
2. Send **one encoded image per binary message** (JPEG recommended, ≤ `APP_MAX_UPLOAD_MB`).
3. Receive **exactly one JSON reply per frame**, in order:

```json
{ "status": "ok",
  "faces": [{ "id": "57_181", "top": 57, "right": 270, "bottom": 178, "left": 181,
              "score": 0.83, "person_id": "6b26…", "name": "Eileen", "surname": "Collins",
              "age": 70, "relationship": "amico", "role": "user" }] }
```

Undecodable or oversized frames get `{"status": "ok", "faces": []}`, so a client that waits for each reply never stalls.
The payload is the same as [`POST /api/identify`](routes.md#post-apiidentify--multipartform-data).

Face fields: `top/right/bottom/left` are pixel coordinates in the frame you sent (clamped to its bounds),
`score` is the cosine similarity to the best match, `id` is `"{top}_{left}"` (not stable across frames).
A face is "Unknown" when `score` ≤ `APP_TOLLERANCE`.

Rate limiting is up to the client: send the next frame after receiving the previous reply.

## Python client

```python
import asyncio, websockets

async def main():
    async with websockets.connect("ws://localhost:8000/ws") as ws:
        await ws.send(open("frame.jpg", "rb").read())
        print(await ws.recv())

asyncio.run(main())
```

## Implementation notes

- Frames run on a single-worker thread pool: strictly sequential, and the event loop is never blocked by inference.
- Embeddings are matched with a FAISS inner-product index over L2-normalised vectors (cosine similarity).
  Adding or deleting a person via REST rebuilds the index without reloading the model, and live connections pick it up on the next frame.

## Code reference

::: app.routers.websocket
