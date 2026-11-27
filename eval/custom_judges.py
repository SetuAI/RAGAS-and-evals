"""
================================================================================
eval/custom_judges.py  -  OUR OWN LLM-AS-JUDGE: GROUNDEDNESS, COMPLETENESS, RELEVANCE
================================================================================

PURPOSE
-------
This file scores every answer with three judges that WE write ourselves,
before we let RAGAS do it:

    1. GROUNDEDNESS      Is every fact in the answer present in the chunks?
                         the judge splits the ANSWER into claims → marks each supported / not
                         score = supported claims / all claims

    2. COMPLETENESS      Does the answer hold every fact of the correct answer?
                         the judge splits the REFERENCE into facts → marks each covered / not
                         score = covered facts / all facts

    3. ANSWER RELEVANCE  Does the answer reply to the question that was asked?
                         the judge gives a score from 0.0 to 1.0, with a one-line reason

Plus one check with NO LLM, for the 5 unanswerable questions:

    4. REFUSAL ACCURACY  Did the system say "Not found in the documents"?
                         score = refusals / unanswerable questions

WHAT PROBLEM DOES IT SOLVE
--------------------------
RAGAS gives a number, but students can't see HOW it got there. Here, every
judge's reasons are printed and saved. So a student can open a low score and
see exactly which claim was marked "not supported":

    Q01 naive answer: "The exit load is 2% within 18 months, which is typical for small cap funds."
        claims:  "exit load is 2% within 18 months"     → supported
                 "this is typical for small cap funds"  → NOT supported (in no chunk)
        groundedness = 1/2 = 0.50

After this, eval/run_ragas.py works out the same ideas with RAGAS, and prints
our numbers next to RAGAS's numbers. If they roughly agree, students can trust RAGAS.

WHY THE JUDGE GIVES A LIST, NOT A NUMBER
----------------------------------------
We don't ask the judge "Give a groundedness score from 0 to 1". We ask it for
a LIST of claims, each marked True or False. Then WE do the maths in Python:
supported / all. So the judge only does the reading, and the maths is in
plain code that students can check.

WHY UNANSWERABLE QUESTIONS GET THEIR OWN CHECK
----------------------------------------------
    - "Not found in the documents." has no real claims for groundedness to check.
    - Completeness against a reference of "Not found" means nothing.
    - Relevance judges often mark a refusal down, even when refusing is CORRECT.
So for those 5 questions we ask only one thing: did it refuse?

WHERE IT FITS
-------------
    eval/results/answers_v1.json   (from eval/collect_answers.py)
          │
          ▼
    eval/custom_judges.py   ← THIS FILE
          │
          ├──► eval/results/custom_judges_v1.csv    (one row per answer, with reasons)
          └──► eval/results/custom_judges_v1.json   (the averages; eval/run_ragas.py reads them)

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY. It uses JUDGE_MODEL from src/config.py.
    About 3 judge calls × 20 questions × 2 systems = 120 calls. With
    gpt-4o-mini, that's a few cents.

HOW TO RUN (from the project folder)
------------------------------------
    python -m eval.collect_answers    (once)
    python -m eval.custom_judges

EXPECTED OUTPUT
---------------
    Custom judges on golden set v1
      Q01 naive     G=1.0  C=1.0  R=1.00
      Q01 pipeline  G=1.0  C=1.0  R=1.00
      ...

    Metric                 Naive  Pipeline
    Groundedness            0.xx      0.xx
    Completeness            0.xx      0.xx
    Answer relevance        0.xx      0.xx
    Refusal accuracy         x/5       x/5

    Saved → eval/results/custom_judges_v1.csv  and  custom_judges_v1.json
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import argparse
# "argparse" reads the --set option from the command line.

import csv
# "csv" writes a table file that opens in Excel: one row per answer, with
# every score and the judges' reasons.

import json
# "json" reads the answers file, and writes the averages for run_ragas.py.

from pydantic import BaseModel, Field
# "pydantic" describes the exact SHAPE of each judge's reply.
#   BaseModel   the class we build each reply shape from
#   Field       adds a description (the judge sees it) and limits (like 0 to 1)

from src.config import PROJECT_ROOT, get_judge_llm
# From our settings file:
#   PROJECT_ROOT      the project folder
#   get_judge_llm()   the JUDGE model. It's separate from the model that wrote
#                     the answers.

from eval.collect_answers import RESULTS_DIR, answers_path
# Where collect_answers.py saved its file.


SYSTEMS = ["naive", "pipeline"]
# The two systems we compare.

REFUSAL_TEXT = "not found in the documents"
# The exact phrase our grounded prompt tells the LLM to use when the answer is
# missing. We look for it (in small letters) to count refusals.


# ==============================================================================
# SECTION 1 - THE SHAPE OF EACH JUDGE'S REPLY
# ==============================================================================

class ClaimVerdict(BaseModel):
    # ONE claim, and whether it's supported.

    claim: str = Field(description="One single fact taken from the text.")
    # The claim itself, e.g. "exit load is 2% within 18 months".

    supported: bool = Field(description="True if the fact is present in the given source text.")
    # True or False.


class ClaimList(BaseModel):
    # The full reply of the groundedness and completeness judges.

    verdicts: list[ClaimVerdict]
    # A list of claims, each with its True/False.


class RelevanceVerdict(BaseModel):
    # The full reply of the relevance judge.

    score: float = Field(ge=0.0, le=1.0, description="1.0 = fully addresses the question, 0.0 = does not address it.")
    # A number from 0 to 1.
    #   ge=0.0   "greater than or equal to 0"
    #   le=1.0   "less than or equal to 1"
    # If the judge gives back a number outside 0-1, pydantic rejects it.

    reason: str = Field(description="One short sentence explaining the score.")
    # Why it gave that score.


# ==============================================================================
# SECTION 2 - THE THREE JUDGE PROMPTS
# ==============================================================================

GROUNDEDNESS_PROMPT = """Split the ANSWER into separate factual claims (one fact each).
For each claim, decide if it is supported by the SOURCE CHUNKS. A claim is supported only
if the chunks state it (same meaning; numbers must match exactly). Ignore chunk IDs in
square brackets, greetings, and questions back to the user.

