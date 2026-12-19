# DDFR — Face Recognition Service

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=flat-square&logo=mongodb&logoColor=white)](https://mongodb.com)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue?style=flat-square)](LICENSE)

A standalone face recognition service. It owns its MongoDB collection (people + 512-d face embeddings) and exposes only an HTTP/WebSocket API: enroll people from photos, then identify faces in single images or in a live stream. Originally the engine of *Digital Dementia Face Recognition*, a memory aid for people living with dementia.

```
client ──REST / WebSocket──▶ FastAPI ──▶ InsightFace buffalo_l (detect + embed)
                                  ├──▶ FAISS (cosine nearest neighbour)
                                  └──▶ MongoDB (people + embeddings)
```

## Quick start

```bash
docker compose up --build
```

Service on **http://localhost:8000**, interactive docs on **/docs**. MongoDB runs inside the compose network. The first start downloads the `buffalo_l` model (~300 MB, cached in a volume).

```bash
# enroll
curl -X POST localhost:8000/api/people \
  -F name=Mario -F surname=Rossi -F birthday=1950-03-02 -F relationship=amico -F role=guest \
  -F photos=@mario1.jpg -F photos=@mario2.jpg

# identify
curl -X POST localhost:8000/api/identify -F image=@frame.jpg
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness + MongoDB status |
| `GET` | `/api/status` | Is a patient (`role=user`) registered? |
| `GET` `POST` | `/api/patient` | Read / register the patient (`role=user`, max one) |
| `GET` | `/api/people` · `/api/people/{id}` | List / read people |
| `POST` | `/api/people` | Enroll a person from photos |
| `PATCH` | `/api/people/{id}` | Edit name, surname, birthday, relationship |
| `POST` | `/api/people/{id}/photos` | Add photos to a person |
| `DELETE` | `/api/people/{id}/photos/{photo_id}` | Remove one stored face |
| `PUT` `GET` `DELETE` | `/api/people/{id}/profile` | Set / read / remove the free-form profile |
| `DELETE` | `/api/people/{id}` | Delete a person |
| `GET` | `/api/meta` | Enums, threshold, limits |
| `POST` | `/api/reload` | Rebuild the gallery from MongoDB |
| `POST` | `/api/identify` | Identify faces in one image |
| `WS` | `/ws` | Stream frames, one JSON reply per frame |

Full contract: [`docs/api/routes.md`](docs/api/routes.md), [`docs/api/websocket.md`](docs/api/websocket.md). Audit of the code base: [`docs/audit.md`](docs/audit.md).

## Configuration

Environment variables (or a `.env` in the project root, see [`.env.example`](.env.example)):

| Variable | Default | |
| --- | --- | --- |
| `DB_URL`, `DB_NAME`, `DB_COLLECTION` | `mongodb://localhost:27017/`, `ddfr_db`, `people` | MongoDB |
| `APP_TOLLERANCE` | `0.45` | Min. cosine similarity for a match (higher = stricter) |
| `APP_API_KEY` | unset | Require `X-API-Key` (WebSocket: `?api_key=`) |
| `APP_MAX_UPLOAD_MB`, `APP_MAX_PHOTOS` | `10`, `10` | Upload limits |
| `APP_CORS_ORIGINS` | `*` | Allowed origins |

All options: [`docs/config/config.md`](docs/config/config.md).

## Local development

Python 3.10+ and a running MongoDB.

```bash
./setup.sh            # Windows: setup.bat — creates .venv, picks CPU / CUDA / CoreML / DirectML requirements
source .venv/bin/activate
cp .env.example .env
python app/main.py    # add `https` (with APP_KEYPATH / APP_CERTPATH) for TLS
```

Documentation site: `pip install -r requirements/docs.txt && mkdocs serve`.

## Layout

```
app/
├── main.py                  # app, logging, CORS, startup
├── config.py                # DB_ / LOG_ / APP_ settings
├── routers/route.py         # REST
├── routers/websocket.py     # /ws
├── services/identification.py  # image → faces → matches
├── services/recognition.py     # InsightFace + FAISS
├── services/database.py        # MongoDB
├── services/container.py       # shared singletons
├── models/person.py · utils/   # model, enums, image decoding
requirements/                # base + per-hardware (docker, mac, nvidia, universal)
```

## License

GPLv3 — see [`LICENSE`](LICENSE).
