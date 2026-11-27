"""
================================================================================
DEPENDENCIES.PY — OBJECTS THE ROUTES SHARE
================================================================================

PURPOSE
-------
Builds the compiled LangGraph once and hands the same object to every request.
Building it is cheap, but the models it uses (LLM client, Chroma, the 1 GB
reranker) are cached inside src/config.py, so reusing one graph keeps every
request fast after the first.

    first request  : build graph → load reranker (slow, once)
    later requests : reuse both (fast)
================================================================================
"""

from functools import lru_cache

from src.graph.build_graph import build_graph


@lru_cache                                     # Build once, return the same graph on every call
def get_graph():
    """Return the compiled factsheet fact-checker graph."""
    return build_graph()
