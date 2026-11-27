"""
================================================================================
src/graph/nodes/deduplicator.py  -  NODE 4: REMOVE REPEATED CHUNKS
================================================================================

PURPOSE
-------
This node takes every chunk in state["retrieved_chunks"], and keeps only ONE
copy of each chunk_id. When a chunk appears more than once, it keeps the copy
with the SMALLEST distance (the best match). The result goes into
state["unique_chunks"], sorted best first.

    ambiguous question:  4 queries × 10 chunks = 40  →  after dedup ≈ 15-20
    clear question:      1 query  × 10 chunks = 10  →  after dedup = 10 (nothing repeats)

This node runs for BOTH kinds of question. For a clear question it simply
passes the 10 chunks through. Running it every time keeps the graph simple:
every path goes retriever → deduplicator → reranker.

WHAT PROBLEM DOES IT SOLVE
--------------------------
The 4 expanded queries are similar, so they find many of the same chunks:

    query 1 "Bluechip Fund Direct expense ratio"   → F01_nav_expense, F02_nav_expense, F01_fund_at_a_glance ...
    query 2 "Bluechip Fund Regular expense ratio"  → F01_nav_expense, F02_nav_expense, F03_nav_expense ...

Without dedup, the reranker would score F01_nav_expense 4 times, and the top 5
sent to the LLM could hold the SAME chunk 3 times. The LLM would then see less
real information, and Context Precision and Recall would both drop.

    before: [F01_nav, F02_nav, F01_nav, F01_glance, F02_nav, F01_nav, ...]
    after : [F01_nav, F02_nav, F01_glance, ...]    ← each chunk once, best distance kept

WHY "BEST DISTANCE", NOT "FIRST SEEN"
-------------------------------------
The 4 retrievers run at the same time. Which one finishes first can change
from run to run. If we kept the FIRST copy we saw, the result could change
between two runs of the same question. Keeping the copy with the best
distance gives the same result every time.

WHERE IT FITS
-------------
    retriever (× 1 or × 4)
          │
          ▼
    deduplicator   ← THIS FILE
          │
          ▼
    reranker

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model is called. Plain Python.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.nodes.deduplicator

    The demo uses hand-made chunks, so it needs no API key and no Chroma.

EXPECTED OUTPUT
---------------
    Before: 6 chunks → After: 3 chunks
      F01_nav_expense        distance 0.30
      F02_nav_expense        distance 0.35
      F01_fund_at_a_glance   distance 0.50
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from src.graph.state import GraphState
# The shape of the shared state. Used only in the type hint.
# This node needs nothing else: no model, no database.


# ==============================================================================
# SECTION 1 - THE NODE
# ==============================================================================

def deduplicator(state: GraphState) -> dict:
    # Takes the state (retrieved_chunks is needed). Gives back one key:
    # unique_chunks, with one copy of each chunk, best distance first.
    """Keep one copy of each chunk_id (the one with the smallest distance), sorted best first."""
    # The function's one-line description.

    best_by_id = {}
    # A dictionary: chunk_id → the best copy of that chunk we've seen so far.
    # It starts empty.

    for chunk in state.get("retrieved_chunks", []):
        # Go through every retrieved chunk, from every retriever run.
        #   state.get(key, [])   the value for key, or [] if the key isn't there.
        #                        So an empty state doesn't crash.

        chunk_id = chunk["chunk_id"]
        # This chunk's ID, e.g. "F01_nav_expense".

        current_best = best_by_id.get(chunk_id)
        # The copy we already kept for this ID, or None if this is the first time.
        #   .get(key)   the value for key, or None if it isn't there

        if current_best is None or chunk["distance"] < current_best["distance"]:
            # Keep this copy if EITHER:
            #   it's the first time we see this ID (current_best is None), OR
            #   this copy is closer than the one we kept (smaller distance)

            best_by_id[chunk_id] = chunk
            # Store this copy as the best one for this ID.

    unique = sorted(best_by_id.values(), key=lambda c: c["distance"])
    # Take the one-per-ID chunks, and sort them, smallest distance first.
    #   best_by_id.values()          the stored chunks (one per ID)
    #   key=lambda c: c["distance"]  sort by each chunk's distance.
    #                                "lambda c: c['distance']" is a tiny
    #                                one-line function: give it a chunk c,
    #                                it gives back c's distance.

    return {"unique_chunks": unique}
    # Give back the deduplicated list.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.nodes.deduplicator

    fake_retrieved = [
        # Hand-made chunks that repeat on purpose.
        # They only have the two fields the deduplicator reads.

        {"chunk_id": "F01_nav_expense", "distance": 0.45},
        {"chunk_id": "F02_nav_expense", "distance": 0.35},
        {"chunk_id": "F01_nav_expense", "distance": 0.30},
        # The same ID as the first one, but CLOSER. This copy should be kept.

        {"chunk_id": "F01_fund_at_a_glance", "distance": 0.50},
        {"chunk_id": "F02_nav_expense", "distance": 0.40},
        # A repeat, but further away than 0.35. Should be dropped.

        {"chunk_id": "F01_nav_expense", "distance": 0.60},
        # A repeat, and the furthest of all. Should be dropped.
    ]

    result = deduplicator({"retrieved_chunks": fake_retrieved})
    # Call the node.

    print(f"Before: {len(fake_retrieved)} chunks → After: {len(result['unique_chunks'])} chunks")
    # Should say 6 → 3.

    for chunk in result["unique_chunks"]:
        # Go through the kept chunks.

        print(f"  {chunk['chunk_id']:<22} distance {chunk['distance']:.2f}")
        # Print each one.
        #   :.2f   write the number with 2 decimals: 0.3 → 0.30