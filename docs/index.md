# DDFR Face Recognition Service

A standalone face recognition service: an HTTP/WebSocket API in front, MongoDB behind. There is no UI; any client that can send an image can use it.

## How it works

```
client ──REST / WebSocket──▶ FastAPI ──▶ InsightFace (buffalo_l): detection + 512-d embeddings
                                  │
                                  ├──▶ FAISS: cosine nearest neighbour over the enrolled embeddings
                                  └──▶ MongoDB: people + embeddings (the service reads/writes it on its own)
```

1. **Enroll** — `POST /api/people` with photos; embeddings are stored in MongoDB and the in-memory index is rebuilt.
2. **Identify** — `POST /api/identify` (one image) or `/ws` (stream) returns bounding boxes with the matched person or `Unknown`.

See [REST API](api/routes.md) and [WebSocket](api/websocket.md) for the full contract, [Configuration](config/config.md) for settings.

## Modules

| Module | Role |
| --- | --- |
| `app/main.py` | App factory, logging, CORS, startup (connect DB, load model) |
| `app/routers/route.py` | REST endpoints |
| `app/routers/websocket.py` | `/ws` endpoint |
| `app/services/identification.py` | Image → faces → matches (shared by REST and WS) |
| `app/services/recognition.py` | InsightFace + FAISS engine |
| `app/services/database.py` | MongoDB access |
| `app/services/container.py` | Shared DB / engine singletons |
| `app/models/person.py`, `app/utils/*` | Data model, enums, image decoding |

## Run

```bash
docker compose up --build        # service on :8000, MongoDB internal
```
or locally (Python 3.10+, MongoDB running): `setup.sh` / `setup.bat`, copy `.env.example` to `.env`, `python app/main.py`.
The first start downloads the `buffalo_l` model (~300 MB) to `~/.insightface`.
