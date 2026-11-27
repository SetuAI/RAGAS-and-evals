"""
================================================================================
src/naive_rag.py  -  THE "BEFORE" VERSION: RETRIEVE 5, ANSWER WITH NO RULES
================================================================================

PURPOSE
-------
This file is the simplest possible RAG system. We keep it ONLY to compare
against our pipeline:

    question ──► Chroma top 5 chunks ──► LLM with a loose prompt ──► answer

No ambiguity check, no expansion, no dedup, no reranker, no grounding rules,
no citations.

It gives back the same SHAPE of result as our pipeline: {"answer", "chunks"}.
So the evaluation scripts can score both systems in exactly the same way.

WHAT PROBLEM DOES IT SOLVE
--------------------------
A score like "faithfulness = 0.96" means little by itself. Is 0.96 good?
Compared to what? This file gives the answer to "compared to what":

    Metric             Naive RAG   Our pipeline
    Faithfulness          ?           ?        ← the gap shows what the grounding rules add
    Context Recall        ?           ?        ← the gap shows what expansion adds
    Context Precision     ?           ?        ← the gap shows what the reranker adds

Failures you can show in class:
    "What is the NAV of Sahyadri Gold Fund?"   (the fund doesn't exist)
        naive    → may make up a NAV
        pipeline → "Not found in the documents."
    "What is the expense ratio of the bluechip fund?"
        naive    → ONE number, often without saying which fund or plan
        pipeline → all four numbers, labelled, then asks which one you hold

A FAIR COMPARISON
-----------------
The naive version uses the SAME LLM, the SAME temperature, the SAME embedding
model and the SAME number of chunks (5) as our pipeline. The ONLY differences
are the missing steps and the loose prompt. So any gap in the scores comes
from the steps we added, and nothing else.

WHERE IT FITS
-------------
    data/chroma_db/
          │
          ├──► src/graph/build_graph.py   (our pipeline)
          └──► src/naive_rag.py   ← THIS FILE   (the baseline)
                     │
                     ▼
          eval/collect_answers.py   (runs both, saves both)

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   one embedding call (the query) and one gpt-4o-mini call.
    It also needs data/chroma_db/, created by src/ingestion/ingest.py.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.naive_rag "What is the NAV of Sahyadri Gold Fund?"

EXPECTED OUTPUT
---------------
    Question : What is the NAV of Sahyadri Gold Fund?
    Chunks   : F08:nav_expense, F01:nav_expense, ...
    Answer   : (whatever the LLM writes; no citations, no "Not found" rule)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import sys
# "sys" gives us sys.argv: the list of words typed on the command line.
#   python -m src.naive_rag What is the NAV
#   sys.argv  →  ["...naive_rag.py", "What", "is", "the", "NAV"]

from src.config import RERANK_TOP_N, get_llm, get_vector_store
# From our settings file:
#   RERANK_TOP_N         5: the same number of chunks our pipeline sends
#   get_llm()            the same chat model our pipeline uses
#   get_vector_store()   the same Chroma collection

from src.graph.prompts import NAIVE_PROMPT
# The loose prompt: "Use the context below to help answer the question."


# ==============================================================================
# SECTION 1 - THE NAIVE PIPELINE
# ==============================================================================

def naive_answer(question: str) -> dict:
    # Takes a question. Gives back the answer and the 5 chunks it used:
    #   {"answer": "...", "chunks": [5 chunk dictionaries]}
    """Retrieve the top RERANK_TOP_N chunks and answer with the loose prompt."""
    # The function's one-line description.

    documents = get_vector_store().similarity_search(question, k=RERANK_TOP_N)
    # Search Chroma with the question, and take the 5 closest chunks.
    # Straight from vector search: no expansion, no dedup, no reranking.

    chunks = [{**doc.metadata, "text": doc.page_content} for doc in documents]
    # Turn each Document into a dictionary, the same shape our pipeline's
    # chunks have. So the evaluation code can read both the same way.
    #   {**doc.metadata, ...}   copy all the tags (chunk_id, label, ...)
    #   "text": ...             add the chunk's text

    context = "\n\n".join(chunk["text"] for chunk in chunks)
    # Join the 5 chunk texts into one text, with an empty line between them.
    # Here, we can notice: NO [chunk_id] labels. So the LLM couldn't cite
    # even if it wanted to.

    answer = get_llm().invoke(NAIVE_PROMPT.format(question=question, chunks=context)).content
    # Fill the loose prompt, send it, and take the answer text.
    #   NAIVE_PROMPT.format(...)   fill {question} and {chunks}
    #   get_llm().invoke(...)      send it to gpt-4o-mini
    #   .content                   the reply's text

    return {"answer": answer, "chunks": chunks}
    # Give back the answer and the chunks used.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.naive_rag "your question"

    question = " ".join(sys.argv[1:]) or "What is the NAV of Sahyadri Gold Fund?"
    # The question typed after the command.
    #   sys.argv[1:]   every word AFTER the script name ([0] is the script itself)
    #   " ".join(...)  join the words back into one sentence
    #   or "..."       if nothing was typed, the join gives "" (empty), so use
    #                  the Gold Fund example instead

    result = naive_answer(question)
    # Run the naive pipeline.

    print("Question :", question)
    print("Chunks   :", ", ".join(c["label"] for c in result["chunks"]))
    print("Answer   :", result["answer"])
    # Show the question, the labels of the 5 chunks used, and the answer.