# REST API

All endpoints below are served by the FastAPI service (default `http://localhost:8000`).
Interactive OpenAPI docs are generated at `/docs` (Swagger UI) and `/redoc`.

## Errors

Every client error has the shape `{"detail": ...}`. Requests that fail validation (missing or out-of-range fields, malformed JSON) answer `400`, never `422`.

## Authentication

Open by default. If `APP_API_KEY` is set, every endpoint except `GET /health` requires the header
`X-API-Key: <key>` (`401` otherwise). The WebSocket takes `?api_key=<key>` instead.

## Endpoint summary

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness: MongoDB reachability, people count (no auth) |
| `GET` | `/api/status` | Onboarding: is a patient (`role=user`) registered? |
| `GET` | `/api/meta` | Allowed enum values, active threshold, upload limits |
| `POST` | `/api/reload` | Rebuild the recognition gallery from MongoDB |
| `GET` | `/api/patient` | The patient (`role=user`), `404` if none |
| `POST` | `/api/patient` | Register the patient (multipart); `409` if one exists |
| `GET` | `/api/people` | List people (no embeddings) |
| `GET` | `/api/people/{id}` | One person |
| `POST` | `/api/people` | Enroll a person from photos (multipart) |
| `PATCH` | `/api/people/{id}` | Change name, surname, birthday, relationship (JSON) |
| `POST` | `/api/people/{id}/photos` | Add photos to an existing person |
| `DELETE` | `/api/people/{id}/photos/{photo_id}` | Remove one embedding (`photo_ids` in the person) |
| `PUT` | `/api/people/{id}/profile` | Replace the free-form profile (JSON) |
| `GET` | `/api/people/{id}/profile` | Read the profile, `404` if none |
| `DELETE` | `/api/people/{id}/profile` | Remove the profile (person and faces are kept) |
| `DELETE` | `/api/people/{id}` | Delete a person, their embeddings and profile |
| `POST` | `/api/identify` | Detect + identify faces in one image |
| `WS` | `/ws` | Streaming identification, see [WebSocket](websocket.md) |

## Reference

### `GET /health`

```json
{ "status": "ok", "database": true, "people": 3, "version": "2.0.0" }
```
`status` is `"degraded"` when MongoDB does not answer.

### `GET /api/status`

```json
{ "has_patient": true, "total_people": 3 }
```

### `GET /api/people`

```json
[{ "id": "6b26…", "name": "Eileen", "surname": "Collins", "birthday": "1956-11-19",
   "relationship": "amico", "role": "user", "encodings": 2 }]
```
`encodings` = number of stored face embeddings.

### `GET /api/people/{id}`

Same shape plus `age`. `404` if the id is unknown or malformed.

### `POST /api/people` — `multipart/form-data`

| Field | Rules |
| --- | --- |
| `name`, `surname` | 2–50 characters |
| `birthday` | ISO date `YYYY-MM-DD`, not in the future, not before 1900 |
| `relationship` | one of `RelationshipType` (see [Constants](../utils/constants.md)) |
| `role` | `user` (the patient, at most one) or `guest` |
| `photos` | 1 – `APP_MAX_PHOTOS` files, each ≤ `APP_MAX_UPLOAD_MB`; the largest face of each is embedded |

`201` →
```json
{ "id": "6b26…", "name": "Eileen", "surname": "Collins", "birthday": "1956-11-19", "age": 70,
  "relationship": "amico", "role": "user", "encodings": 1, "photos_without_face": ["c.jpg"] }
```
Errors: `400` invalid enum/date/name or no face in any photo · `409` a patient already exists ·
`413` photo too large.

### `POST /api/patient` — `multipart/form-data`

Same as `POST /api/people` with `role` fixed to `user`; fields `name`, `surname`, `birthday`, `photos`, and optional `relationship` (default `altro`). `409` if a patient already exists. `GET /api/patient` returns the registered patient or `404`.

### `PATCH /api/people/{id}` — JSON

Any of `name`, `surname`, `birthday`, `relationship`, e.g. `{"surname": "Rossi", "relationship": "figlia"}`.
Role and embeddings are not changed. `400` for invalid values or an empty body, `404` if unknown.

### `DELETE /api/people/{id}/photos/{photo_id}`

Removes one embedding; `photo_id` is one of the person's `photo_ids`. `404` if unknown, `409` for the last remaining one (delete the person instead).

### `PUT /api/people/{id}/profile` — JSON

Free-form description of a person, meant to be read by other services by `id` (DDFR only stores it).
All fields optional, at least one required; the whole profile is replaced on each call.

| Field | Rules |
| --- | --- |
| `transcript` | ≤ 10 000 characters |
| `summary` | ≤ 1 000 characters |
| `facts` | ≤ 50 strings of ≤ 200 characters |
| `language` | ≤ 10 characters |

`updated_at` is set by the server. `200` → the person (with `profile`). `404` unknown id, `400` empty or invalid body.
`GET /api/people/{id}/profile` returns just the profile (`404` if the person or profile is missing); `DELETE` returns `204`.
`GET /api/people/{id}` includes `profile`; `GET /api/people` only `has_profile`. The profile is not part of `/api/identify` or `/ws`: call `GET /api/people/{person_id}/profile` with the returned `person_id`.

### `GET /api/meta` · `POST /api/reload`

`meta` returns `{roles, relationships, tollerance, max_photos, max_upload_mb}`. `reload` rebuilds the in-memory gallery from MongoDB and returns `{"embeddings": n}`; use it after editing the database by hand.

### `POST /api/people/{id}/photos` — `multipart/form-data`

Field `photos` (same limits). Returns the updated person. `404` if unknown.

### `DELETE /api/people/{id}`

`204` on success, `404` if unknown. The recognition gallery is refreshed immediately.

### `POST /api/identify` — `multipart/form-data`

Field `image`. Response (identical to each WebSocket message):

```json
{ "status": "ok",
  "faces": [{ "id": "57_181", "top": 57, "right": 270, "bottom": 178, "left": 181,
              "score": 0.83, "person_id": "6b26…", "name": "Eileen", "surname": "Collins",
              "age": 70, "relationship": "amico", "role": "user" }] }
```
Unknown faces have `person_id/surname/relationship/role = null`, `name = "Unknown"`, `age = 0`.
`400` if the bytes are not an image.

## CORS

Allowed origins come from `APP_CORS_ORIGINS` (default `*`).

## Code reference

::: app.routers.route
