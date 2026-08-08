from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader
import secrets

from app.core.config import configured_api_key

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(api_key: str = Security(api_key_header)):
    """Validate the API Key if one is configured."""
    expected_api_key = configured_api_key()
    if expected_api_key:
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing API Key",
            )
        if not secrets.compare_digest(api_key, expected_api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API Key",
            )
    return api_key
