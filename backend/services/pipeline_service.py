"""
================================================================================
PIPELINE_SERVICE.PY — RUN THE GRAPH FOR THE API (ONE-SHOT OR STREAMED)
================================================================================

PURPOSE
-------
Two ways to run the same graph from src/graph/build_graph.py:

    run_pipeline(question)    → waits for the whole graph, returns one result
    stream_pipeline(question) → yields one event per node AS IT FINISHES,
                                so the UI can light up each step live

How streaming works
-------------------
graph.stream(..., stream_mode="updates") yields what each node returned, the
moment it returns:

    {"ambiguity_checker": {"is_ambiguous": True, "ambiguity_reason": "..."}}
    {"query_expander":    {"queries": [...4 queries...]}}
    {"retriever":         {"retrieved_chunks": [...10...]}}    ← 4 of these when expanded
    {"deduplicator":      {"unique_chunks": [...]}}
    {"reranker":          {"reranked_chunks": [...5...]}}
    {"generator":         {"answer": "...", "citations": [...]}}

We forward each one to the browser as a Server-Sent Event (SSE): plain text
lines "event: <name>" + "data: <json>" followed by a blank line.

We also merge the updates ourselves into a final state (the same thing
graph.invoke() would return), so the last "done" event carries the full result.
================================================================================
"""

# ==============================================================================
# SECTION 1 - IMPORTS
# ==============================================================================

import json                                    # Turns Python dicts into JSON text for SSE
import time                                    # perf_counter() for per-node timings
from typing import Iterator

from backend.dependencies import get_graph     # The shared compiled graph
from src.naive_rag import naive_answer         # The "before" system, for comparison

CHUNK_FIELDS = ("chunk_id", "label", "fund_id", "fund_name", "section", "section_title",
                "text", "distance", "rerank_score", "query")
# The chunk fields the UI needs. Anything else in the chunk dict is dropped.


# ==============================================================================
# SECTION 2 - SMALL HELPERS
# ==============================================================================

def slim(chunk: dict) -> dict:
    """Keep only the fields the UI needs (missing scores become None)."""
    return {key: chunk.get(key) for key in CHUNK_FIELDS}


def merge_update(state: dict, update: dict) -> None:
    """Merge one node's update into our running copy of the state.

    retrieved_chunks is JOINED (like the operator.add reducer in state.py);
    every other field simply replaces the old value.
    """
    for key, value in update.items():
        if key == "retrieved_chunks":
            state[key] = state.get(key, []) + value
        else:
            state[key] = value


def build_result(question: str, state: dict, seconds: float, compare_naive: bool) -> dict:
    """Shape a finished graph state into the AskResponse dict."""
    result = {
        "question": question,
        "is_ambiguous": bool(state.get("is_ambiguous")),
        "ambiguity_reason": state.get("ambiguity_reason", ""),
        "queries": state.get("queries", []),
        "retrieved_count": len(state.get("retrieved_chunks", [])),
        "unique_chunks": [slim(c) for c in state.get("unique_chunks", [])],
        "reranked_chunks": [slim(c) for c in state.get("reranked_chunks", [])],
        "answer": state.get("answer", ""),
        "citations": state.get("citations", []),
        "seconds": round(seconds, 2),
        "naive": None,
    }
    if compare_naive:
        result["naive"] = run_naive(question)
    return result


def run_naive(question: str) -> dict:
    """Run naive RAG and shape its result like the pipeline's chunks."""
    naive = naive_answer(question)
    return {"answer": naive["answer"], "chunks": [slim(c) for c in naive["chunks"]]}


def sse(event: str, data: dict) -> str:
    """Format one Server-Sent Event: 'event: name\\ndata: {json}\\n\\n'."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# ==============================================================================
# SECTION 3 - ONE-SHOT RUN
# ==============================================================================

def run_pipeline(question: str, compare_naive: bool = False) -> dict:
    """Run the whole graph and return the final result in one piece."""
    start = time.perf_counter()
    state = get_graph().invoke({"question": question})   # Same call as src/run.py
    return build_result(question, state, time.perf_counter() - start, compare_naive)


# ==============================================================================
# SECTION 4 - STREAMED RUN
# ==============================================================================

def node_payload(node: str, update: dict) -> dict:
    """What the UI needs from each node's update (small, so events stay light)."""
    if node == "retriever":                    # One event per parallel retriever run
        chunks = update.get("retrieved_chunks", [])
        return {"query": chunks[0]["query"] if chunks else "", "count": len(chunks),
                "chunks": [slim(c) for c in chunks]}
    if node == "deduplicator":
        return {"count": len(update.get("unique_chunks", [])),
                "chunks": [slim(c) for c in update.get("unique_chunks", [])]}
    if node == "reranker":
        return {"chunks": [slim(c) for c in update.get("reranked_chunks", [])]}
    return update                              # ambiguity_checker, query_expander, generator: already small


def stream_pipeline(question: str, compare_naive: bool = False) -> Iterator[str]:
    """Yield SSE text: 'start', one event per node, optional 'naive', then 'done' (or 'error')."""
    start = time.perf_counter()
    state: dict = {"question": question}
    yield sse("start", {"question": question})

    try:
        for chunk in get_graph().stream({"question": question}, stream_mode="updates"):
            # Each chunk looks like {"node_name": {...what the node returned...}}
            for node, update in chunk.items():
                update = update or {}          # A node that returns nothing yields None
                merge_update(state, update)
                elapsed_ms = round((time.perf_counter() - start) * 1000)
                yield sse("node", {"node": node, "elapsed_ms": elapsed_ms, **node_payload(node, update)})

        seconds = time.perf_counter() - start
        result = build_result(question, state, seconds, compare_naive=False)
        if compare_naive:                      # Sent as its own event so the main answer shows first
            yield sse("naive", run_naive(question))
        yield sse("done", result)

    except Exception as error:                 # Report the problem to the UI instead of cutting the stream
        yield sse("error", {"message": f"{type(error).__name__}: {error}"})
