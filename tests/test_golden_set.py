"""
================================================================================
tests/test_golden_set.py  -  CHECK THAT THE TEST QUESTIONS THEMSELVES ARE CORRECT
================================================================================

PURPOSE
-------
This file checks the golden set (eval/datasets/golden_set_v1.json) BEFORE we
trust any score built on it.
    1. Every question has an id, type, question, reference and relevant list.
    2. The IDs are unique, and the types are only clear / ambiguous / unanswerable.
    3. Every "relevant" label (like "F05:load_structure") is a real chunk label.
    4. Answerable questions have at least one relevant label; unanswerable ones have none.
    5. Key numbers in the references match data/fund_facts.json.

WHAT PROBLEM DOES IT SOLVE
--------------------------
A typo in the golden set gives a wrong score that LOOKS real:

    "relevant": ["F05:load_structur"]   ← a typo
        → no retrieved chunk can ever match it
        → Recall@5 = 0 for that question, and we blame the retriever

    "reference": "... 1% within 18 months ..."   ← a wrong number copied
        → Context Recall says the chunks are missing a fact that doesn't exist

This test makes sure the answer key is right before it's used to grade.

WHERE IT FITS
-------------
    eval/datasets/golden_set_v1.json  +  data/fund_facts.json  +  the real chunk labels
          │
          ▼
    tests/test_golden_set.py   ← THIS FILE   (run with pytest)

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model is called.

HOW TO RUN (from the project folder)
------------------------------------
    pytest tests/test_golden_set.py -v

EXPECTED OUTPUT
---------------
    tests/test_golden_set.py::test_required_fields PASSED
    tests/test_golden_set.py::test_ids_unique_and_types_valid PASSED
    tests/test_golden_set.py::test_relevant_labels_exist PASSED
    tests/test_golden_set.py::test_relevant_list_matches_type PASSED
    tests/test_golden_set.py::test_reference_numbers_match_fund_facts PASSED
    5 passed
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import json
# "json" reads the golden set and fund_facts.json.

import pytest
# "pytest" is the test runner. From it we use @pytest.fixture.

from src.config import FUND_FACTS_FILE, PROJECT_ROOT
# From our settings file:
#   FUND_FACTS_FILE   the path of data/fund_facts.json
#   PROJECT_ROOT      the project folder

from src.ingestion.chunker import build_all_chunks
# Gives us the REAL chunk labels, to check the golden set's labels against.


GOLDEN_FILE = PROJECT_ROOT / "eval" / "datasets" / "golden_set_v1.json"
# The file we're checking.


# ==============================================================================
# SECTION 1 - THE SHARED INPUTS
# ==============================================================================

@pytest.fixture(scope="module")
# A FIXTURE, built once for this whole file. A test gets it by having a
# parameter named "golden".

def golden():
    # Takes nothing. Gives back the 25 test questions.
    """The golden set, read once."""
    # The function's one-line description.

    return json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))
    # Read the file, and turn its JSON into a list of dictionaries.


@pytest.fixture(scope="module")
# A second fixture, named "funds".

def funds():
    # Takes nothing. Gives back the fund facts, keyed by fund ID:
    #   {"F01": {...Bluechip Fund...}, "F05": {...Small Cap Fund...}, ...}
    """fund_facts.json, keyed by fund ID."""
    # The function's one-line description.

    facts = json.loads(FUND_FACTS_FILE.read_text(encoding="utf-8"))
    # Read fund_facts.json.

    return {f["id"]: f for f in facts["funds"]}
    # Turn the list of funds into a dictionary: fund ID → that fund's facts.


# ==============================================================================
# SECTION 2 - THE TESTS
# ==============================================================================

def test_required_fields(golden):
    # Check: every item has all five keys.
    """Every golden-set item has id, type, question, reference and relevant."""
    # The function's one-line description.

    for item in golden:
        # Go through every question.

        for key in ["id", "type", "question", "reference", "relevant"]:
            # Go through every required key.

            assert key in item, f"{item.get('id')} is missing {key}"
            # The key must be there. If not, say which question is missing which key.


def test_ids_unique_and_types_valid(golden):
    # Check: no two questions share an ID, and every type is one of the three allowed.
    """IDs are unique, and types are only clear / ambiguous / unanswerable."""
    # The function's one-line description.

    ids = [item["id"] for item in golden]
    # Every ID.

    assert len(ids) == len(set(ids))
    # No repeats.

    assert {item["type"] for item in golden} <= {"clear", "ambiguous", "unanswerable"}
    # Every type used must be one of the three.
    #   a <= b   for sets: "every item of a is also in b"


def test_relevant_labels_exist(golden):
    # Check: every label in the golden set is a real chunk label.
    """Every 'relevant' label matches a real chunk label."""
    # The function's one-line description.

    real_labels = {c["label"] for c in build_all_chunks()}
    # All 110 real labels, from the real PDFs.

    for item in golden:
        # Go through every question.

        for label in item["relevant"]:
            # Go through its relevant labels.

            assert label in real_labels, f"{item['id']}: '{label}' is not a real chunk label"
            # It must be a real label. If not, say which question and which label.


def test_relevant_list_matches_type(golden):
    # Check: unanswerable questions list NO chunks; answerable ones list at least one.
    """Unanswerable questions have no relevant labels; answerable ones have at least one."""
    # The function's one-line description.

    for item in golden:
        # Go through every question.

        if item["type"] == "unanswerable":
            # An unanswerable question...

            assert item["relevant"] == [], f"{item['id']} is unanswerable but lists relevant chunks"
            # ...must have an empty list.

        else:
            # A clear or ambiguous question...

            assert item["relevant"], f"{item['id']} is answerable but lists no relevant chunks"
            # ...must list at least one label. A non-empty list counts as True.


def test_reference_numbers_match_fund_facts(golden, funds):
    # Check: spot-check one number of each kind against fund_facts.json.
    """Key numbers in the references are the same as in fund_facts.json."""
    # The function's one-line description.

    by_id = {item["id"]: item["reference"] for item in golden}
    # question ID → its reference answer.

    assert funds["F05"]["exit_load"].split(" if")[0] in by_id["Q01"]
    # The Small Cap exit load's first part ("2%") is in Q01's reference.
    #   .split(" if")[0]   the text before " if": "2% if redeemed ..." → "2%"

    assert funds["F08"]["min_sip"].split(" per")[0] in by_id["Q03"]
    # The Liquid Fund minimum SIP ("Rs 1,000") is in Q03's reference.

    assert funds["F04"]["benchmark"] in by_id["Q04"]
    # The Mid Cap benchmark ("Nifty Midcap 150 TRI") is in Q04's reference.

    assert funds["F01"]["expense_ratio"]["Direct"] in by_id["Q11"]
    # The Bluechip Fund Direct expense ratio ("0.55%") is in Q11's reference.

    assert funds["F02"]["expense_ratio"]["Regular"] in by_id["Q11"]
    # The Bluechip Index Fund Regular expense ratio ("0.62%") is in Q11's reference.

    assert funds["F02"]["nav"]["Direct - Growth"] in by_id["Q12"]
    # The Bluechip Index Fund Direct NAV ("24.63") is in Q12's reference.

    assert funds["F04"]["returns"]["benchmark"][0] in by_id["Q08"]
    # The Mid Cap benchmark's 1-year return ("23.4%") is in Q08's reference.