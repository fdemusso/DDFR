# Audit

Snapshot of the project before it became a standalone service (commit `3f66851`), and what was done about it.

## 1. API available before the change

| Endpoint | Behaviour |
| --- | --- |
| `GET /` | Defined twice (`main.py` and `route.py`); only the first answers (`{"message": "Server Face Recognition attivo"}`) |
| `GET /api/status` | `{has_patient, total_people}`; ~60 lines of debug logging per call |
| `POST /api/person` | Multipart enroll (name, surname, birthday, relationship, role, photos) |
| `WS /ws` | Binary frame in → `{status, faces[]}` out |

Internal functions (`Database`, `FaceEngine`) that had **no** endpoint: `get_person`, `update_person`, `update_people`, `remove_person`, `get_all_encodings` (deprecated), `drop_database` (deprecated). There was no way to list, read, delete or update people over HTTP.

## 2. Findings

| # | Severity | Finding | Resolution |
| --- | --- | --- | --- |
| 1 | High | `Dockerfile` copied `requirements/` that lives outside its build context and started `app.main:app` while the code uses flat imports (`from config import …`): the image could not build or start | Dockerfile rewritten for the new layout |
| 2 | High | Enrolled face photos were converted to PNG and **left on disk** (`app/img`) — biometric data never cleaned up | Images are decoded in memory only; nothing is written |
| 3 | High | No authentication, `CORS *`, no upload size limit | Optional `APP_API_KEY`, configurable CORS, size/count limits |
| 4 | Med | Recognition threshold hard-coded to `0.4` in the WebSocket; `APP_TOLLERANCE` was read but never used | `APP_TOLLERANCE` is the single threshold |
| 5 | Med | Every enrollment rebuilt the whole `FaceEngine`, **reloading the 300 MB model** | `FaceEngine.reload()` rebuilds only the index; swap is atomic |
| 6 | Med | Blocking pymongo / inference calls inside `async def` handlers | Plain `def` endpoints (thread pool); WS uses an executor |
| 7 | Med | `DB_HASH` was mandatory but unused (startup failed without it) | Removed |
| 8 | Med | "Only one patient" enforced by an in-process cache; the rollback called `Person.reset_user_slot()`, which does not exist | Partial unique index in MongoDB; `409` on conflict |
| 9 | Low | `insertdata.py` returned inside its loop (processed one file, never inserted) | Removed; enrollment is the API |
| 10 | Low | INFO logs per frame (bounding boxes, positions) and per request | Removed; rotating log file |
| 11 | Low | Empty `utils/crypto.py`; docs described a `GET /` health check only; docs said "FAISS L2" but the index is inner product (cosine) | Removed / docs rewritten |
| 12 | Low | `sys.exit(1)` on model failure inside a library class; FAISS GPU probe at import time | Raises `RuntimeError`; probe only when CUDA is active |

## 3. Dependencies

| Package | Was | Now |
| --- | --- | --- |
| Python | 3.11.9 exactly | 3.10+ (tested 3.12) |
| insightface | 0.7.3 (compiled, needs C++ Build Tools) | 2.x (pure wheel) |
| faiss | `faiss-cpu==1.7.4`, `faiss-gpu==1.7.4` (the latter no longer exists on PyPI) | `faiss-cpu>=1.8`, `faiss-gpu-cu12` |
| numpy / opencv | `<2` / `<4.9` | unconstrained upper bounds, current releases |
| MongoDB image | `mongo:latest` | `mongo:8` |

`insightface` 2.x ships a different package layout (addons, liveness, person analysis); the service only uses `FaceAnalysis(...).get(...)`, which is unchanged. The tracked `node_modules/` directory (checked into git) and the whole React frontend were removed.

## 4. Verification

End-to-end test against the real `buffalo_l` model on Python 3.12 with current dependencies, MongoDB replaced by `mongomock` (no MongoDB server was available): health, enroll (+ photo without a face), `409` on a second patient, `400` on bad role/date/no face, list/get/`404`, identify (known, no face, garbage → `400`), WebSocket (valid and invalid frame), add photos, delete, identify-after-delete → `Unknown`.

The Docker stack (`docker compose up --build`: service + `mongo:8`) was then built and run: the service became reachable on `:8000`, `/health` reported `database: true`, enroll/identify/`409` worked against the real MongoDB, and the enrolled person survived a restart of the service.

## 5. Open points

- No test suite in the repository (the check above was an ad-hoc script).
- Embeddings are biometric personal data (GDPR art. 9): deploy behind TLS and set `APP_API_KEY`.
- The gallery is held in RAM and is rebuilt per process; with several uvicorn workers each would need to reload after a write.
- No liveness / anti-spoofing: a printed photo matches.

## 6. Additions after the audit

- `POST/GET /api/patient`, `PATCH /api/people/{id}`, `DELETE /api/people/{id}/photos/{photo_id}`, `GET /api/meta`, `POST /api/reload`: complete the create / read / update / delete set.
- `PUT/GET/DELETE /api/people/{id}/profile`: free-form profile (`transcript`, `summary`, `facts`, `language`) stored in the person's MongoDB document and read by other services through the person `id`. DDFR only stores it; transcription and prompt building live outside the service.
- Validation errors answer `400` instead of FastAPI's default `422`.
