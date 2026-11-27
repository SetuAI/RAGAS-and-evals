"""
================================================================================
eval/collect_answers.py  -  RUN BOTH SYSTEMS ON THE GOLDEN SET ONCE, SAVE EVERYTHING
================================================================================

PURPOSE
-------
This file sends every question in the golden set through BOTH systems:
    naive      src/naive_rag.py           (retrieve 5, loose prompt)
    pipeline   src/graph/build_graph.py   (ambiguity check → expand → retrieve
                                           → dedup → rerank → grounded answer)

and saves, for every question and every system:
    - the answer
    - the 5 chunks the LLM read: their TEXT and their fund:section LABELS
    - for the pipeline: the ambiguity decision and the expanded queries

into ONE file:  eval/results/answers_<set>.json

The three scoring scripts read that file:
    eval/retrieval_metrics.py   Precision@K, Recall@K, F1@K   (uses the labels)
    eval/custom_judges.py       our own LLM judges            (uses answer + chunk texts + reference)
    eval/run_ragas.py           RAGAS                         (uses answer + chunk texts + reference)

WHAT PROBLEM DOES IT SOLVE
--------------------------
If each scoring script ran the two systems again by itself:
    - we would pay for the same 50 LLM answers three times
    - the LLM could word an answer a little differently each time, so our
      judges and RAGAS would be scoring DIFFERENT answers. Comparing them
      would not be fair.

    without this file:  run → score A     run → score B     run → score C    (3 different sets of answers)
    with this file:     run once → answers_v1.json → score A, B and C        (the same answers for all)

Making the answers once, and scoring them many times, is also how evaluation
works in real teams: making answers costs money, scoring is repeated often.

WHERE IT FITS
-------------
    eval/datasets/golden_set_v1.json
          │
          ▼
    eval/collect_answers.py   ← THIS FILE   (runs naive + pipeline on every question)
          │
          ▼
    eval/results/answers_v1.json
          │
          ├──► eval/retrieval_metrics.py
          ├──► eval/custom_judges.py
          └──► eval/run_ragas.py

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY. It also needs data/chroma_db/ (from src/ingestion/ingest.py).

HOW TO RUN (from the project folder)
------------------------------------
    python -m eval.collect_answers             (golden_set_v1.json)
    python -m eval.collect_answers --set v2    (Session 5.3)

    About 2-4 minutes for 25 questions (the reranker runs on the CPU).

EXPECTED OUTPUT
---------------
    Golden set v1: 25 questions
    [ 1/25] Q01 clear        What is the exit load of Sahyadri Small Cap Fund?
    [ 2/25] Q02 clear        Who manages Sahyadri Corporate Bond Fund and since when?
    ...
    Saved → eval/results/answers_v1.json
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import argparse
# "argparse" reads the --set option from the command line (v1 or v2).

import json
# "json" reads the golden set file, and writes the answers file.

from datetime import datetime
# "datetime" gives the current date and time. We stamp the answers file with
# the time it was made.

from pathlib import Path
# "Path" builds file paths that work on every operating system.

from src.config import PROJECT_ROOT
# The project folder, so our paths work from any folder.

from src.graph.build_graph import build_graph
# Our full pipeline.

from src.naive_rag import naive_answer
# The "before" version.


# ==============================================================================
# SECTION 1 - WHERE THE FILES ARE
# ==============================================================================

DATASET_DIR = PROJECT_ROOT / "eval" / "datasets"
# Where golden_set_v1.json lives.

RESULTS_DIR = PROJECT_ROOT / "eval" / "results"
# Where answers and scores are saved. This folder is not pushed to Git.


def load_golden_set(set_name: str) -> list[dict]:
    # Takes a set name like "v1". Gives back the list of test questions from
    # eval/datasets/golden_set_v1.json.
    """Read eval/datasets/golden_set_<set_name>.json and return the list of questions."""
    # The function's one-line description.

    path = DATASET_DIR / f"golden_set_{set_name}.json"
    # The file's full path, e.g. .../eval/datasets/golden_set_v1.json

    return json.loads(path.read_text(encoding="utf-8"))
    # Read the file, and turn its JSON text into a Python list of dictionaries:
    #   [{"id": "Q01", "type": "clear", "question": "...", "reference": "...", "relevant": [...]}, ...]


def answers_path(set_name: str) -> Path:
    # Takes a set name. Gives back the path of its answers file.
    # The three scoring scripts call this too, so everyone uses the same path.
    """The file where collected answers for this set are saved; the scoring scripts read it."""
    # The function's one-line description.

    return RESULTS_DIR / f"answers_{set_name}.json"
    # e.g. .../eval/results/answers_v1.json


# ==============================================================================
# SECTION 2 - RUNNING ONE QUESTION THROUGH BOTH SYSTEMS
# ==============================================================================

def run_both(graph, item: dict) -> dict:
    # Takes the compiled graph and ONE golden-set item. Runs the question
    # through both systems. Gives back the item, plus both systems' outputs.
    """Run one golden-set question through the naive system and the pipeline; return both outputs."""
    # The function's one-line description.

    question = item["question"]
    # The test question.

    naive = naive_answer(question)
    # Run the naive system: {"answer": ..., "chunks": [5 chunks]}.

    state = graph.invoke({"question": question})
    # Run the full pipeline. It gives back the final state, with every key filled in.

    return {
        # Give back everything about this question, as one dictionary.

        **item,
        # Copy id, type, question, reference and relevant from the golden set.
        #   **item   spread the item's keys and values into this dictionary

        "naive": {
            # The naive system's output.

            "answer": naive["answer"],
            # Its answer.

            "contexts": [c["text"] for c in naive["chunks"]],
            # The TEXT of the 5 chunks it read. The LLM judges and RAGAS use these.

            "labels": [c["label"] for c in naive["chunks"]],
            # The LABELS of those chunks ("F05:load_structure", ...).
            # Precision@K and Recall@K use these.
        },

        "pipeline": {
            # Our pipeline's output.

            "answer": state["answer"],
            # Its answer.

            "contexts": [c["text"] for c in state["reranked_chunks"]],
            # The text of the 5 chunks the generator actually read.

            "labels": [c["label"] for c in state["reranked_chunks"]],
            # Their labels.

            "citations": state.get("citations", []),
            # The chunk IDs the answer cites.

            "is_ambiguous": state["is_ambiguous"],
            # What the ambiguity checker decided.

            "queries": state.get("queries", []),
            # The 4 expanded queries, or [] for a clear question.
        },
    }

# Here, we can notice: both systems store "answer", "contexts" and "labels"
# under the SAME key names. So every scoring script can loop over
# ["naive", "pipeline"] and score both in exactly the same way.


# ==============================================================================
# SECTION 3 - MAIN
# ==============================================================================

def main() -> None:
    # Takes nothing. Reads --set, runs every question through both systems,
    # and saves the answers file.
    """Run both systems on every golden-set question and save the results."""
    # The function's one-line description.

    parser = argparse.ArgumentParser(description="Run both systems on the golden set and save their answers.")
    # Create the command-line reader.

    parser.add_argument("--set", default="v1", help="Which golden set to use: v1 (Session 5.2) or v2 (Session 5.3)")
    # An optional --set value. If it isn't typed, it's "v1".

    args = parser.parse_args()
    # Read what was typed. Now args.set holds "v1" (or "v2").

    golden = load_golden_set(args.set)
    # The test questions.

    print(f"Golden set {args.set}: {len(golden)} questions")
    # Should say 25 for v1.

    graph = build_graph()
    # Build the pipeline ONCE, and reuse it for every question.

    records = []
    # One record per question goes here.

    for i, item in enumerate(golden, start=1):
        # Go through the questions, numbered from 1.

        print(f"[{i:>2}/{len(golden)}] {item['id']} {item['type']:<12} {item['question']}")
        # Show progress, e.g. "[ 3/25] Q03 clear        What is the minimum SIP ...?"
        #   :>2    right-align the number in 2 characters
        #   :<12   pad the type to 12 characters

        records.append(run_both(graph, item))
        # Run both systems, and keep the result.

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    # Create eval/results/ if it doesn't exist yet.
    #   parents=True    also create any missing folders above it
    #   exist_ok=True   don't complain if it already exists

    output = {"set": args.set, "created": datetime.now().isoformat(timespec="seconds"), "records": records}
    # Everything to save: which set, when it was made, and the records.
    #   datetime.now().isoformat(timespec="seconds")   e.g. "2026-11-27T10:15:42"

    answers_path(args.set).write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    # Save it as a JSON file.
    #   json.dumps(...)       Python data → JSON text
    #   indent=2              spread it over many lines, so people can read it
    #   ensure_ascii=False    keep signs like "→" as they are, not as codes

    print(f"Saved → {answers_path(args.set).relative_to(PROJECT_ROOT)}")
    # Show where it was saved, as a short path from the project folder.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m eval.collect_answers

    main()
    # Do everything above.