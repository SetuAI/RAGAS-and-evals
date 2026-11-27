"""
================================================================================
src/ingestion/ingest.py  -  EMBED ALL CHUNKS AND SAVE THEM IN CHROMA
================================================================================

PURPOSE
-------
This file runs the whole one-time setup, in this order:

    10 PDFs ──► pdf_loader ──► chunker ──► 110 chunks
                                              │
                                              ▼
                              OpenAI embedding model (1,536 numbers per chunk)
                                              │
                                              ▼
                              Chroma vector store  (data/chroma_db/)

After it has run once, the retriever can search the chunks. Run it again
only when the PDFs change, or when the chunking code changes.

WHAT PROBLEM DOES IT SOLVE
--------------------------
Problem 1: duplicates when you run it twice.
    If we just ADDED the chunks every time, running ingest twice would store
    220 chunks: every chunk twice. Then the retriever's top 10 would hold
    the same text twice. So we EMPTY the collection first, then add.

        run 1:  empty → add 110 → 110 chunks
        run 2:  empty → add 110 → 110 chunks   (not 220)

Problem 2: keeping the tags.
    Chroma stores each chunk's text, its embedding AND its tags (fund_id,
    section, label ...). We keep every tag. So later the retriever can say
    "F05:load_structure", and the evaluation can check it against the
    golden set.

WHERE IT FITS
-------------
    src/ingestion/pdf_loader.py                 (PDF → clean text)
          │
          ▼
    src/ingestion/chunker.py                    (clean text → 110 chunks)
          │
          ▼
    src/ingestion/ingest.py   ← THIS FILE       (chunks → embeddings → Chroma)
          │
          ▼
    data/chroma_db/   ──►  read by src/graph/nodes/retriever.py and src/naive_rag.py

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   to embed the chunks. 110 short chunks cost well under
                     1 US cent with text-embedding-3-small.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.ingestion.ingest

EXPECTED OUTPUT
---------------
    Loading and chunking factsheets ...
    Built 110 chunks
    Clearing old collection 'sahyadri_factsheets' ...
    Embedding and saving to /.../data/chroma_db ...
    Stored 110 chunks

    Chunks per fund:
      F01  Sahyadri Bluechip Fund               11
      ...
      F10  Sahyadri Corporate Bond Fund         11

    Test search: "exit load small cap"
      1. F05:load_structure
      2. F04:load_structure
      3. ...
    (The test-search order depends on the embedding model; F05 should be at or near the top.)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from collections import Counter
# "Counter" counts how many times each value appears in a list.
#   Counter(["F01", "F01", "F02"])  →  {"F01": 2, "F02": 1}
# Here, we use it to count the chunks per fund.

from langchain_core.documents import Document
# "Document" is LangChain's standard box for one piece of text. It holds:
#   page_content   the text itself
#   metadata       a dictionary of tags about the text
# Chroma's add_documents() expects a list of these.

from src.config import CHROMA_DIR, COLLECTION_NAME, get_vector_store
# From our settings file:
#   CHROMA_DIR          where the database is saved (data/chroma_db/)
#   COLLECTION_NAME     the collection's name ("sahyadri_factsheets")
#   get_vector_store()  the shared Chroma object

from src.ingestion.chunker import build_all_chunks
# Gives us all 110 tagged chunks.


# ==============================================================================
# SECTION 1 - TURNING OUR CHUNKS INTO LANGCHAIN DOCUMENTS
# ==============================================================================

def to_documents(chunks: list[dict]) -> list[Document]:
    # Takes our chunk dictionaries. Gives back LangChain Documents, with the
    # text in page_content and every other field in metadata.
    """Turn each chunk dict into a LangChain Document with the text and all tags as metadata."""
    # The function's one-line description.

    documents = []
    # The converted Documents go here.

    for chunk in chunks:
        # One chunk at a time.

        metadata = {key: value for key, value in chunk.items() if key != "text"}
        # Copy every field EXCEPT "text" into a new dictionary.
        # A DICTIONARY COMPREHENSION: a "for" inside { }.
        #   chunk.items()      the (key, value) pairs of the chunk
        #   if key != "text"   skip the text: it goes into page_content instead
        # So metadata holds: chunk_id, label, fund_id, fund_name, category,
        # section, section_title, source.

        documents.append(Document(page_content=chunk["text"], metadata=metadata))
        # Make one Document and add it to the list.
        #   page_content   the text that gets embedded and later shown to the LLM
        #   metadata       the tags that travel with the chunk through every step

    return documents
    # Give back the 110 Documents.

# Here, we can notice: Chroma only accepts SIMPLE tag values: text, numbers,
# True/False. All our tags are plain text, so Chroma takes them as they are.


# ==============================================================================
# SECTION 2 - THE INGESTION STEPS
# ==============================================================================

def ingest() -> None:
    # Takes nothing. Builds the chunks, empties the old collection, embeds the
    # chunks, saves them, and prints a summary. Gives back nothing (None).
    """Build all chunks, clear the old collection, embed the chunks and save them in Chroma."""
    # The function's one-line description.

    print("Loading and chunking factsheets ...")
    # Tell the user what's happening.

    chunks = build_all_chunks()
    # PDFs → cleaned text → 110 tagged chunks.

    print(f"Built {len(chunks)} chunks")
    # Should say 110.

    documents = to_documents(chunks)
    # Turn them into Documents, so Chroma can accept them.

    ids = [chunk["chunk_id"] for chunk in chunks]
    # The ID for each chunk, in the same order: ["F01_fund_at_a_glance", ...].
    # We give Chroma OUR readable IDs. If we didn't, it would make random ones.

    vector_store = get_vector_store()
    # Open the Chroma collection (or create it, the first time).

    print(f"Clearing old collection '{COLLECTION_NAME}' ...")
    # Tell the user.

    vector_store.reset_collection()
    # Delete everything in this collection. So a second run doesn't store
    # every chunk twice.

    print(f"Embedding and saving to {CHROMA_DIR} ...")
    # Tell the user.

    vector_store.add_documents(documents=documents, ids=ids)
    # For each Document, Chroma:
    #   1. sends page_content to the OpenAI embedding model → gets back 1,536 numbers
    #   2. saves the text, the numbers, the metadata and the ID in data/chroma_db/
    # This is the only line in the file that costs money.

    stored = vector_store.get()
    # Read back EVERYTHING now in the collection. It gives back a dictionary
    # with lists: stored["ids"], stored["metadatas"], stored["documents"].

    print(f"Stored {len(stored['ids'])} chunks")
    # Should match "Built 110 chunks" above. If it doesn't, something was lost.

    print("\nChunks per fund:")
    # A title line.

    counts = Counter((m["fund_id"], m["fund_name"]) for m in stored["metadatas"])
    # Count the chunks per fund.
    #   (m["fund_id"], m["fund_name"])   a pair like ("F01", "Sahyadri Bluechip Fund")
    #   for m in stored["metadatas"]     one pair per stored chunk
    # Counter counts how many times each pair appears.

    for (fund_id, fund_name), count in sorted(counts.items()):
        # Go through the counts, sorted so F01 comes first.
        #   counts.items()   gives ((fund_id, fund_name), count) pairs
        #   (fund_id, fund_name), count   unpacks both parts at once

        print(f"  {fund_id}  {fund_name:<36} {count}")
        # Each fund should show 11.

    query = "exit load small cap"
    # A small test search, to prove that search works end to end.

    print(f'\nTest search: "{query}"')
    # A title line.

    for rank, doc in enumerate(vector_store.similarity_search(query, k=3), start=1):
        # Search, and go through the top 3 results, numbered from 1.
        #   similarity_search(query, k=3)   the 3 chunks closest to the query
        #   enumerate(..., start=1)         gives (1, first), (2, second), ...

        print(f"  {rank}. {doc.metadata['label']}")
        # Print each result's label. F05:load_structure should be at or near the top.

    # Here, we can notice: F04:load_structure (Mid Cap) will probably appear
    # right after F05. Their text is nearly the same. That's exactly why the
    # pipeline adds a reranker later: to make sure the RIGHT fund's chunk is
    # the one the LLM reads first.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.ingestion.ingest
    # When another file imports this one, nothing below runs.

    ingest()
    # Do the full ingestion.