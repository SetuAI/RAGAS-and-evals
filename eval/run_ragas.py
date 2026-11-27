"""
================================================================================
eval/run_ragas.py  -  SCORE BOTH SYSTEMS WITH RAGAS, NEXT TO OUR OWN JUDGES
================================================================================

PURPOSE
-------
This file reads the answers saved by eval/collect_answers.py, and scores them
with four RAGAS metrics (RAGAS 0.4, the "collections" metrics):

    Metric                          Checks                                        Needs the reference?
    ------------------------------  --------------------------------------------  --------------------
    Faithfulness                    every claim in the answer is in the chunks     no
    AnswerRelevancy                 the answer replies to the question             no
    ContextPrecisionWithReference   the useful chunks are at the TOP of the 5      yes
    ContextRecall                   the chunks hold every fact of the reference    yes

Then it prints ONE table:
    - RAGAS scores, naive vs pipeline, and the change between them
    - our own judges' scores (from eval/custom_judges.py) next to the matching RAGAS metric
    - refusal accuracy on the unanswerable questions

WHAT PROBLEM DOES IT SOLVE
--------------------------
Our own judges show HOW LLM-as-judge works. RAGAS gives the same kind of
scores with tested, standard prompts, so the numbers mean the same thing
across projects and teams.

RAGAS also adds Context Precision, which cares about ORDER: a useful chunk at
position 1 scores higher than the same chunk at position 5. That's the metric
that shows whether our reranker helps. Precision@K can't show it.

    Our judge (custom_judges.py)    ↔   RAGAS metric
    Groundedness                    ↔   Faithfulness
    Answer relevance                ↔   AnswerRelevancy
    Completeness (of the ANSWER)    ~   ContextRecall (completeness of the CHUNKS)

    The last pair is close, not the same: completeness checks the answer;
    context recall checks whether the chunks even HAD the facts.

WHY UNANSWERABLE QUESTIONS ARE NOT SENT TO RAGAS
------------------------------------------------
"Not found in the documents." has no claims for faithfulness to check, and
answer relevancy marks a refusal down even when refusing is correct. So for
those 5 questions we report refusal accuracy instead.

WHERE IT FITS
-------------
    eval/results/answers_v1.json         (from eval/collect_answers.py)
    eval/results/custom_judges_v1.json   (from eval/custom_judges.py, optional)
          │
          ▼
    eval/run_ragas.py   ← THIS FILE
          │
          ▼
    eval/results/ragas_v1.csv  +  the comparison table on screen

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY. It uses JUDGE_MODEL and EMBEDDING_MODEL from src/config.py.
    Roughly 300-500 calls for 20 questions × 2 systems × 4 metrics; a few
    cents with gpt-4o-mini.

HOW TO RUN (from the project folder)
------------------------------------
    python -m eval.collect_answers     (once)
    python -m eval.custom_judges       (optional, for the side-by-side columns)
    python -m eval.run_ragas

EXPECTED OUTPUT
---------------
    RAGAS on golden set v1 (20 answerable questions per system)
    Scoring naive: faithfulness ... answer_relevancy ... context_precision ... context_recall ... done
    Scoring pipeline: faithfulness ... answer_relevancy ... context_precision ... context_recall ... done

    Metric                   Naive  Pipeline   Change  | Our judge (naive / pipeline)
    Faithfulness              0.xx      0.xx    +0.xx  | Groundedness      0.xx / 0.xx
    Answer relevancy          0.xx      0.xx    +0.xx  | Answer relevance  0.xx / 0.xx
    Context precision         0.xx      0.xx    +0.xx  |
    Context recall            0.xx      0.xx    +0.xx  | Completeness      0.xx / 0.xx
    Refusal accuracy           x/5       x/5

    Saved → eval/results/ragas_v1.csv
    Lowest pipeline faithfulness: Qxx (0.xx), ... → open these in answers_v1.json and read them yourself
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import argparse
# "argparse" reads the --set option from the command line.

import asyncio
# "asyncio" runs many judge calls at the same time. We keep ONE event loop
# open for the whole run (see LOOP below).

import csv
# "csv" writes one row per question, with every RAGAS score, to a table file.

import json
# "json" reads the answers file, and the custom-judge averages.

import os
# "os" lets us set an environment variable (just below).

os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
# RAGAS sends anonymous usage statistics by default. This switches that off.
#   os.environ                 the environment variables, as a dictionary
#   .setdefault(key, value)    set it ONLY if it isn't already set
#
# Here, we can notice: this line must run BEFORE "import ragas" below,
# because RAGAS reads the setting when it's imported.

from openai import AsyncOpenAI
# OpenAI's ASYNC client. "Async" means it can send many requests at the same
# time without waiting for each one to finish. RAGAS 0.4 sends all its judge
# calls through it, so many questions are scored at once.

from ragas.embeddings import OpenAIEmbeddings as RagasOpenAIEmbeddings
# RAGAS's own embedding wrapper. AnswerRelevancy needs embeddings.
#   "as RagasOpenAIEmbeddings"   give it a different name here, so it isn't
#                                mixed up with LangChain's OpenAIEmbeddings

from ragas.llms import llm_factory
# "llm_factory" builds the judge LLM in the format RAGAS 0.4's metrics expect.

from ragas.metrics.collections import AnswerRelevancy, ContextPrecisionWithReference, ContextRecall, Faithfulness
# The four RAGAS 0.4 metrics we use.
#   AnswerRelevancy is the metric called "Response Relevancy" in older
#   versions and in docs/ragas.md.
# The older "from ragas.metrics import ..." still works in 0.4, but it's
# deprecated (it will be removed), so we use ragas.metrics.collections.

from src.config import EMBEDDING_MODEL, JUDGE_MODEL, PROJECT_ROOT
# From our settings file: the judge model, the embedding model, the project folder.

from eval.collect_answers import RESULTS_DIR, answers_path
# Where collect_answers.py saved its file.

LOOP = asyncio.new_event_loop()
# One event loop, used for EVERY metric and EVERY question, and never closed.
# Why: the AsyncOpenAI client in build_metrics() keeps its network connections
# tied to the loop that first used them. RAGAS's batch_score() creates and
# closes a new loop for each question, so from the 2nd question on the client
# fails with "RuntimeError: Event loop is closed". Sharing one loop avoids that.


SYSTEMS = ["naive", "pipeline"]
# The two systems we compare.

REFUSAL_TEXT = "not found in the documents"
# The same refusal phrase eval/custom_judges.py looks for.


# ==============================================================================
# SECTION 1 - BUILDING THE RAGAS JUDGE AND METRICS
# ==============================================================================

def build_metrics() -> dict:
    # Takes nothing. Builds the judge LLM, the embeddings and the four metrics.
    # Gives back a dictionary:
    #   metric name → (metric object, the list of fields that metric needs)
    """Create the RAGAS judge LLM, embeddings, and the four metric objects."""
    # The function's one-line description.

    client = AsyncOpenAI()
    # One OpenAI connection. It reads OPENAI_API_KEY from the environment
    # (src.config has already loaded .env).

    judge_llm = llm_factory(JUDGE_MODEL, client=client)
    # The judge LLM: the model RAGAS uses to split claims and give verdicts.

    judge_embeddings = RagasOpenAIEmbeddings(client=client, model=EMBEDDING_MODEL)
    # The embedding model. AnswerRelevancy uses it like this: it writes
    # questions from the answer, embeds them, and compares them with the
    # embedded original question.

    return {
        # metric name → (metric object, the fields it needs)

        "faithfulness": (Faithfulness(llm=judge_llm),
                         ["user_input", "response", "retrieved_contexts"]),
        # Faithfulness reads the question, the answer and the chunks.

        "answer_relevancy": (AnswerRelevancy(llm=judge_llm, embeddings=judge_embeddings),
                             ["user_input", "response"]),
        # Answer relevancy reads only the question and the answer.

        "context_precision": (ContextPrecisionWithReference(llm=judge_llm),
                              ["user_input", "reference", "retrieved_contexts"]),
        # Context precision reads the question, the correct answer and the chunks.

        "context_recall": (ContextRecall(llm=judge_llm),
                           ["user_input", "retrieved_contexts", "reference"]),
        # Context recall reads the question, the chunks and the correct answer.
    }

# Here, we can notice: each metric needs a DIFFERENT set of fields. This is
# the table in docs/ragas.md, section 9, written as code. AnswerRelevancy never
# sees the chunks; ContextRecall never sees the answer. That's how RAGAS keeps
# retrieval and generation apart.


# ==============================================================================
# SECTION 2 - TURNING OUR RECORDS INTO RAGAS INPUTS
# ==============================================================================

def ragas_sample(rec: dict, system: str) -> dict:
    # Takes one record and a system name. Gives back every field any of our
    # four metrics might need, under RAGAS's own field names.
    """All fields any of our four metrics might need, using RAGAS's field names."""
    # The function's one-line description.

    return {
        "user_input": rec["question"],
        # RAGAS's name for the question.

        "response": rec[system]["answer"],
        # RAGAS's name for the generated answer.

        "retrieved_contexts": rec[system]["contexts"],
        # RAGAS's name for the list of chunk texts.

        "reference": rec["reference"],
        # RAGAS's name for the correct answer.
    }