SOURCE CHUNKS:
{contexts}

ANSWER:
{answer}"""
# The groundedness judge's instructions. Let's read what it says:
#   1. Split the ANSWER into single facts.
#   2. A fact is supported only if the chunks SAY it. Numbers must match exactly.
#   3. Ignore things that aren't facts: chunk IDs, greetings, and questions
#      back to the user (like "Which fund do you hold?"). Otherwise those
#      would count as "unsupported claims" and lower the score unfairly.
# The blanks: {contexts} = the 5 chunk texts, {answer} = the answer.

COMPLETENESS_PROMPT = """Split the REFERENCE ANSWER into separate facts (one fact each).
For each fact, decide if the GENERATED ANSWER contains it (same meaning; numbers must match exactly).
Mark it supported=true if the generated answer contains the fact, otherwise false.

REFERENCE ANSWER:
{reference}

GENERATED ANSWER:
{answer}"""
# The completeness judge's instructions.
# Here, we can notice: this time the judge splits the REFERENCE (the correct
# answer), not the generated answer. So we count how much of the correct
# answer made it into the generated one.
# The blanks: {reference} = the correct answer, {answer} = the generated answer.

RELEVANCE_PROMPT = """Score how well the ANSWER addresses the QUESTION, from 0.0 to 1.0.
Judge only whether it answers what was asked, not whether the facts are correct.
1.0 = directly answers it. 0.5 = partly answers it or adds a lot of unrelated text. 0.0 = does not answer it.
If the question is ambiguous and the answer covers each possible meaning, that counts as directly answering.

QUESTION: {question}

