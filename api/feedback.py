"""Student feedback API endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.deps import db_session_dep, get_current_user
from api.schemas import FeedbackCreateRequest
from database.models import User
from database.repository import get_generated_document_for_user, record_student_feedback

router = APIRouter(tags=["feedback"])


@router.post("/feedback")
def submit_feedback(
    body: FeedbackCreateRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(db_session_dep),
) -> dict:
    doc_uuid: uuid.UUID | None = None
    if body.document_id:
        try:
            doc_uuid = uuid.UUID(body.document_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid document_id.") from exc
        if get_generated_document_for_user(session, document_id=doc_uuid, user_id=user.id) is None:
            raise HTTPException(status_code=404, detail="Document not found.")

    msg_uuid: uuid.UUID | None = None
    if body.message_id:
        try:
            msg_uuid = uuid.UUID(body.message_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid message_id.") from exc

    fb = record_student_feedback(
        session,
        user_id=user.id,
        feedback_type=body.feedback_type,
        document_id=doc_uuid,
        message_id=msg_uuid,
        rating=body.rating,
        feedback_text=body.feedback_text,
        error_category=body.error_category,
    )
    return {
        "id": str(fb.id),
        "feedback_type": fb.feedback_type,
        "verified_by_reviewer": fb.verified_by_reviewer,
        "created_at": fb.created_at.isoformat(),
    }