def score_system(metrics: dict, records: list[dict], system: str) -> list[dict]:
    # Takes the metrics, the answerable records and a system name. Runs all
    # four metrics over every record. Gives back one row per question.
    """Run all four metrics over every answerable record for one system; return one row per question."""
    # The function's one-line description.

    samples = [ragas_sample(rec, system) for rec in records]
    # One RAGAS sample per question.

    rows = [{"id": rec["id"], "type": rec["type"], "system": system} for rec in records]
    # One row per question, to fill with scores.

    print(f"Scoring {system}:", end=" ", flush=True)
    # Show progress on one line.
    #   end=" "      end with a space, not a line break
    #   flush=True   show it at once, without waiting

    for name, (metric, fields) in metrics.items():
        # Go through the four metrics. Each item is
        #   name → (metric object, fields), unpacked into three names.

        inputs = [{field: sample[field] for field in fields} for sample in samples]
        # For each sample, keep ONLY the fields this metric accepts.
        # Each metric takes only its own fields; giving it extra fields would fail.

        results = LOOP.run_until_complete(metric.abatch_score(inputs))
        # Score every question with this metric. One result per question, in
        # the same order. abatch_score() sends the judge calls at the same time;
        # LOOP.run_until_complete(...) waits until all of them have finished.

        for row, result in zip(rows, results):
            # Go through the rows and the results side by side.

            row[name] = None if result.value is None else round(float(result.value), 3)
            # Store the score (from 0 to 1), rounded to 3 decimals.
            # If RAGAS gave back no score, store None.

        print(name, end=" ... ", flush=True)
        # Show that this metric is done.

    print("done")
    # End the progress line.

    return rows
    # Give back the rows.


