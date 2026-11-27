"""
================================================================================
src/graph/nodes/retriever.py  -  NODE 3: SEARCH CHROMA WITH ONE QUERY
================================================================================

PURPOSE
-------
This node takes ONE search query, asks Chroma for the 10 closest chunks
(RETRIEVE_K), and ADDS them to state["retrieved_chunks"].

The graph runs it:
    once                for a clear question      (query = the original question)
    4 times, together   for an ambiguous question (one run per expanded query)

Each chunk it gives back is a plain dictionary:
    {
      "chunk_id": "F05_load_structure",    "label": "F05:load_structure",
      "fund_name": "Sahyadri Small Cap Fund",    "section": "load_structure",
      "source": "F05_sahyadri_small_cap_fund.pdf",
      "text": "Fund: Sahyadri Small Cap Fund | ... Exit load ...",
      "distance": 0.41,                   ← smaller = closer in meaning
      "query": "exit load small cap"      ← which query found it
    }

WHAT PROBLEM DOES IT SOLVE
--------------------------
This is the "R" in RAG. The LLM can't read all 110 chunks for every question.
So we send it only the chunks closest in meaning to the question.

How "closest in meaning" works:
    1. The query is turned into 1,536 numbers, by the SAME embedding model
       ingest.py used for the chunks.
    2. Chroma compares those numbers with every stored chunk's numbers.
    3. It gives back the 10 chunks with the smallest DISTANCE.

We keep "query" on each chunk, so the trace shows WHICH expanded query found it.
We keep "distance", so the deduplicator can keep the best copy of a repeated chunk.

WHERE IT FITS
-------------
    ambiguity_checker (clear)   ──►  retriever × 1  ─┐
    query_expander  (ambiguous) ──►  retriever × 4  ─┤   ← THIS FILE
                                                     ▼
                                                deduplicator

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   one embedding call per query (to embed the query).
    It also needs data/chroma_db/, created by src/ingestion/ingest.py.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.nodes.retriever

EXPECTED OUTPUT
---------------
    Query: exit load small cap
       1. F05:load_structure           distance 0.6x
       2. F04:load_structure           distance 0.7x
       ...
      10. ...
    (The exact distances depend on the embedding model.)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from src.config import RETRIEVE_K, get_vector_store
# From our settings file:
#   RETRIEVE_K           10: how many chunks each search gives back
#   get_vector_store()   the shared Chroma collection (filled by ingest.py)

from src.graph.state import RetrieverInput
# The small input each retriever run receives: {"query": "..."}.


# ==============================================================================
# SECTION 1 - THE NODE
# ==============================================================================

def retriever(state: RetrieverInput) -> dict:
    # Takes ONE query (not the whole state). Gives back one key:
    # retrieved_chunks, a list of 10 chunk dictionaries.
    """Search Chroma with one query and add the top RETRIEVE_K chunks to retrieved_chunks."""
    # The function's one-line description.

    query = state["query"]
    # The one query this run is responsible for.

    results = get_vector_store().similarity_search_with_score(query, k=RETRIEVE_K)
    # Search Chroma. It gives back a list of (Document, distance) pairs,
    # closest first.
    #   k=RETRIEVE_K   how many: 10
    # Chroma's default distance is "L2": 0 means the same meaning, and a
    # bigger number means less similar.

    chunks = []
    # The results, as plain dictionaries, go here.

    for document, distance in results:
        # Go through the 10 results. Each one is a pair, unpacked into two names.

        chunks.append({
            # Make one dictionary per result.

            **document.metadata,
            # Copy every tag that ingest.py stored: chunk_id, label, fund_id,
            # fund_name, category, section, section_title, source.
            #   **dict   "spread" a dictionary's keys and values into this one

            "text": document.page_content,
            # The chunk's text, with its "Fund: ... | Section: ..." header line.

            "distance": round(float(distance), 4),
            # How close it is. Rounded to 4 decimals, so the trace is easy to read.
            #   float(...)    make sure it's a normal Python number
            #   round(x, 4)   keep 4 digits after the decimal point

            "query": query,
            # Which query found this chunk.
        })

    return {"retrieved_chunks": chunks}
    # Give back the 10 chunks.

# Here, we can notice: this node gives back {"retrieved_chunks": [10 chunks]}.
# It doesn't know if it's the only run, or one of 4 runs at the same time.
# The reducer in state.py (operator.add) takes care of joining the 4 lists
# into one list of 40.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.nodes.retriever

    query = "exit load small cap"
    # A test query.

    result = retriever({"query": query})
    # Call the node with one query.

    print(f"Query: {query}")
    # Show the query.

    for rank, chunk in enumerate(result["retrieved_chunks"], start=1):
        # Go through the 10 chunks, numbered from 1.

        print(f"  {rank:>2}. {chunk['label']:<28} distance {chunk['distance']}")
        # Print the rank, label and distance.
        #   :>2    right-align the rank in 2 characters (" 1", "10")
        #   :<28   pad the label to 28 characters, so the columns line up