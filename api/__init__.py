"""REST API routers for Next.js Web App, Telegram Mini App, RAG, jobs, and admin analytics."""

from __future__ import annotations

from fastapi import APIRouter

from api.admin import router as admin_router
from api.feedback import router as feedback_router
from api.generation import router as generation_router
from api.rag import router as rag_router
from api.users import router as users_router

api_router = APIRouter(prefix="/api")
api_router.include_router(users_router)
api_router.include_router(generation_router)
api_router.include_router(rag_router)
api_router.include_router(feedback_router)
api_router.include_router(admin_router)

__all__ = ["api_router"]
