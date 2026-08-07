from fastapi import APIRouter, Depends
from app.core.database import get_db
from app.core.config import settings
import uuid
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text
import os

router = APIRouter()

@router.post("/")
def create_session(db: Session = Depends(get_db)):
    session_id = str(uuid.uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.SESSION_TTL_HOURS)
    
    db.execute(
        text("INSERT INTO sessions (session_id, expires_at) VALUES (:sid, :exp)"),
        {"sid": session_id, "exp": expires_at.isoformat()}
    )
    db.commit()
    
    # Create session directory
    session_dir = os.path.join(settings.upload_dir, session_id)
    os.makedirs(session_dir, exist_ok=True)
    
    return {"session_id": session_id, "expires_at": expires_at}
