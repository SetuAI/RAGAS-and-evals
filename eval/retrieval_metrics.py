"""
================================================================================
eval/retrieval_metrics.py  -  PRECISION@K, RECALL@K, F1@K (PLAIN PYTHON, NO LLM)
================================================================================

PURPOSE
-------
This file measures ONLY the retrieval step: did the 5 chunks given to the LLM
include the right sections of the right fund?

It compares the LABELS of those 5 chunks (like "F05:load_structure") with the
"relevant" labels written in the golden set:

    retrieved = the labels of the 5 chunks the LLM read
    relevant  = the labels written in the golden set
    hits      = the labels that are in BOTH lists

    Precision@5 = hits / 5                    how much of what we retrieved was useful
    Recall@5    = hits / number of relevant   how much of what was needed we found
    F1@5        = 2 × P × R / (P + R)         one number that balances both

It scores both systems (naive and pipeline), and prints them side by side.

WHAT PROBLEM DOES IT SOLVE
--------------------------
When an answer is wrong, we need to know: did the SEARCH fail, or the LLM?
This file tests the search ON ITS OWN, with no LLM at all:
    - the same input always gives the same score (nothing random)
    - it's free and instant (no API calls)

    Q11 "expense ratio of the bluechip fund?"    relevant = [F01:nav_expense, F02:nav_expense]
                                                 (illustrative labels; the real ones come from your run)
        naive retrieved   : F01:nav_expense, F01:fund_at_a_glance, F03:nav_expense, F06:nav_expense, F04:nav_expense
                            hits = 1 → P = 1/5 = 0.20,  R = 1/2 = 0.50,  F1 = 0.29
        pipeline retrieved: F01:nav_expense, F02:nav_expense, F02:important_notes, F01:fund_at_a_glance, F02:fund_at_a_glance
                            hits = 2 → P = 2/5 = 0.40,  R = 2/2 = 1.00,  F1 = 0.57

WHY UNANSWERABLE QUESTIONS ARE SKIPPED
--------------------------------------
An unanswerable question (like "NAV of Sahyadri Gold Fund?") has NO relevant
chunks. Recall would be "hits / 0", and dividing by 0 is impossible. So those
5 questions are left out here. custom_judges.py and run_ragas.py check them
another way: did the system say "Not found"?

A NOTE ON PRECISION@5
---------------------
A question with only ONE relevant chunk can never get Precision@5 above 0.20
(1 hit out of 5). That's normal, not a failure. Compare the two systems with
EACH OTHER, not with 1.0.

WHERE IT FITS
-------------
    eval/results/answers_v1.json   (from eval/collect_answers.py)
          │
          ▼
    eval/retrieval_metrics.py   ← THIS FILE
          │
          ▼
    eval/results/retrieval_v1.csv

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model is called. It only needs eval/results/answers_v1.json.

HOW TO RUN (from the project folder)
------------------------------------
    python -m eval.collect_answers       (once, to make answers_v1.json)
    python -m eval.retrieval_metrics

EXPECTED OUTPUT
---------------
    Retrieval metrics @5 on golden set v1 (20 answerable questions)

    ID    Type        Naive P/R/F1         Pipeline P/R/F1
    Q01   clear       0.20 1.00 0.33       0.20 1.00 0.33
    ...
    -------------------------------------------------------
    AVERAGE           0.xx 0.xx 0.xx       0.xx 0.xx 0.xx
    Saved → eval/results/retrieval_v1.csv
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import argparse
# "argparse" reads the --set option from the command line.

import csv
# "csv" writes a table file (comma-separated values) that opens in Excel.
# We save one row per question there.

import json
# "json" reads the answers file made by collect_answers.py.

from src.config import PROJECT_ROOT, RERANK_TOP_N
# From our settings file:
#   PROJECT_ROOT    the project folder
#   RERANK_TOP_N    5: the K in Precision@K (the number of chunks the LLM reads)

from eval.collect_answers import RESULTS_DIR, answers_path
# Where collect_answers.py saved its file, so we read from the same place.


SYSTEMS = ["naive", "pipeline"]
# The two systems we compare, in the order we print them.


# ==============================================================================
# SECTION 1 - THE THREE METRICS
# ==============================================================================

def precision_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    # Takes the retrieved labels, the relevant labels and K. Gives back the
    # SHARE of the top K retrieved labels that are relevant.
    """Share of the top-k retrieved labels that are relevant."""
    # The function's one-line description.

    top_k = retrieved[:k]
    # Only the first K labels count.

    hits = len(set(top_k) & set(relevant))
    # How many labels are in BOTH lists.
    #   set(...)   turn each list into a SET (no repeats, fast to compare)
    #   a & b      the labels that are in a AND in b
    #   len(...)   how many there are

    return hits / k
    # Divide by K. Here, we can notice: we divide by K, not by len(top_k). So
    # if fewer than K chunks came back, the missing ones count as misses.


def recall_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    # Takes the same three things. Gives back the SHARE of the relevant labels
    # that appear in the top K.
    """Share of the relevant labels that appear in the top-k retrieved labels."""
    # The function's one-line description.

    hits = len(set(retrieved[:k]) & set(relevant))
    # The same hit count as above.

    return hits / len(relevant)
    # Divide by how many relevant labels exist.
    # This is never a division by 0: unanswerable questions (with no relevant
    # labels) are skipped before this function is called.


def f1(precision: float, recall: float) -> float:
    # Takes a precision and a recall. Gives back ONE number that balances
    # them (their "harmonic mean").
    """Harmonic mean of precision and recall; 0 if both are 0."""
    # The function's one-line description.

    if precision + recall == 0:
        # Are both 0? (No hits at all.)

        return 0.0
        # Then F1 is 0. This also avoids dividing by 0 below.

    return 2 * precision * recall / (precision + recall)
    # The F1 formula.

#   Example
#   -------
#   retrieved = ["F05:load_structure", "F04:load_structure", "F05:fund_at_a_glance",
#                "F05:performance", "F06:load_structure"]
#   relevant  = ["F05:load_structure"]
#   precision_at_k(retrieved, relevant, 5)  →  1/5 = 0.20
#   recall_at_k(retrieved, relevant, 5)     →  1/1 = 1.00
#   f1(0.20, 1.00)                          →  2 × 0.20 × 1.00 / 1.20 = 0.33


# ==============================================================================
# SECTION 2 - SCORING EVERY QUESTION
# ==============================================================================

def score_records(records: list[dict], k: int = RERANK_TOP_N) -> list[dict]:
    # Takes the records from answers_v1.json. Gives back one row per
    # ANSWERABLE question, with P, R and F1 for each system.
    """Return one row per answerable question with P, R and F1 for each system."""
    # The function's one-line description.

    rows = []
    # The rows go here.

    for rec in records:
        # Go through every question.

        if not rec["relevant"]:
            # Is the "relevant" list empty? (An unanswerable question.)

            continue
            # Then skip it (see "WHY UNANSWERABLE QUESTIONS ARE SKIPPED" above).

        row = {"id": rec["id"], "type": rec["type"]}
        # Start this question's row.

        for system in SYSTEMS:
            # Score naive, then pipeline, the same way.

            labels = rec[system]["labels"]
            # The labels of the 5 chunks this system's LLM read.

            p = precision_at_k(labels, rec["relevant"], k)
            r = recall_at_k(labels, rec["relevant"], k)
            # Work out precision and recall.

            row[f"{system}_precision"] = round(p, 3)
            row[f"{system}_recall"] = round(r, 3)
            row[f"{system}_f1"] = round(f1(p, r), 3)
            # Store all three, rounded to 3 decimals, under names like
            # "naive_precision" or "pipeline_f1".

        rows.append(row)
        # Add this question's row.

    return rows
    # Give back every row.


def average(rows: list[dict], column: str) -> float:
    # Takes the rows and a column name. Gives back that column's average.
    """Mean of one column across all rows."""
    # The function's one-line description.

    return sum(row[column] for row in rows) / len(rows)
    # Add up the column's values, and divide by how many rows there are.


# ==============================================================================
# SECTION 3 - MAIN
# ==============================================================================

def main() -> None:
    # Takes nothing. Reads the answers file, scores it, prints the table, and
    # saves a CSV.
    """Score retrieval for both systems and print a side-by-side table."""
    # The function's one-line description.

    parser = argparse.ArgumentParser(description="Precision@K, Recall@K and F1@K for both systems.")
    parser.add_argument("--set", default="v1")
    args = parser.parse_args()
    # Read --set from the command line ("v1" if it isn't typed).

    records = json.loads(answers_path(args.set).read_text(encoding="utf-8"))["records"]
    # Read answers_v1.json, and take its list of records.

    rows = score_records(records)
    # Score every answerable question.

    k = RERANK_TOP_N
    # K = 5, for the printed title.

    print(f"Retrieval metrics @{k} on golden set {args.set} ({len(rows)} answerable questions)\n")
    # The title.

    print(f"{'ID':<6}{'Type':<12}{'Naive P/R/F1':<21}{'Pipeline P/R/F1'}")
    # The column headings, padded so the columns line up.

    for row in rows:
        # One printed line per question.

        naive = f"{row['naive_precision']:.2f} {row['naive_recall']:.2f} {row['naive_f1']:.2f}"
        pipe = f"{row['pipeline_precision']:.2f} {row['pipeline_recall']:.2f} {row['pipeline_f1']:.2f}"
        # The three scores of each system, as one text each, with 2 decimals.

        print(f"{row['id']:<6}{row['type']:<12}{naive:<21}{pipe}")
        # Print the line.

    print("-" * 55)
    # A separator line.

    naive_avg = " ".join(f"{average(rows, f'naive_{m}'):.2f}" for m in ["precision", "recall", "f1"])
    pipe_avg = " ".join(f"{average(rows, f'pipeline_{m}'):.2f}" for m in ["precision", "recall", "f1"])
    # The average of each metric, for each system, as one text.

    print(f"{'AVERAGE':<18}{naive_avg:<21}{pipe_avg}")
    # Print the averages. This is the line to compare.

    out = RESULTS_DIR / f"retrieval_{args.set}.csv"
    # Where to save the table.

    with out.open("w", newline="", encoding="utf-8") as f:
        # Open the file for writing.
        #   "w"          write (replace the file if it exists)
        #   newline=""   stops empty lines appearing between rows on Windows
        #   with ...     closes the file automatically at the end of the block

        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        # A CSV writer that takes dictionaries. The column names come from the
        # first row's keys.

        writer.writeheader()
        # Write the column names as the first line.

        writer.writerows(rows)
        # Write one line per row.

    print(f"Saved → {out.relative_to(PROJECT_ROOT)}")
    # Show where it was saved.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m eval.retrieval_metrics

    main()
    # Do everything above.