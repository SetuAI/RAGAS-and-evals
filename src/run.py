"""
================================================================================
src/run.py  -  ASK ONE QUESTION AND SEE EVERY STEP OF THE PIPELINE
================================================================================

PURPOSE
-------
This is the command-line entry point. It sends one question through the full
graph and prints:
    1. the final answer and its citations
    2. a TRACE of every step: the ambiguity decision, the 4 queries (if any),
       how many chunks at each stage, the top 5 after reranking, and the time taken

With --naive, it also runs src/naive_rag.py on the same question, and prints
that answer underneath, so you can compare the two side by side.

WHAT PROBLEM DOES IT SOLVE
--------------------------
If we printed only the final answer, a wrong answer would tell us nothing
about WHERE it went wrong. The trace shows each step's output:

    wrong answer + the right chunk IS in the top 5       → the generator failed
                                                           (a faithfulness problem)
    wrong answer + the right chunk is NOT in the top 5   → retrieval or reranking failed
                                                           (a recall / precision problem)
    an ambiguous question marked "clear"                 → the ambiguity checker failed

These are the same kinds of failure RAGAS measures, seen one question at a time.

WHERE IT FITS
-------------
    you, in the terminal
          │
          ▼
    src/run.py   ← THIS FILE
          │
          ├──► src/graph/build_graph.py   (the full pipeline)
          └──► src/naive_rag.py           (only with --naive)

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY. It also needs data/chroma_db/ (from src/ingestion/ingest.py).

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.run "What is the expense ratio of the bluechip fund?"
    python -m src.run "What is the NAV of Sahyadri Gold Fund?" --naive

EXPECTED OUTPUT
---------------
    ==================== ANSWER ====================
    Sahyadri has two funds with 'Bluechip' in the name: ...
    Citations: ['F01_nav_expense', 'F02_nav_expense']

    ==================== TRACE =====================
    Ambiguous        : True  ('bluechip fund' matches two schemes ...)
    Expanded queries :
        1. Sahyadri Bluechip Fund Direct Plan expense ratio
        ...
    Chunks retrieved : 40  → after dedup: 17  → after rerank: 5
    Top 5 after rerank:
        1. F01:nav_expense              score   x.xx
        ...
    Time taken       : x.x seconds
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import argparse
# "argparse" reads what the user types on the command line, and turns it into
# named values. Here: the question, and the optional --naive switch.

import time
# "time" lets us measure how long the pipeline takes.
#   time.perf_counter()   a precise clock reading, in seconds

from src.graph.build_graph import build_graph
# Builds and compiles the 6-node graph.

from src.naive_rag import naive_answer
# The "before" version. Used only with --naive.


# ==============================================================================
# SECTION 1 - PRINTING THE TRACE
# ==============================================================================

def print_trace(state: dict, seconds: float) -> None:
    # Takes the graph's final state and the time taken. Prints the answer,
    # then what happened at each step. Gives back nothing.
    """Print the answer and what happened at each step of the graph."""
    # The function's one-line description.

    print("\n" + "=" * 20 + " ANSWER " + "=" * 20)
    # A title line. "=" * 20 repeats "=" 20 times.

    print(state["answer"])
    # The final answer text.

    print("Citations:", state.get("citations", []))
    # The chunk IDs the answer cites.

    print("\n" + "=" * 20 + " TRACE " + "=" * 21)
    # Another title line.

    print(f"Ambiguous        : {state['is_ambiguous']}  ({state['ambiguity_reason']})")
    # What ambiguity_checker decided, and why.

    if state.get("queries"):
        # Are there expanded queries? (Only for ambiguous questions. For a
        # clear question this key isn't in the state, so .get() gives None,
        # which counts as False.)

        print("Expanded queries :")
        # A title.

        for i, q in enumerate(state["queries"], start=1):
            # Go through the queries, numbered from 1.

            print(f"    {i}. {q}")
            # Print each query.

    print(f"Chunks retrieved : {len(state.get('retrieved_chunks', []))}"
          f"  → after dedup: {len(state.get('unique_chunks', []))}"
          f"  → after rerank: {len(state.get('reranked_chunks', []))}")
    # How many chunks at each stage:
    #   retrieved   10 (clear) or 40 (ambiguous)
    #   dedup       repeats removed
    #   rerank      the top 5
    # Three f-strings written next to each other inside one print() are
    # joined into one line.

    print("Top 5 after rerank:")
    # A title.

    for rank, chunk in enumerate(state.get("reranked_chunks", []), start=1):
        # Go through the top 5, numbered from 1.

        print(f"    {rank}. {chunk['label']:<28} score {chunk['rerank_score']:>6.2f}")
        # Print each chunk's label and rerank score.

    print(f"Time taken       : {seconds:.1f} seconds")
    # How long the whole graph took, with 1 decimal.


# ==============================================================================
# SECTION 2 - MAIN
# ==============================================================================

def main() -> None:
    # Takes nothing. Reads the command line, runs the graph, prints the trace,
    # and (with --naive) runs the naive version too.
    """Read the question from the command line, run the pipeline, print the trace."""
    # The function's one-line description.

    parser = argparse.ArgumentParser(description="Ask the Sahyadri factsheet fact-checker a question.")
    # Create the command-line reader. The description shows with --help.

    parser.add_argument("question", help="The question, in quotes")
    # The question. Required. Put it in quotes, so it counts as ONE value.

    parser.add_argument("--naive", action="store_true", help="Also show the naive RAG answer")
    # An optional switch.
    #   action="store_true"   if --naive is typed, args.naive is True; if not, False

    args = parser.parse_args()
    # Read what the user typed. Now args.question and args.naive hold the values.

    graph = build_graph()
    # Build the pipeline.

    start = time.perf_counter()
    # Start the clock.

    final_state = graph.invoke({"question": args.question})
    # Run the full graph. We start it with only the question. It gives back
    # the final state, with every key filled in.

    seconds = time.perf_counter() - start
    # Stop the clock: the time now, minus the time we started.

    print_trace(final_state, seconds)
    # Print the answer and the trace.

    if args.naive:
        # Was --naive typed?

        naive = naive_answer(args.question)
        # Run the naive version on the same question.

        print("\n" + "=" * 17 + " NAIVE RAG ANSWER " + "=" * 13)
        print(naive["answer"])
        print("Chunks used:", ", ".join(c["label"] for c in naive["chunks"]))
        # Show its answer, and the labels of the 5 chunks it used.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.run "your question"

    main()
    # Do everything above.