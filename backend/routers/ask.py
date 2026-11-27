"""
ASK.PY — ASK THE PIPELINE A QUESTION

    POST /api/ask         → waits for the full answer, returns it as one JSON object
    POST /api/ask/stream  → streams one Server-Sent Event per graph node (what the UI uses)

Both endpoints are plain `def` (not `async def`). The graph is synchronous
code, so FastAPI runs each request in a worker thread and one slow question
never blocks the others.
"""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from backend.schemas import AskRequest, AskResponse
from backend.services.pipeline_service import run_pipeline, stream_pipeline

router = APIRouter(tags=["ask"])


@router.post("/ask", response_model=AskResponse)
def ask(body: AskRequest) -> dict:
    """Run the full graph (and naive RAG if asked) and return everything at once."""
    return run_pipeline(body.question.strip(), body.compare_naive)


@router.post("/ask/stream")
def ask_stream(body: AskRequest) -> StreamingResponse:
    """Stream the graph's progress: start → node × N → (naive) → done."""
    return StreamingResponse(
        stream_pipeline(body.question.strip(), body.compare_naive),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},   # Stop proxies from holding events back
    )
