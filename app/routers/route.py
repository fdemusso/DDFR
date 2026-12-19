import logging
import secrets
from datetime import datetime, timezone
from typing import List

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pymongo.errors import PyMongoError

from config import api_settings
from models.person import Person, Profile
from services import container
from services.database import PatientExistsError
from services.identification import identify_bytes
from utils.constants import RelationshipType, RoleType

logger = logging.getLogger(__name__)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Reject the request unless ``X-API-Key`` matches ``APP_API_KEY`` (no-op if unset)."""
    expected = api_settings.api_key
    if expected and not secrets.compare_digest(x_api_key or "", expected):
        raise HTTPException(status_code=401, detail="API key mancante o non valida")


router = APIRouter(dependencies=[Depends(require_api_key)])
public_router = APIRouter()


def _read_upload(upload: UploadFile) -> bytes:
    """Read an upload enforcing ``APP_MAX_UPLOAD_MB``."""
    limit = api_settings.max_upload_mb * 1024 * 1024
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status_code=413, detail=f"{upload.filename}: supera {api_settings.max_upload_mb} MB"
        )
    return data


def _person_summary(person: Person) -> dict:
    return {
        "id": str(person.id),
        "name": person.name,
        "surname": person.surname,
        "birthday": person.birthday.date().isoformat(),
        "age": person.age,
        "relationship": person.relationship.value,
        "role": person.role.value,
        "encodings": len(person.encoding or {}),
        "photo_ids": list(person.encoding or {}),
        "profile": person.profile.model_dump(exclude_none=True) if person.profile else None,
    }


def _extract_encodings(photos: List[UploadFile]) -> tuple[dict, list[str]]:
    """Return ``(encodings, filenames_without_face)`` for the uploaded photos."""
    if not photos:
        raise HTTPException(status_code=400, detail="Almeno una foto è richiesta")
    if len(photos) > api_settings.max_photos:
        raise HTTPException(status_code=400, detail=f"Massimo {api_settings.max_photos} foto")

    engine = container.get_engine()
    encodings, rejected = {}, []
    for photo in photos:
        found = engine.analyze_bytes(_read_upload(photo))
        if found is None:
            rejected.append(photo.filename or "?")
        else:
            encodings.update(found)
    if not encodings:
        raise HTTPException(status_code=400, detail="Nessun volto valido trovato nelle foto")
    return encodings, rejected


@public_router.get("/health", tags=["system"])
def health() -> dict:
    """Liveness/readiness: database reachability and gallery size."""
    try:
        db = container.get_database()
        connected = db.is_connected
        people = db.count() if connected else 0
    except PyMongoError:
        connected, people = False, 0
    return {
        "status": "ok" if connected else "degraded",
        "database": connected,
        "people": people,
        "version": api_settings.app_version,
    }


@router.get("/api/status", tags=["system"])
def get_status() -> dict:
    """Onboarding status: is a patient (role=user) registered, and how many people exist."""
    db = container.get_database()
    return {"has_patient": db.get_patient() is not None, "total_people": db.count()}


@router.get("/api/people", tags=["people"])
def list_people() -> list[dict]:
    """List all people (no embeddings) with their number of stored embeddings."""
    return [
        {
            "id": str(d["_id"]),
            "name": d.get("name"),
            "surname": d.get("surname"),
            "birthday": d["birthday"].date().isoformat() if d.get("birthday") else None,
            "relationship": d.get("relationship"),
            "role": d.get("role"),
            "encodings": d.get("encodings", 0),
            "has_profile": d.get("has_profile", False),
        }
        for d in container.get_database().list_people()
    ]


@router.get("/api/people/{person_id}", tags=["people"])
def get_person(person_id: str) -> dict:
    """Return one person (404 if unknown or the id is malformed)."""
    person = container.get_database().get_person(person_id)
    if person is None:
        raise HTTPException(status_code=404, detail="Persona non trovata")
    return _person_summary(person)


def _enums() -> dict:
    return {
        "roles": [r.value for r in RoleType],
        "relationships": [r.value for r in RelationshipType],
    }


def _enroll(name, surname, birthday, relationship, role, photos) -> dict:
    """Validate the form, extract embeddings, store the person, refresh the gallery."""
    try:
        role_enum = RoleType(role.lower())
        relationship_enum = RelationshipType(relationship.lower())
    except ValueError:
        raise HTTPException(status_code=400, detail=_enums())
    try:
        person = Person(
            name=name,
            surname=surname,
            birthday=datetime.fromisoformat(birthday),
            relationship=relationship_enum,
            role=role_enum,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db = container.get_database()
    if role_enum == RoleType.USER and db.get_patient() is not None:
        raise HTTPException(status_code=409, detail="Esiste già un paziente registrato")

    encodings, rejected = _extract_encodings(photos)
    person.encoding = encodings
    try:
        db.add_person(person)
    except PatientExistsError as e:
        raise HTTPException(status_code=409, detail=str(e))

    container.reload_engine()
    return {**_person_summary(person), "photos_without_face": rejected}


@router.post("/api/people", status_code=201, tags=["people"])
def create_person(
    name: str = Form(..., min_length=2, max_length=50),
    surname: str = Form(..., min_length=2, max_length=50),
    birthday: str = Form(..., description="ISO date, YYYY-MM-DD"),
    relationship: str = Form(...),
    role: str = Form(...),
    photos: List[UploadFile] = File(...),
) -> dict:
    """Enroll a person from one or more face photos.

    The largest face of each photo is embedded and stored in MongoDB, and the
    recognition gallery is refreshed. Responds 409 if ``role=user`` is requested
    and a patient already exists.
    """
    return _enroll(name, surname, birthday, relationship, role, photos)


@router.get("/api/patient", tags=["patient"])
def get_patient() -> dict:
    """Return the patient (role=user); 404 if none is registered yet."""
    db = container.get_database()
    patient = db.get_patient()
    if patient is None:
        raise HTTPException(status_code=404, detail="Nessun paziente registrato")
    return _person_summary(db.get_person(str(patient.id)))


@router.post("/api/patient", status_code=201, tags=["patient"])
def create_patient(
    name: str = Form(..., min_length=2, max_length=50),
    surname: str = Form(..., min_length=2, max_length=50),
    birthday: str = Form(..., description="ISO date, YYYY-MM-DD"),
    photos: List[UploadFile] = File(...),
    relationship: str = Form(RelationshipType.ALTRO.value),
) -> dict:
    """Register the patient (role fixed to ``user``). 409 if one already exists."""
    return _enroll(name, surname, birthday, relationship, RoleType.USER.value, photos)


class PersonUpdate(BaseModel):
    """Fields that can be changed on an existing person (all optional)."""

    name: str | None = Field(default=None, min_length=2, max_length=50)
    surname: str | None = Field(default=None, min_length=2, max_length=50)
    birthday: datetime | None = None
    relationship: RelationshipType | None = None


@router.patch("/api/people/{person_id}", tags=["people"])
def update_person(person_id: str, update: PersonUpdate) -> dict:
    """Change name, surname, birthday or relationship. Role and embeddings are untouched."""
    db = container.get_database()
    person = db.get_person(person_id)
    if person is None:
        raise HTTPException(status_code=404, detail="Persona non trovata")
    changes = update.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nessun campo da aggiornare")
    try:
        Person.model_validate({**person.model_dump(by_alias=True), **changes})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if "relationship" in changes:
        changes["relationship"] = changes["relationship"].value
    updated = db.update_person(person_id, changes)
    container.reload_engine()  # identification results carry these fields
    return _person_summary(updated)


@router.put("/api/people/{person_id}/profile", tags=["profile"])
def put_profile(person_id: str, profile: Profile) -> dict:
    """Replace the profile (transcript, summary, facts, language) of a person."""
    data = profile.model_dump(exclude_none=True, exclude={"updated_at"})
    data["updated_at"] = datetime.now(timezone.utc)
    person = container.get_database().set_profile(person_id, data)
    if person is None:
        raise HTTPException(status_code=404, detail="Persona non trovata")
    return _person_summary(person)


@router.get("/api/people/{person_id}/profile", tags=["profile"])
def get_profile(person_id: str) -> dict:
    """Return the profile of a person; 404 if the person or the profile does not exist."""
    person = container.get_database().get_person(person_id)
    if person is None or person.profile is None:
        raise HTTPException(status_code=404, detail="Profilo non trovato")
    return person.profile.model_dump(exclude_none=True)


@router.delete("/api/people/{person_id}/profile", status_code=204, tags=["profile"])
def delete_profile(person_id: str) -> None:
    """Remove the profile of a person (the person and their faces are kept)."""
    person = container.get_database().get_person(person_id)
    if person is None or person.profile is None:
        raise HTTPException(status_code=404, detail="Profilo non trovato")
    container.get_database().clear_profile(person_id)


@router.post("/api/people/{person_id}/photos", tags=["people"])
def add_photos(person_id: str, photos: List[UploadFile] = File(...)) -> dict:
    """Add more face photos to an existing person (improves recognition)."""
    db = container.get_database()
    if db.get_person(person_id) is None:
        raise HTTPException(status_code=404, detail="Persona non trovata")
    encodings, rejected = _extract_encodings(photos)
    person = db.add_encodings(person_id, encodings)
    container.reload_engine()
    return {**_person_summary(person), "photos_without_face": rejected}


@router.delete("/api/people/{person_id}", status_code=204, tags=["people"])
def delete_person(person_id: str) -> None:
    """Delete a person and their embeddings."""
    if not container.get_database().remove_person(person_id):
        raise HTTPException(status_code=404, detail="Persona non trovata")
    container.reload_engine()


@router.post("/api/identify", tags=["recognition"])
def identify(image: UploadFile = File(...)) -> dict:
    """Detect and identify all faces in one image (same payload as the WebSocket)."""
    result = identify_bytes(_read_upload(image))
    if result is None:
        raise HTTPException(status_code=400, detail="Immagine non valida")
    return result


@router.delete("/api/people/{person_id}/photos/{photo_id}", tags=["people"])
def delete_photo(person_id: str, photo_id: str) -> dict:
    """Remove one stored embedding (``photo_id`` from ``photo_ids``). The last one cannot be removed."""
    db = container.get_database()
    person = db.get_person(person_id)
    if person is None or photo_id not in (person.encoding or {}):
        raise HTTPException(status_code=404, detail="Persona o foto non trovata")
    if len(person.encoding) == 1:
        raise HTTPException(status_code=409, detail="Ultima foto: elimina la persona")
    updated = db.remove_encoding(person_id, photo_id)
    container.reload_engine()
    return _person_summary(updated)


@router.get("/api/meta", tags=["system"])
def meta() -> dict:
    """Allowed enum values, active threshold and upload limits (for building clients)."""
    return {
        **_enums(),
        "tollerance": api_settings.tollerance,
        "max_photos": api_settings.max_photos,
        "max_upload_mb": api_settings.max_upload_mb,
    }


@router.post("/api/reload", tags=["system"])
def reload_gallery() -> dict:
    """Rebuild the recognition gallery from MongoDB (after editing the DB externally)."""
    container.reload_engine()
    return {"embeddings": container.get_engine().embeddings_count}