ANSWER: {answer}"""
# The relevance judge's instructions.
#   1. Only "does it reply to the question?". Correctness is the other judges' job.
#   2. A clear scale: 1.0, 0.5 and 0.0, with a meaning for each.
#   3. For an ambiguous question, covering every meaning counts as a direct
#      answer. Otherwise our pipeline's longer, multi-meaning answers would be
#      marked down for "extra text".


# ==============================================================================
# SECTION 3 - THE JUDGE FUNCTIONS
# ==============================================================================

def share_supported(verdicts: list[ClaimVerdict]) -> float | None:
    # Takes a list of verdicts. Gives back supported / all, or None if the
    # list is empty.
    #   "float | None"   a type hint: a number OR None
    """supported / total, or None if the judge found no claims at all."""
    # The function's one-line description.

    if not verdicts:
        # Did the judge find NO claims at all?

        return None
        # Then there's no score. We give back None, not 0 or 1, because either
        # of those would be a made-up number.

    return sum(v.supported for v in verdicts) / len(verdicts)
    # Count the True ones, and divide by how many there are.
    #   sum(...)   in Python, True counts as 1 and False as 0. So summing the
    #              True/False values counts the True ones.


def judge_groundedness(answer: str, contexts: list[str]) -> tuple[float | None, list[ClaimVerdict]]:
    # Takes the answer and the chunk texts. Gives back the score, and the full
    # list of verdicts (so we can save the unsupported claims).
    """Split the answer into claims and check each against the chunks."""
    # The function's one-line description.

    prompt = GROUNDEDNESS_PROMPT.format(contexts="\n\n---\n\n".join(contexts), answer=answer)
    # Fill the blanks: the chunks (with "---" between them) and the answer.

    verdicts = get_judge_llm().with_structured_output(ClaimList).invoke(prompt).verdicts
    # Send it to the judge, and get back a ClaimList. Take its list of verdicts.

    return share_supported(verdicts), verdicts
    # Give back the score and the verdicts.


def judge_completeness(answer: str, reference: str) -> tuple[float | None, list[ClaimVerdict]]:
    # Takes the answer and the correct answer. Gives back the score and the verdicts.
    """Split the reference into facts and check each is in the answer."""
    # The function's one-line description.

    prompt = COMPLETENESS_PROMPT.format(reference=reference, answer=answer)
    # Fill the blanks.

    verdicts = get_judge_llm().with_structured_output(ClaimList).invoke(prompt).verdicts
    # Ask the judge.

    return share_supported(verdicts), verdicts
    # Give back the score and the verdicts.


def judge_relevance(question: str, answer: str) -> RelevanceVerdict:
    # Takes the question and the answer. Gives back a RelevanceVerdict
    # (a score and a reason).
    """Score 0-1 how directly the answer addresses the question."""
    # The function's one-line description.

    prompt = RELEVANCE_PROMPT.format(question=question, answer=answer)
    # Fill the blanks.

    return get_judge_llm().with_structured_output(RelevanceVerdict).invoke(prompt)
    # Ask the judge, and give back its verdict.


def fmt(value) -> str:
    # Takes a score (or None). Gives back text to print.
    """Print a score with 2 decimals, or '—' if there is no score."""
    # The function's one-line description.

    return "—" if value is None else f"{value:.2f}"
    # None → "—". A number → 2 decimals.


def unsupported_list(verdicts: list[ClaimVerdict]) -> str:
    # Takes a list of verdicts. Gives back the FALSE ones, joined into one text.
    """Join the claims marked False into one string, for the CSV 'reason' columns."""
    # The function's one-line description.

    return " | ".join(v.claim for v in verdicts if not v.supported)
    # Keep only the claims marked False, and join them with " | ".


# ==============================================================================
# SECTION 4 - SCORING EVERY QUESTION, FOR BOTH SYSTEMS
# ==============================================================================

def score_all(records: list[dict]) -> list[dict]:
    # Takes the records from answers_v1.json. Gives back one row per
    # (question, system), with every score and the judges' reasons.
    """Return one row per (question, system) with every score and the judges' reasons."""
    # The function's one-line description.

    rows = []
    # The rows go here.

    for rec in records:
        # Go through every question.

        for system in SYSTEMS:
            # Score naive, then pipeline.

            out = rec[system]
            # This system's output: answer, contexts, labels.

            row = {"id": rec["id"], "type": rec["type"], "system": system}
            # Start the row.

            if rec["type"] == "unanswerable":
                # An unanswerable question: only one check.

                row["refused"] = REFUSAL_TEXT in out["answer"].lower()
                # True if the answer says "not found in the documents".
                #   .lower()   turn the answer into small letters first, so
                #              "Not Found" counts too

                rows.append(row)
                # Add the row.

                continue
                # Skip the three LLM judges for this question.

            g_score, g_verdicts = judge_groundedness(out["answer"], out["contexts"])
            # Judge 1: groundedness.

            c_score, c_verdicts = judge_completeness(out["answer"], rec["reference"])
            # Judge 2: completeness.

            relevance = judge_relevance(rec["question"], out["answer"])
            # Judge 3: relevance.

            row.update({
                # Add every score and reason to the row.
                #   .update(dict)   add (or replace) these keys in the dictionary

                "groundedness": g_score,
                "completeness": c_score,
                "answer_relevance": relevance.score,
                # The three scores.

                "unsupported_claims": unsupported_list(g_verdicts),
                # What the answer said that the chunks DON'T say.

                "missing_facts": unsupported_list(c_verdicts),
                # What the correct answer has that the generated answer DOESN'T.

                "relevance_reason": relevance.reason,
                # Why the relevance judge gave its score.
            })

            rows.append(row)
            # Add the row.

            print(f"  {rec['id']} {system:<9} G={g_score if g_score is None else round(g_score, 2)}"
                  f"  C={c_score if c_score is None else round(c_score, 2)}  R={relevance.score:.2f}")
            # Show progress: G = groundedness, C = completeness, R = relevance.
            # "x if x is None else round(x, 2)": print None as it is, or round the number.

    return rows
    # Give back every row.


