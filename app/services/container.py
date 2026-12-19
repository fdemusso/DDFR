"""Process-wide singletons: the database connection and the face engine."""
import logging
import threading

from config import database_settings
from services.database import Database
from services.recognition import FaceEngine

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_database: Database | None = None
_engine: FaceEngine | None = None


def get_database() -> Database:
    """Return the shared Database, connecting on first use."""
    global _database
    with _lock:
        if _database is None:
            _database = Database(
                url=database_settings.url,
                name=database_settings.name,
                collection=database_settings.collection,
            )
        return _database


def get_engine() -> FaceEngine:
    """Return the shared FaceEngine, loading model and gallery on first use."""
    global _engine
    db = get_database()
    with _lock:
        if _engine is None:
            _engine = FaceEngine(db.get_all_people())
        return _engine


def reload_engine() -> None:
    """Rebuild the recognition gallery from MongoDB (model stays loaded)."""
    get_engine().reload(get_database().get_all_people())


def shutdown() -> None:
    """Close the database connection."""
    global _database, _engine
    with _lock:
        if _database is not None:
            _database.close()
        _database = _engine = None
