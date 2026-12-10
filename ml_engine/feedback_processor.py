"""Feedback aggregation gated strictly by verified human review."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import StudentFeedback


@dataclass(frozen=True)
class FeedbackSummary:
    total_count: int
    verified_count: int
    unverified_ignored_count: int
    category_counts: dict[str, int] = field(default_factory=dict)
    average_rating: float | None = None


def summarize_verified_feedback(session: Session) -> FeedbackSummary:
    """Summarize only human-verified feedback rows; unverified entries are excluded from training sets."""
    all_rows = list(session.scalars(select(StudentFeedback)))
    verified = [r for r in all_rows if r.verified_by_reviewer]
    cats = Counter(r.error_category or r.feedback_type for r in verified if (r.error_category or r.feedback_type))
    ratings = [float(r.rating) for r in verified if r.rating is not None]
    avg = round(sum(ratings) / len(ratings), 3) if ratings else None
    return FeedbackSummary(
        total_count=len(all_rows),
        verified_count=len(verified),
        unverified_ignored_count=len(all_rows) - len(verified),
        category_counts=dict(cats),
        average_rating=avg,
    )
