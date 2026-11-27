"""
================================================================================
src/graph/nodes/reranker.py  -  NODE 5: RE-SCORE THE CHUNKS AND KEEP THE BEST 5
================================================================================

PURPOSE
-------
This node takes the unique chunks from the deduplicator (10 to 20 of them),
scores each one against the ORIGINAL question with a cross-encoder model
(BAAI/bge-reranker-base), and keeps only the top 5 (RERANK_TOP_N), best first.

WHAT PROBLEM DOES IT SOLVE
--------------------------
Vector search (the retriever) is fast but rough. It turns the question into
numbers, and each chunk into numbers, SEPARATELY. Then it compares the
numbers. It never reads the question and a chunk TOGETHER. So two chunks with
nearly the same text get nearly the same distance, even if only one of them
is about the right fund:

    Question: "What is the exit load of Sahyadri Small Cap Fund?"   (illustrative numbers)

    Vector search (rough)                      Reranker (reads both together)
    1. F04_load_structure (Mid Cap)   0.62     1. F05_load_structure (Small Cap)  8.4
    2. F05_load_structure (Small Cap) 0.63     2. F04_load_structure (Mid Cap)    2.1
    3. F05_fund_at_a_glance           0.71     3. F05_fund_at_a_glance            1.7

A cross-encoder reads the question AND the chunk as ONE input. So it notices
that only one chunk says "Small Cap". The right chunk moves to the top, and
the LLM reads it first.

This is the step that should RAISE RAGAS Context Precision (useful chunks at
the top) and LOWER Noise Sensitivity (wrong-fund chunks confusing the LLM).

WHY SCORE AGAINST THE ORIGINAL QUESTION
---------------------------------------
For an ambiguous question, we searched with 4 expanded queries. But the final
answer must answer what the USER asked. So "useful" is judged against the
user's own words, not against the expanded queries.

WHERE IT FITS
-------------
    deduplicator
          │   10-20 unique chunks
          ▼
    reranker   ← THIS FILE
          │   best 5 chunks
          ▼
    generator

WHAT IT NEEDS IN .env
---------------------
    Nothing. The reranker runs on your own CPU, with no API call.
    The first run downloads the model from Hugging Face (about 1 GB).

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.nodes.reranker

    The demo first calls the retriever, so it needs OPENAI_API_KEY and
    data/chroma_db/ (from src/ingestion/ingest.py).

EXPECTED OUTPUT
---------------
    Question: What is the exit load of Sahyadri Small Cap Fund?
    Before rerank (vector order): F05:load_structure, F04:load_structure, ...
    After rerank (top 5):
      1. F05:load_structure           score   x.xx
      2. ...
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from src.config import RERANK_TOP_N, get_reranker
# From our settings file:
#   RERANK_TOP_N     5: how many chunks to keep
#   get_reranker()   the shared cross-encoder. It's loaded the first time a
#                    question reaches this node, and reused after that.

from src.graph.state import GraphState
# The shape of the shared state. Used only in the type hint.


# ==============================================================================
# SECTION 1 - THE NODE
# ==============================================================================

def reranker(state: GraphState) -> dict:
    # Takes the state (question and unique_chunks are needed). Gives back one
    # key: reranked_chunks, the best 5 chunks, each with a rerank_score.
    """Score every unique chunk against the original question and keep the top RERANK_TOP_N."""
    # The function's one-line description.

    question = state["question"]
    # Always the user's ORIGINAL question.

    chunks = state.get("unique_chunks", [])
    # The deduplicated chunks from the previous node. [] if there are none.

    if not chunks:
        # Is the list empty? (For example, if the vector store is empty.)

        return {"reranked_chunks": []}
        # Then give back an empty list, instead of calling the model with
        # nothing and crashing.

    pairs = [(question, chunk["text"]) for chunk in chunks]
    # Make one (question, chunk text) pair for each chunk.
    #   [("What is the exit load ...?", "Fund: Sahyadri Small Cap Fund | ..."), ...]

    scores = get_reranker().predict(pairs)
    # The cross-encoder reads each pair TOGETHER, and gives back one score per pair.
    #   a HIGHER score = MORE relevant
    #   the scores are not limited to 0-1: they can be negative, or above 1
    # The scores come back in the SAME order as the pairs.

    scored = []
    # The chunks, each with its score attached, go here.

    for chunk, score in zip(chunks, scores):
        # Go through the chunks and their scores side by side.
        #   zip(a, b)   pairs up the 1st of a with the 1st of b, the 2nd with
        #               the 2nd, and so on

        scored.append({**chunk, "rerank_score": round(float(score), 4)})
        # Make a COPY of the chunk, with one extra key: rerank_score.
        #   {**chunk, ...}   copy every key of chunk into a new dictionary,
        #                    then add rerank_score

    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    # Sort the list by score, highest first.
    #   key=lambda c: c["rerank_score"]   sort by each chunk's score
    #   reverse=True                      highest first (the default is lowest first)

    return {"reranked_chunks": scored[:RERANK_TOP_N]}
    # Give back only the best 5.
    #   scored[:5]   positions 0 to 4: the first 5 items

# Here, we can notice: we COPY each chunk ({**chunk, ...}) instead of adding
# the score to the original. So the original chunk is still in unique_chunks,
# unchanged. That lets run.py show the order BEFORE and AFTER reranking.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.nodes.reranker

    from src.graph.nodes.retriever import retriever
    # Imported here, ONLY for this demo: we need real chunks to rerank.

    question = "What is the exit load of Sahyadri Small Cap Fund?"
    # The test question.

    retrieved = retriever({"query": question})["retrieved_chunks"]
    # 10 chunks from vector search, in vector order.

    print(f"Question: {question}")
    # Show the question.

    print("Before rerank (vector order):", ", ".join(c["label"] for c in retrieved[:5]))
    # The first 5 labels in VECTOR order.
    #   ", ".join(...)   join the labels with ", " between them

    result = reranker({"question": question, "unique_chunks": retrieved})
    # Rerank those 10 chunks.

    print("After rerank (top 5):")
    # A title line.

    for rank, chunk in enumerate(result["reranked_chunks"], start=1):
        # Go through the reranked top 5, numbered from 1.

        print(f"  {rank}. {chunk['label']:<28} score {chunk['rerank_score']:>6.2f}")
        # Print the rank, label and score.
        #   :>6.2f   right-align in 6 characters, with 2 decimals