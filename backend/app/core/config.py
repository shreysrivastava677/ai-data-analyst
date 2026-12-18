from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

# Resolve project root: two levels up from this file (core/ -> app/ -> backend/)
_THIS_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _THIS_DIR.parent.parent
_PROJECT_ROOT = _BACKEND_DIR.parent

# Find .env: check project root first, then backend dir, then CWD
def _find_env_file() -> str:
    for candidate in [_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env", Path.cwd() / ".env"]:
        if candidate.is_file():
            return str(candidate)
    return ".env"  # fallback

class Settings(BaseSettings):
    # API Keys
    # SERVICE_API_KEY is the production server-to-server credential. APP_API_KEY
    # remains as a backwards-compatible fallback for local and Cloud Run deploys.
    SERVICE_API_KEY: str = ""
    APP_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    LLM_MODEL: str = "gemini-3.8-flash"

    
    # Application limits
    MAX_FILES_PER_SESSION: int = 5
    MAX_FILE_SIZE_MB: int = 25
    SESSION_TTL_HOURS: int = 24
    QUERY_TIMEOUT_SECONDS: int = 10
    
    # Storage
    DATASET_BUCKET: str = ""
    database_url: str = "sqlite:////app/data/analyst.db"
    upload_dir: Path = Path("/app/data/uploads")
    artifact_dir: Path = Path("/app/data/artifacts")

    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

settings = Settings()


def configured_api_key() -> str:
    """Return the effective internal API key without exposing it to clients."""
    return (settings.SERVICE_API_KEY or settings.APP_API_KEY or "").strip()

# Ensure storage directories exist
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.artifact_dir.mkdir(parents=True, exist_ok=True)
