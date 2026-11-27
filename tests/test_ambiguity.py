"""
================================================================================
tests/test_ambiguity.py  -  CHECK THAT THE AMBIGUITY CHECKER GETS KNOWN QUESTIONS RIGHT
================================================================================

PURPOSE
-------
This file sends 5 known-clear and 5 known-ambiguous questions to
src/graph/nodes/ambiguity_checker.py, and checks each decision.

    Clear (expect False)                           Ambiguous (expect True)
    exit load of Sahyadri Small Cap Fund           expense ratio of the bluechip fund
    who manages Sahyadri Corporate Bond Fund       NAV of the bluechip fund
    benchmark of Sahyadri Mid Cap Fund             expense ratio of Sahyadri Mid Cap Fund (no plan)
    NAV of Sahyadri Gold Fund (doesn't exist)      how has Sahyadri Flexi Cap Fund performed (no period)
    YTM of Sahyadri Short Duration Fund            what is the YTM (no fund named)

This test CALLS THE LLM, so it needs OPENAI_API_KEY. Without a key, pytest
SKIPS it (shown as "s"), instead of failing.

WHAT PROBLEM DOES IT SOLVE
--------------------------
The ambiguity checker is controlled by a PROMPT. A small change to the prompt,
or a new model version, can flip its decisions without any code changing.
Running this test after each prompt change shows at once if a known case broke.

Each question is a SEPARATE test case (pytest.mark.parametrize). So when one
fails, pytest names the exact question that was misjudged.

WHERE IT FITS
-------------
    src/graph/nodes/ambiguity_checker.py  +  src/graph/prompts.py
          │
          ▼
    tests/test_ambiguity.py   ← THIS FILE   (run with pytest)

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   10 gpt-4o-mini calls. Without it, the 10 tests are skipped.

HOW TO RUN (from the project folder)
------------------------------------
    pytest tests/test_ambiguity.py -v

EXPECTED OUTPUT
---------------
    tests/test_ambiguity.py::test_decision[What is the exit load of Sahyadri Small Cap Fund?-False] PASSED
    ...
    10 passed            (or "10 skipped" if there's no API key)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import os
# "os" lets us check whether OPENAI_API_KEY is set.

import pytest
# "pytest" is the test runner. From it we use:
#   @pytest.mark.skipif       skip the test when a condition is True
#   @pytest.mark.parametrize  run the same test once per set of inputs

import src.config  # noqa: F401
# Importing config runs its load_dotenv() line, so a key written in .env is
# visible to os.getenv() below.
#   "# noqa: F401"   tells code-checking tools: "this import looks unused,
#                    but it's on purpose". It does nothing when the code runs.

from src.graph.nodes.ambiguity_checker import ambiguity_checker
# The node we're testing.


# ==============================================================================
# SECTION 1 - THE CASES
# ==============================================================================

CASES = [
    # A list of (question, expected decision) pairs.

    ("What is the exit load of Sahyadri Small Cap Fund?", False),
    # One fund, one answer → clear.

    ("Who manages Sahyadri Corporate Bond Fund?", False),
    # One fund, one manager → clear.

    ("What is the benchmark of Sahyadri Mid Cap Fund?", False),
    # One fund, one benchmark → clear.

    ("What is the NAV of Sahyadri Gold Fund?", False),
    # The fund doesn't exist → NOT ambiguous. The generator says "Not found".

    ("What is the yield to maturity of Sahyadri Short Duration Fund?", False),
    # One fund, one YTM → clear.

    ("What is the expense ratio of the bluechip fund?", True),
    # Two funds match "bluechip", and no plan → ambiguous.

    ("What is the NAV of the bluechip fund?", True),
    # Two funds, and no plan → ambiguous.

    ("What is the expense ratio of Sahyadri Mid Cap Fund?", True),
    # One fund, but no plan (Direct and Regular differ) → ambiguous.

    ("How has Sahyadri Flexi Cap Fund performed?", True),
    # No time period → ambiguous.

    ("What is the YTM?", True),
    # No fund named → ambiguous.
]


# ==============================================================================
# SECTION 2 - THE TEST
# ==============================================================================

@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY (calls the LLM)")
# SKIP this test if there's no API key. The reason is shown in pytest's output.

@pytest.mark.parametrize("question,expected", CASES)
# Run the test below once for EACH pair in CASES. Each time, the pair's two
# values are handed in as "question" and "expected".

def test_decision(question, expected):
    # Takes one question and its expected decision. Checks the node agrees.
    """The ambiguity checker gives the expected True/False for a known question."""
    # The function's one-line description.

    result = ambiguity_checker({"question": question})
    # Call the node with a tiny state holding only the question.

    assert result["is_ambiguous"] is expected, result["ambiguity_reason"]
    # The decision must match.
    #   is      checks it's the very same value: True is True, False is False
    #   , ...   if it fails, print the LLM's reason, so we can see why it decided wrongly