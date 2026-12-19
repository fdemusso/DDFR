import os
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(APP_DIR)
ENV_FILE_PATH = os.path.join(ROOT_DIR, ".env")


class DatabaseSettings(BaseSettings):
    """MongoDB connection settings (env prefix ``DB_``).

    Attributes:
        url (str): MongoDB connection URL.
        name (str): Database name.
        collection (str): Collection that stores people and their embeddings.

    """

    model_config = SettingsConfigDict(
        env_prefix="DB_", env_file=ENV_FILE_PATH, env_file_encoding="utf-8", extra="ignore"
    )

    url: str = "mongodb://localhost:27017/"
    name: str = "ddfr_db"
    collection: str = "people"


class PathSettings(BaseSettings):
    """File system settings (env prefix ``LOG_``).

    Attributes:
        logfolder (str): Directory for rotating log files.

    """

    model_config = SettingsConfigDict(
        env_prefix="LOG_", env_file=ENV_FILE_PATH, env_file_encoding="utf-8", extra="ignore"
    )

    logfolder: str = os.path.join(ROOT_DIR, "logs")


class APISettings(BaseSettings):
    """HTTP service settings (env prefix ``APP_``).

    Attributes:
        host (str): Bind address.
        port (int): Bind port.
        app_name (str): Title shown in the OpenAPI docs.
        description (str): Description shown in the OpenAPI docs.
        app_version (str): Service version.
        tollerance (float): Minimum cosine similarity (0-1) required to accept a
            match. Higher = stricter.
        max_upload_mb (int): Maximum size of a single uploaded or streamed image.
        max_photos (int): Maximum number of photos per enrollment request.
        api_key (Optional[str]): If set, clients must send it (``X-API-Key``
            header, or ``?api_key=`` query parameter for the WebSocket).
        cors_origins (str): Comma separated list of allowed origins (``*`` = any).
        use_https (bool): Serve over TLS when started with ``python app/main.py``.
        keypath (Optional[str]): TLS private key path.
        certpath (Optional[str]): TLS certificate path.

    """

    model_config = SettingsConfigDict(
        env_prefix="APP_", env_file=ENV_FILE_PATH, env_file_encoding="utf-8", extra="ignore"
    )

    host: str = "0.0.0.0"
    port: int = 8000
    app_name: str = "DDFR Face Recognition Service"
    description: str = "Face recognition service backed by MongoDB"
    app_version: str = "2.0.0"
    tollerance: float = 0.45
    max_upload_mb: int = 10
    max_photos: int = 10
    api_key: Optional[str] = None
    cors_origins: str = "*"
    use_https: bool = False
    keypath: Optional[str] = None
    certpath: Optional[str] = None


database_settings = DatabaseSettings()
path_settings = PathSettings()
api_settings = APISettings()
