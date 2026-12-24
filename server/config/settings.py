from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = SERVER_DIR.parent


class Settings(BaseSettings):
    """Process-level settings read from the environment / .env file.

    Detection thresholds live in engine_config.py, not here.
    """

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Application
    APP_NAME: str = "Integrity Engine API"
    APP_VERSION: str = "0.1.0"
    APP_DESCRIPTION: str = "Multimodal submission integrity and plagiarism detection"
    DEBUG: bool = False

    # Server
    SERVER_HOST: str = "127.0.0.1"
    SERVER_PORT: int = 8080
    WORKERS: int = Field(default=1, ge=1)

    # Optional API token. When empty the API is open (local use).
    AI_AUTH_TOKEN: str | None = None

    # Where models are cached and API batches are stored
    MODEL_CACHE_DIR: Path = SERVER_DIR / "ML_MODELS"
    DATA_DIR: Path = PROJECT_DIR / "data" / "batches"
    ENGINE_CONFIG_PATH: Path | None = None

    # Batch queue
    JOB_MAX_ATTEMPTS: int = Field(default=3, ge=1)
    JOB_STALE_SECONDS: float = Field(default=30, ge=5)
    JOB_TIMEOUT_SECONDS: float = Field(default=4 * 3600, gt=0)

    # External search
    SEARCH_PROVIDER: str = "tavily"
    TAVILY_API_KEY: str | None = None
    TAVILY_API_KEY_FALLBACK: str | None = None
    EXA_API_KEY: str | None = None
    WIKIPEDIA_USER_AGENT_CONTACT: str | None = None
    INTEGRITY_OFFLINE: bool = False


settings = Settings()
