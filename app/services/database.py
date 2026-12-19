import logging
from typing import Optional

import pymongo
from bson import ObjectId
from pymongo.errors import DuplicateKeyError, PyMongoError

from models.person import Person
from utils.constants import RoleType

logger = logging.getLogger(__name__)


class PatientExistsError(Exception):
    """Raised when a second person with role ``user`` is inserted."""


class Database:
    """MongoDB persistence for people and their face embeddings.

    A single ``role == "user"`` document (the patient) is enforced by a partial
    unique index, so the rule holds even with concurrent writers.

    Attributes:
        client (pymongo.MongoClient): Connection owned by this instance.
        collection (pymongo.collection.Collection): People collection.

    """

    def __init__(self, url: str, name: str, collection: str):
        """Connect to MongoDB and make sure the indexes exist.

        Raises:
            pymongo.errors.PyMongoError: If the server is unreachable (5 s timeout).

        """
        self.client = pymongo.MongoClient(url, serverSelectionTimeoutMS=5000)
        self.client.admin.command("ping")
        self.collection = self.client[name][collection]
        self.collection.create_index(
            "role",
            unique=True,
            partialFilterExpression={"role": RoleType.USER.value},
            name="single_user_role",
        )

    @property
    def is_connected(self) -> bool:
        """True if the server answers a ping."""
        try:
            self.client.admin.command("ping")
            return True
        except PyMongoError:
            return False

    def close(self) -> None:
        """Close the connection."""
        self.client.close()

    @staticmethod
    def to_object_id(value: str) -> Optional[ObjectId]:
        """Parse a string into an ObjectId (None if invalid)."""
        return ObjectId(value) if ObjectId.is_valid(value) else None

    @staticmethod
    def _person_from_doc(doc: Optional[dict]) -> Optional[Person]:
        if doc is None:
            return None
        try:
            return Person.model_validate(doc)
        except Exception as e:
            logger.error(f"Documento Person non valido ({doc.get('_id')}): {e}")
            return None

    def add_person(self, person: Person) -> Person:
        """Insert a person and set ``person.id``.

        Raises:
            PatientExistsError: If ``person.role`` is USER and a patient already exists.

        """
        doc = person.model_dump(by_alias=True, exclude_none=True, exclude={"id", "age"})
        doc["relationship"] = person.relationship.value
        doc["role"] = person.role.value
        try:
            result = self.collection.insert_one(doc)
        except DuplicateKeyError as e:
            raise PatientExistsError("Esiste già un paziente registrato") from e
        person.id = result.inserted_id
        return person

    def add_encodings(self, person_id: str, encodings: dict) -> Optional[Person]:
        """Add embeddings (``{hash: vector}``) to an existing person.

        Returns:
            Optional[Person]: Updated person, or None if the id is unknown.

        """
        oid = self.to_object_id(person_id)
        if oid is None or not encodings:
            return None
        doc = self.collection.find_one_and_update(
            {"_id": oid},
            {"$set": {f"encoding.{key}": vec for key, vec in encodings.items()}},
            return_document=pymongo.ReturnDocument.AFTER,
        )
        return self._person_from_doc(doc)

    def update_person(self, person_id: str, fields: dict) -> Optional[Person]:
        """Set scalar fields (name, surname, birthday, relationship) on a person.

        Returns:
            Optional[Person]: Updated person, or None if the id is unknown.

        """
        oid = self.to_object_id(person_id)
        if oid is None or not fields:
            return None
        doc = self.collection.find_one_and_update(
            {"_id": oid}, {"$set": fields}, return_document=pymongo.ReturnDocument.AFTER
        )
        return self._person_from_doc(doc)

    def set_profile(self, person_id: str, profile: dict) -> Optional[Person]:
        """Replace the profile of a person.

        Returns:
            Optional[Person]: Updated person, or None if the id is unknown.

        """
        oid = self.to_object_id(person_id)
        if oid is None:
            return None
        doc = self.collection.find_one_and_update(
            {"_id": oid}, {"$set": {"profile": profile}}, return_document=pymongo.ReturnDocument.AFTER
        )
        return self._person_from_doc(doc)

    def clear_profile(self, person_id: str) -> Optional[Person]:
        """Remove the profile of a person.

        Returns:
            Optional[Person]: Updated person, or None if the id is unknown.

        """
        oid = self.to_object_id(person_id)
        if oid is None:
            return None
        doc = self.collection.find_one_and_update(
            {"_id": oid}, {"$unset": {"profile": ""}}, return_document=pymongo.ReturnDocument.AFTER
        )
        return self._person_from_doc(doc)

    def remove_encoding(self, person_id: str, key: str) -> Optional[Person]:
        """Delete one embedding (by its key) from a person.

        Returns:
            Optional[Person]: Updated person, or None if person or key does not exist.

        """
        oid = self.to_object_id(person_id)
        if oid is None or not key or "." in key or key.startswith("$"):
            return None
        doc = self.collection.find_one_and_update(
            {"_id": oid, f"encoding.{key}": {"$exists": True}},
            {"$unset": {f"encoding.{key}": ""}},
            return_document=pymongo.ReturnDocument.AFTER,
        )
        return self._person_from_doc(doc)

    def get_person(self, person_id: str) -> Optional[Person]:
        """Return a person (with embeddings) by id, or None."""
        oid = self.to_object_id(person_id)
        if oid is None:
            return None
        return self._person_from_doc(self.collection.find_one({"_id": oid}))

    def get_all_people(self) -> list[Person]:
        """Return every person with their embeddings (used to build the gallery)."""
        people = (self._person_from_doc(doc) for doc in self.collection.find({}))
        return [p for p in people if p is not None]

    def list_people(self) -> list[dict]:
        """Return people as plain dicts without embeddings, plus ``encodings`` = embedding count."""
        people = []
        for doc in self.collection.find({}):
            doc["encodings"] = len(doc.pop("encoding", None) or {})
            doc["has_profile"] = doc.pop("profile", None) is not None
            people.append(doc)
        return people

    def get_patient(self) -> Optional[Person]:
        """Return the patient (role ``user``) without embeddings, or None."""
        doc = self.collection.find_one({"role": RoleType.USER.value}, {"encoding": 0})
        return self._person_from_doc(doc)

    def count(self) -> int:
        """Number of people stored."""
        return self.collection.count_documents({})

    def remove_person(self, person_id: str) -> bool:
        """Delete a person; True if something was deleted."""
        oid = self.to_object_id(person_id)
        if oid is None:
            return False
        return self.collection.delete_one({"_id": oid}).deleted_count > 0
