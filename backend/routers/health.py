"""
HEALTH.PY — GET /api/health

Tells the UI whether the backend is ready: is the OpenAI key set, and has
ingest.py filled Chroma? The header of the UI shows a green or amber dot from this.
"""

import os

from fastapi import APIRouter

from backend.routers.funds import load_funds
from backend.schemas import HealthResponse
from src.config import get_vector_store

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    try:
        chunks = len(get_vector_store().get(include=[])["ids"])   # include=[] → only IDs, no text or vectors
    except Exception:                                              # Chroma folder missing or unreadable
        chunks = 0
    return HealthResponse(
        status="ok",
        openai_key=bool(os.getenv("OPENAI_API_KEY")),              # True/False only; never the key itself
        chunks_in_store=chunks,
        funds=len(load_funds()),
    )
