"""
================================================================================
SCHEMAS.PY — THE SHAPE OF EVERY REQUEST AND RESPONSE
================================================================================

PURPOSE
-------
Pydantic models that describe what the API accepts and returns. FastAPI uses
them to:
    1. reject bad input automatically (e.g. an empty question → 422 error)
    2. draw the interactive docs at http://localhost:8000/docs

Only the shapes that the frontend relies on are written as models. Endpoints
that return large, file-shaped data (fund facts, eval CSV rows) return plain
dicts, so a new column in a CSV never breaks the API.
================================================================================
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field


# ==============================================================================
# SECTION 1 - ASK A QUESTION
# ==============================================================================

class AskRequest(BaseModel):
    """Body of POST /api/ask and POST /api/ask/stream."""
    question: str = Field(..., min_length=3, max_length=500, description="The user's question")
    compare_naive: bool = Field(False, description="Also run naive RAG on the same question")


class ChunkOut(BaseModel):
    """One chunk as the UI shows it. Scores are None when that step did not score it."""
    chunk_id: str                              # "F05_load_structure"  → what citations use
    label: str                                 # "F05:load_structure"  → what the golden set uses
    fund_id: str
    fund_name: str
    section: str
    section_title: str = ""
    text: str
    distance: Optional[float] = None           # Vector distance from the retriever (smaller = closer)
    rerank_score: Optional[float] = None       # Cross-encoder score 0-1 from the reranker (bigger = better)
    query: Optional[str] = None                # Which (expanded) query found this chunk


class NaiveOut(BaseModel):
    """The naive RAG answer, for side-by-side comparison."""
    answer: str
    chunks: list[ChunkOut]


class AskResponse(BaseModel):
    """Everything the graph produced for one question, plus timing."""
    question: str
    is_ambiguous: bool
    ambiguity_reason: str
    queries: list[str]                         # Empty for a clear question
    retrieved_count: int                       # 10 (clear) or 40 (ambiguous)
    unique_chunks: list[ChunkOut]              # After dedup, in vector order (best distance first)
    reranked_chunks: list[ChunkOut]            # The top 5 the generator read, best first
    answer: str
    citations: list[str]
    seconds: float
    naive: Optional[NaiveOut] = None


# ==============================================================================
# SECTION 2 - HEALTH
# ==============================================================================

class HealthResponse(BaseModel):
    status: Literal["ok"]
    openai_key: bool                           # True if OPENAI_API_KEY is set (the key itself is never returned)
    chunks_in_store: int                       # 110 after ingest; 0 means "run ingest first"
    funds: int


# ==============================================================================
# SECTION 3 - EVALUATION JOBS
# ==============================================================================

EvalStep = Literal["collect_answers", "retrieval_metrics", "custom_judges", "run_ragas"]
# Only these four eval scripts can be started from the UI. Anything else → 422.


class EvalRunRequest(BaseModel):
    step: EvalStep
    set: str = Field("v1", pattern=r"^v\d+$")  # "v1", "v2" … — the pattern blocks paths like "../x"


class JobOut(BaseModel):
    id: str
    step: str
    set: str
    status: Literal["running", "finished", "failed"]
    returncode: Optional[int] = None
    started: str
    log: list[str]                             # Last lines printed by the script
