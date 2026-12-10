"""Initial schema with users, profiles, quotas, history, RAG pgvector, images, and ML tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 08:50:00
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

from database.models import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        bind.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_tsv_gin "
                "ON knowledge_chunks USING gin (search_tsv)"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