def mean(rows: list[dict], metric: str) -> float | None:
    # Takes the rows and a metric name. Gives back the average, skipping None.
    """Average of one metric, skipping questions where RAGAS returned no score."""
    # The function's one-line description.

    values = [r[metric] for r in rows if r.get(metric) is not None]
    # Collect the scores, skipping the questions with no score.

    return sum(values) / len(values) if values else None
    # The average, or None if there were no scores at all.


def fmt(value) -> str:
    # Takes a score (or None). Gives back text to print.
    """Print a score with 2 decimals, or '—' if there is no score."""
    # The function's one-line description.

    return "—" if value is None else f"{value:.2f}"
    # None → "—". A number → 2 decimals.


# ==============================================================================
# SECTION 3 - MAIN
# ==============================================================================

def main() -> None:
    # Takes nothing. Reads the answers, scores both systems with RAGAS, prints
    # the comparison table, and saves a CSV.
    """Score both systems with RAGAS and print the comparison table."""
    # The function's one-line description.

    parser = argparse.ArgumentParser(description="Score both systems with RAGAS.")
    parser.add_argument("--set", default="v1")
    args = parser.parse_args()
    # Read --set from the command line.

    records = json.loads(answers_path(args.set).read_text(encoding="utf-8"))["records"]
    # Read answers_v1.json, and take its records.

    answerable = [r for r in records if r["type"] != "unanswerable"]
    # The questions RAGAS will score.

    unanswerable = [r for r in records if r["type"] == "unanswerable"]
    # The questions we only check for a refusal.

    print(f"RAGAS on golden set {args.set} ({len(answerable)} answerable questions per system)")
    # The title.

    metrics = build_metrics()
    # Build the judge and the four metrics.

    all_rows = {system: score_system(metrics, answerable, system) for system in SYSTEMS}
    # Score both systems. A DICTIONARY COMPREHENSION:
    #   {"naive": [rows...], "pipeline": [rows...]}

    refusals = {system: sum(REFUSAL_TEXT in r[system]["answer"].lower() for r in unanswerable) for system in SYSTEMS}
    # For each system, count how many unanswerable questions it refused.
    #   REFUSAL_TEXT in ...lower()   True if the answer says "not found in the documents"
    #   sum(...)                     counts the True ones

    custom_path = RESULTS_DIR / f"custom_judges_{args.set}.json"
    # The averages saved by eval/custom_judges.py.

    custom = json.loads(custom_path.read_text(encoding="utf-8")) if custom_path.exists() else None
    # Read them if the file exists. If custom_judges.py wasn't run, None.

    side_by_side = {
        # Which of OUR judges sits next to which RAGAS metric:
        #   RAGAS metric → (printed name, key in custom_judges_v1.json)

        "faithfulness": ("Groundedness", "groundedness"),
        "answer_relevancy": ("Answer relevance", "answer_relevance"),
        "context_precision": (None, None),
        # We have no own judge for context precision.

        "context_recall": ("Completeness", "completeness"),
    }

    labels = {"faithfulness": "Faithfulness", "answer_relevancy": "Answer relevancy",
              "context_precision": "Context precision", "context_recall": "Context recall"}
    # The printed name of each RAGAS metric.

    print(f"\n{'Metric':<22}{'Naive':>8}{'Pipeline':>10}{'Change':>9}  | Our judge (naive / pipeline)")
    # The table's heading.

    for metric in metrics:
        # Go through the four RAGAS metrics.

        naive_avg, pipe_avg = mean(all_rows["naive"], metric), mean(all_rows["pipeline"], metric)
        # The average score of each system.

        change = f"{pipe_avg - naive_avg:+.2f}" if None not in (naive_avg, pipe_avg) else "—"
        # How much the pipeline improved on naive.
        #   :+.2f   always show the sign: +0.25 or -0.03
        # If either average is missing, show "—".

        judge_label, judge_key = side_by_side[metric]
        # Our matching judge, if there is one.

        judge_text = ""
        # The right-hand part of the line. Empty unless we have our own judge's numbers.

        if custom and judge_key:
            # Did custom_judges.py run, AND do we have a matching judge?

            judge_text = f"{judge_label:<17} {fmt(custom['naive'][judge_key])} / {fmt(custom['pipeline'][judge_key])}"
            # e.g. "Groundedness      0.71 / 0.95"

        print(f"{labels[metric]:<22}{fmt(naive_avg):>8}{fmt(pipe_avg):>10}{change:>9}  | {judge_text}")
        # Print the full line for this metric.

    total = len(unanswerable)
    # How many unanswerable questions there were (5 for v1).

    print(f"{'Refusal accuracy':<22}{refusals['naive']:>6}/{total}{refusals['pipeline']:>8}/{total}")
    # Print the refusals, like "1/5    5/5".

    out = RESULTS_DIR / f"ragas_{args.set}.csv"
    # Where to save every per-question score.

    rows = all_rows["naive"] + all_rows["pipeline"]
    # All rows from both systems, in one list.

    with out.open("w", newline="", encoding="utf-8") as f:
        # Open the file for writing (it's closed automatically at the end).

        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        # A CSV writer. The column names come from the first row's keys.

        writer.writeheader()
        writer.writerows(rows)
        # Write the column names, then every row.

    print(f"\nSaved → {out.relative_to(PROJECT_ROOT)}")
    # Show where it was saved.

    worst = sorted((r for r in all_rows["pipeline"] if r["faithfulness"] is not None),
                   key=lambda r: r["faithfulness"])[:3]
    # The 3 pipeline answers with the LOWEST faithfulness.
    #   (r for r in ... if ...)            the pipeline rows that have a score
    #   sorted(..., key=faithfulness)      lowest first
    #   [:3]                               the first 3

    print("Lowest pipeline faithfulness:", ", ".join(f"{r['id']} ({r['faithfulness']:.2f})" for r in worst),
          f"→ open these in answers_{args.set}.json and read them yourself")
    # Print them, and remind the user to READ them.
    # Here, we can notice: a judge LLM can also be wrong. Reading the lowest
    # few answers yourself is how you check the judge.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m eval.run_ragas

    main()
    # Do everything above.