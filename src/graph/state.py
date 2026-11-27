"""
================================================================================
src/graph/state.py  -  THE SHARED DATA THAT FLOWS THROUGH THE GRAPH
================================================================================

PURPOSE
-------
This file defines the STATE: one dictionary that every node reads from and
writes to. A node never calls the next node itself. It only gives back the
keys it changed, and LangGraph adds them to the state before the next node
runs.

    question ──► ambiguity_checker ──► writes is_ambiguous, ambiguity_reason
                 query_expander    ──► writes queries
                 retriever (x1/x4) ──► ADDS to retrieved_chunks
                 deduplicator      ──► writes unique_chunks
                 reranker          ──► writes reranked_chunks
                 generator         ──► writes answer, citations

WHAT PROBLEM DOES IT SOLVE
--------------------------
For an ambiguous question, 4 retrievers run at the same time, and each one
gives back 10 chunks. If retrieved_chunks were a normal key, each retriever
would REPLACE what the others wrote. We would silently lose 30 chunks:

    normal key   : [] → A writes 10 → B writes 10 (A's 10 are gone) → ... = 10 chunks
    reducer key  : [] → A adds 10   → B adds 10   → C adds 10 → D adds 10 = 40 chunks

So retrieved_chunks gets a REDUCER (operator.add). A reducer tells LangGraph
how to combine two writes to the same key. operator.add on two lists joins
them.

WHERE IT FITS
-------------
    src/graph/state.py   ← THIS FILE   (the shape of the shared data)
          │
          ├──► every file in src/graph/nodes/   (reads and writes these keys)
          └──► src/graph/build_graph.py         (StateGraph(GraphState))

WHAT IT NEEDS IN .env
---------------------
    Nothing. This file only describes data.

HOW TO RUN (from the project folder)
------------------------------------
    Not run on its own. Other files import it:
        from src.graph.state import GraphState

EXPECTED OUTPUT
---------------
    None.
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import operator
# "operator" holds Python's plain operators as functions.
#   operator.add(a, b)   is the same as   a + b
# For two lists, a + b JOINS them: [1, 2] + [3] → [1, 2, 3].
# We hand operator.add to LangGraph as the reducer for retrieved_chunks.

from typing import Annotated, TypedDict
# Two tools for describing data:
#   TypedDict   describes a dictionary with FIXED keys, and the type of each
#               value. It only describes; Python doesn't check it.
#   Annotated   attaches extra information to a type. LangGraph reads that
#               extra information to find a key's reducer.


# ==============================================================================
# SECTION 1 - THE MAIN GRAPH STATE
# ==============================================================================

class GraphState(TypedDict, total=False):
    # The keys the graph's shared dictionary can hold.
    #   total=False   no key is REQUIRED at the start. We start the graph with
    #                 only {"question": "..."}, and the nodes fill in the rest.

    question: str
    # The user's original question. No node ever changes it.

    is_ambiguous: bool
    # Written by ambiguity_checker.
    #   True   → go to query_expander (make 4 queries)
    #   False  → go straight to retriever (search once)

    ambiguity_reason: str
    # Written by ambiguity_checker: WHY it decided that. Shown in the trace,
    # and handed to the expander and the generator.

    queries: list[str]
    # Written by query_expander: the 4 search queries. Only for ambiguous questions.

    retrieved_chunks: Annotated[list[dict], operator.add]
    # Written by EVERY retriever run.
    #   list[dict]      a list of chunk dictionaries
    #   operator.add    the reducer: when several nodes write this key, JOIN
    #                   their lists, don't keep only the last one.

    unique_chunks: list[dict]
    # Written by deduplicator: retrieved_chunks with the repeats removed.

    reranked_chunks: list[dict]
    # Written by reranker: the best 5 chunks, best first.

    answer: str
    # Written by generator: the final answer, with [chunk_id] citations.

    citations: list[str]
    # Written by generator: the chunk IDs the answer actually cites.


# ==============================================================================
# SECTION 2 - THE INPUT FOR ONE RETRIEVER RUN
# ==============================================================================

class RetrieverInput(TypedDict):
    # The small input that ONE retriever run receives.

    query: str
    # The one search query this run should use.

# Here, we can notice: the retriever does NOT receive the whole GraphState.
# build_graph.py uses LangGraph's Send() to start each retriever run with its
# OWN small input: {"query": "..."}. That's how 4 copies of the same node can
# search 4 different queries at the same time.