def summarise(rows: list[dict]) -> dict:
    # Takes all the rows. Gives back the AVERAGE of each metric per system,
    # and the refusal count:
    #   {"naive":    {"groundedness": 0.7, ..., "refusals": 1, "unanswerable": 5},
    #    "pipeline": {...}}
    """Average each metric per system (skipping None) and count refusals."""
    # The function's one-line description.

    summary = {}
    # The result goes here.

    for system in SYSTEMS:
        # One system at a time.

        mine = [r for r in rows if r["system"] == system]
        # This system's rows only.

        answerable = [r for r in mine if r["type"] != "unanswerable"]
        unanswerable = [r for r in mine if r["type"] == "unanswerable"]
        # Split them: answerable questions have the three scores; unanswerable
        # ones have "refused".

        summary[system] = {}
        # Start this system's summary.

        for metric in ["groundedness", "completeness", "answer_relevance"]:
            # For each of the three judged metrics...

            values = [r[metric] for r in answerable if r[metric] is not None]
            # ...collect the scores, skipping None ("no claims found").

            summary[system][metric] = round(sum(values) / len(values), 3) if values else None
            # The average, rounded to 3 decimals. None if there were no scores.

        summary[system]["refusals"] = sum(r["refused"] for r in unanswerable)
        # How many unanswerable questions it refused correctly (True counts as 1).

        summary[system]["unanswerable"] = len(unanswerable)
        # How many unanswerable questions there were (5 for v1).

    return summary
    # Give back the summary.


# ==============================================================================
# SECTION 5 - MAIN
# ==============================================================================

def main() -> None:
    # Takes nothing. Reads the answers, runs the judges, prints the summary,
    # and saves a CSV and a JSON file.
    """Score both systems with our own judges and save the results."""
    # The function's one-line description.

    parser = argparse.ArgumentParser(description="Score both systems with our own LLM judges.")
    parser.add_argument("--set", default="v1")
    args = parser.parse_args()
    # Read --set from the command line.

    records = json.loads(answers_path(args.set).read_text(encoding="utf-8"))["records"]
    # Read answers_v1.json, and take its records.

    print(f"Custom judges on golden set {args.set}")
    # The title.

    rows = score_all(records)
    # Run every judge on every answer.

    summary = summarise(rows)
    # Average them.

    print(f"\n{'Metric':<20}{'Naive':>8}{'Pipeline':>10}")
    # The table's heading.
    #   :<20   pad to 20 characters, text on the left
    #   :>8    pad to 8 characters, text on the right

    for metric, label in [("groundedness", "Groundedness"), ("completeness", "Completeness"),
                          ("answer_relevance", "Answer relevance")]:
        # Go through the three metrics, each with its printed name.

        print(f"{label:<20}{fmt(summary['naive'][metric]):>8}{fmt(summary['pipeline'][metric]):>10}")
        # Print the metric's average for each system.

    n, p = summary["naive"], summary["pipeline"]
    # Short names for the two summaries.

    print(f"{'Refusal accuracy':<20}{n['refusals']:>6}/{n['unanswerable']}{p['refusals']:>8}/{p['unanswerable']}")
    # Print the refusals, like "1/5    5/5".

    csv_path = RESULTS_DIR / f"custom_judges_{args.set}.csv"
    # Where to save the per-answer table.

    columns = ["id", "type", "system", "groundedness", "completeness", "answer_relevance", "refused",
               "unsupported_claims", "missing_facts", "relevance_reason"]
    # The CSV's columns, in this order.

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        # Open the file for writing (it's closed automatically at the end).

        writer = csv.DictWriter(f, fieldnames=columns)
        # A CSV writer that takes dictionaries. A row that has no value for a
        # column (e.g. "refused" on an answerable question) gets an empty cell.

        writer.writeheader()
        # Write the column names.

        writer.writerows(rows)
        # Write every row.

    json_path = RESULTS_DIR / f"custom_judges_{args.set}.json"
    # Where to save the averages.

    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    # Save them. eval/run_ragas.py reads this file, to print our scores next to RAGAS's.

    print(f"\nSaved → {csv_path.relative_to(PROJECT_ROOT)}  and  {json_path.name}")
    # Show where both files were saved.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m eval.custom_judges

    main()
    # Do everything above.