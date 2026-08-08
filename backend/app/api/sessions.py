from fastapi import APIRouter, Depends
from app.core.database import get_db
from app.core.config import settings
import uuid
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
import os

router = APIRouter()


def _ensure_session(db: Session, session_id: str) -> tuple[datetime, bool]:
    """Create or renew a session idempotently.

    Idempotent recovery lets the frontend reuse its persisted UUID after a
    backend restart instead of falling into a create/authenticate rerun loop.
    """
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.SESSION_TTL_HOURS)
    existing = db.execute(
        text("SELECT session_id FROM sessions WHERE session_id = :sid"),
        {"sid": session_id},
    ).scalar_one_or_none()

    recovered = existing is not None
    if recovered:
        db.execute(
            text("UPDATE sessions SET expires_at = :exp WHERE session_id = :sid"),
            {"sid": session_id, "exp": expires_at.isoformat()},
        )
    else:
        try:
            db.execute(
                text("INSERT INTO sessions (session_id, expires_at) VALUES (:sid, :exp)"),
                {"sid": session_id, "exp": expires_at.isoformat()},
            )
        except IntegrityError:
            # A simultaneous reconnect created the same UUID first.
            db.rollback()
            recovered = True
            db.execute(
                text("UPDATE sessions SET expires_at = :exp WHERE session_id = :sid"),
                {"sid": session_id, "exp": expires_at.isoformat()},
            )

    db.commit()
    os.makedirs(os.path.join(settings.upload_dir, session_id), exist_ok=True)
    return expires_at, recovered


@router.post("/")
def create_session(db: Session = Depends(get_db)):
    session_id = str(uuid.uuid4())
    expires_at, _ = _ensure_session(db, session_id)
    return {"session_id": session_id, "expires_at": expires_at}


@router.put("/{session_id}")
def recover_session(session_id: uuid.UUID, db: Session = Depends(get_db)):
    """Idempotently renew or recreate a persisted frontend session."""
    normalized_session_id = str(session_id)
    expires_at, recovered = _ensure_session(db, normalized_session_id)
    return {
        "session_id": normalized_session_id,
        "expires_at": expires_at,
        "recovered": recovered,
    }
