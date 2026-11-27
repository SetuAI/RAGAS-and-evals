"""
================================================================================
tests/test_deduplicator.py  -  CHECK THAT REPEATED CHUNKS ARE REMOVED CORRECTLY
================================================================================

PURPOSE
-------
Automatic checks on src/graph/nodes/deduplicator.py. We give it hand-made
chunks, so no API key and no Chroma are needed.
    1. No chunk_id appears twice in the output.
    2. When a chunk repeats, the copy with the SMALLEST distance is kept.
    3. The output is sorted best first (smallest distance first).
    4. A list with no repeats (a clear question) passes through at full size.
    5. An empty input gives an empty output, not a crash.

WHAT PROBLEM DOES IT SOLVE
--------------------------
If the deduplicator kept the wrong copy, or left repeats, the reranker could
send the same chunk to the LLM three times. Nothing would crash. The scores
would just be lower, and it would be hard to find out why. These tests catch
that directly.

WHERE IT FITS
-------------
    src/graph/nodes/deduplicator.py
          │
          ▼
    tests/test_deduplicator.py   ← THIS FILE   (run with pytest)

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model, no database.

HOW TO RUN (from the project folder)
------------------------------------
    pytest tests/test_deduplicator.py -v

EXPECTED OUTPUT
---------------
    tests/test_deduplicator.py::test_no_repeats_in_output PASSED
    tests/test_deduplicator.py::test_keeps_best_distance PASSED
    tests/test_deduplicator.py::test_sorted_best_first PASSED
    tests/test_deduplicator.py::test_clear_question_passes_through PASSED
    tests/test_deduplicator.py::test_empty_input PASSED
    5 passed
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from src.graph.nodes.deduplicator import deduplicator
# The node we're testing.


# ==============================================================================
# SECTION 1 - A HELPER
# ==============================================================================

def chunk(chunk_id: str, distance: float) -> dict:
    # Takes an ID and a distance. Gives back a tiny fake chunk with only the
    # two fields the deduplicator reads.
    """Make a minimal fake chunk with only the fields the deduplicator reads."""
    # The function's one-line description.

    return {"chunk_id": chunk_id, "distance": distance}
    # e.g. chunk("A", 0.4) → {"chunk_id": "A", "distance": 0.4}


# ==============================================================================
# SECTION 2 - THE TESTS
# ==============================================================================

def test_no_repeats_in_output():
    # Check: each ID appears only once in the output.
    """Three IDs, some repeated, come out as exactly three chunks."""
    # The function's one-line description.

    retrieved = [chunk("A", 0.4), chunk("B", 0.3), chunk("A", 0.2), chunk("C", 0.5), chunk("B", 0.6)]
    # Five chunks, but only three different IDs: A, B, C.

    unique = deduplicator({"retrieved_chunks": retrieved})["unique_chunks"]
    # Run the node, and take its output list.

    ids = [c["chunk_id"] for c in unique]
    # The IDs in the output.

    assert len(ids) == len(set(ids)) == 3
    # No repeats (list length = set length), and exactly 3 chunks.
    #   a == b == c   True only if all three are equal


def test_keeps_best_distance():
    # Check: of three copies of A, the closest one (0.2) is kept.
    """When a chunk repeats, the copy with the smallest distance survives."""
    # The function's one-line description.

    retrieved = [chunk("A", 0.4), chunk("A", 0.2), chunk("A", 0.9)]
    # Three copies of A, at 0.4, 0.2 and 0.9.

    unique = deduplicator({"retrieved_chunks": retrieved})["unique_chunks"]
    # Run the node.

    assert unique == [chunk("A", 0.2)]
    # Only one copy is left: the one at 0.2.


def test_sorted_best_first():
    # Check: the output is in order of distance, smallest first.
    """The output is sorted by distance, smallest first."""
    # The function's one-line description.

    retrieved = [chunk("A", 0.5), chunk("B", 0.1), chunk("C", 0.3)]
    # Three different chunks, out of order.

    unique = deduplicator({"retrieved_chunks": retrieved})["unique_chunks"]
    # Run the node.

    assert [c["chunk_id"] for c in unique] == ["B", "C", "A"]
    # The order must be B (0.1), C (0.3), A (0.5).


def test_clear_question_passes_through():
    # Check: 10 different chunks (one retriever run) all come through.
    """Ten different chunks, as from one retriever run, are all kept."""
    # The function's one-line description.

    retrieved = [chunk(f"C{i}", i / 10) for i in range(10)]
    # 10 chunks with different IDs: C0 to C9, at 0.0 to 0.9.

    unique = deduplicator({"retrieved_chunks": retrieved})["unique_chunks"]
    # Run the node.

    assert len(unique) == 10
    # Nothing was removed.


def test_empty_input():
    # Check: no chunks, or no key at all, gives an empty list (not a crash).
    """An empty or missing retrieved_chunks gives an empty list."""
    # The function's one-line description.

    assert deduplicator({"retrieved_chunks": []})["unique_chunks"] == []
    # An empty list in → an empty list out.

    assert deduplicator({})["unique_chunks"] == []
    # The key missing entirely → still an empty list.