"""
================================================================================
tests/test_chunker.py  -  CHECK THAT EVERY FACTSHEET IS CHUNKED CORRECTLY
================================================================================

PURPOSE
-------
Automatic checks on src/ingestion/pdf_loader.py and src/ingestion/chunker.py.
    1. All 10 funds give chunks.
    2. Every fund gives exactly 11 chunks (one per section).
    3. Every chunk has its tags, and a "Fund: ... |" header line.
    4. Chunk IDs are unique (Chroma would reject or overwrite repeats).
    5. The noise (footer, disclaimer, invisible bullet) was removed.
    6. A known fact is in the right chunk (the Small Cap exit load → F05_load_structure).

WHAT PROBLEM DOES IT SOLVE
--------------------------
If someone changes the PDF layout or the chunker, retrieval can quietly get
worse. We would only notice after a full evaluation run, which costs money.
These tests fail in about one second, before any money is spent.

HOW PYTEST WORKS
----------------
pytest finds every function whose name starts with "test_" and runs it.
Inside, "assert something" means: this MUST be True. If it's False, the test
fails, and pytest shows which line failed.

WHERE IT FITS
-------------
    src/ingestion/pdf_loader.py + chunker.py
          │
          ▼
    tests/test_chunker.py   ← THIS FILE   (run with pytest)

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model is called.

HOW TO RUN (from the project folder)
------------------------------------
    pytest tests/test_chunker.py -v

    -v ("verbose") prints one line per test.

EXPECTED OUTPUT
---------------
    tests/test_chunker.py::test_all_ten_funds_present PASSED
    tests/test_chunker.py::test_eleven_chunks_per_fund PASSED
    tests/test_chunker.py::test_every_chunk_has_tags_and_header PASSED
    tests/test_chunker.py::test_chunk_ids_are_unique PASSED
    tests/test_chunker.py::test_noise_removed PASSED
    tests/test_chunker.py::test_known_fact_in_right_chunk PASSED
    6 passed
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from collections import Counter
# "Counter" counts how many times each value appears. We count chunks per fund.

import pytest
# "pytest" is the test runner. From it we use @pytest.fixture (below).

from src.ingestion.chunker import SECTION_SLUGS, build_all_chunks
# From the chunker:
#   SECTION_SLUGS        the 11 section names (we use len() of it: 11)
#   build_all_chunks()   the function we're testing


# ==============================================================================
# SECTION 1 - THE SHARED INPUT
# ==============================================================================

@pytest.fixture(scope="module")
# A FIXTURE: a value prepared once and handed to the tests that ask for it.
# A test asks for it by having a parameter with the SAME NAME ("chunks").
#   scope="module"   build it ONCE for this whole file, not once per test.
#                    Reading 10 PDFs for every test would be slow.

def chunks():
    # Takes nothing. Gives back all 110 chunks.
    """All chunks from all 10 factsheets, built once for every test in this file."""
    # The function's one-line description.

    return build_all_chunks()
    # Build them.


# ==============================================================================
# SECTION 2 - THE TESTS
# ==============================================================================

def test_all_ten_funds_present(chunks):
    # Check: the chunks come from exactly F01 to F10.
    """Every fund F01-F10 gives chunks, and no other fund ID appears."""
    # The function's one-line description.

    fund_ids = {c["fund_id"] for c in chunks}
    # The SET of different fund IDs in the chunks. A set keeps each value once.

    assert fund_ids == {f"F{i:02d}" for i in range(1, 11)}
    # It must equal {"F01", ..., "F10"}: nothing missing, nothing extra.
    #   range(1, 11)   the numbers 1 to 10
    #   f"F{i:02d}"    "F" + the number with 2 digits: 1 → "F01", 10 → "F10"


def test_eleven_chunks_per_fund(chunks):
    # Check: every fund gives exactly 11 chunks.
    """Each fund gives exactly one chunk per section."""
    # The function's one-line description.

    counts = Counter(c["fund_id"] for c in chunks)
    # fund_id → number of chunks, e.g. {"F01": 11, "F02": 11, ...}

    assert all(n == len(SECTION_SLUGS) for n in counts.values()), counts
    # Every count must be 11.
    #   all(...)   True only if EVERY item is True
    #   , counts   if the test fails, print the counts, so we see which fund is off


def test_every_chunk_has_tags_and_header(chunks):
    # Check: no chunk is missing a tag, and every chunk starts with its header line.
    """Every chunk carries all its tags and starts with its 'Fund: ... |' header."""
    # The function's one-line description.

    for c in chunks:
        # Go through every chunk.

        for key in ["chunk_id", "label", "fund_id", "fund_name", "section", "source", "text"]:
            # Go through every tag a chunk must have.

            assert c[key], f"{c.get('chunk_id')} is missing {key}"
            # The tag must be there and not empty. If not, say which chunk and which tag.

        assert c["text"].startswith(f"Fund: {c['fund_name']} |")
        # The text must start with the header line that names the fund.


def test_chunk_ids_are_unique(chunks):
    # Check: no two chunks share an ID.
    """No two chunks share a chunk_id."""
    # The function's one-line description.

    ids = [c["chunk_id"] for c in chunks]
    # Every ID, as a list (repeats kept).

    assert len(ids) == len(set(ids))
    # A set drops repeats. If the list and the set are the same length, there
    # were no repeats.


def test_noise_removed(chunks):
    # Check: the footer, the disclaimer and the invisible bullet are gone.
    """No chunk contains the footer, the disclaimer, or the raw bullet character."""
    # The function's one-line description.

    for c in chunks:
        # Go through every chunk.

        assert "FICTIONAL - for training only" not in c["text"]
        # The footer line.

        assert "FICTIONAL DOCUMENT" not in c["text"]
        # The closing disclaimer.

        assert "\x7f" not in c["text"]
        # The invisible character pypdf gives back for the bullet sign "•".


def test_known_fact_in_right_chunk(chunks):
    # Check: one fact we know is in the right fund's chunk, and NOT in the
    # look-alike chunk.
    """The Small Cap exit load is in F05_load_structure and not in the Mid Cap chunk."""
    # The function's one-line description.

    by_id = {c["chunk_id"]: c for c in chunks}
    # A dictionary: chunk_id → chunk, so we can pick chunks by ID.

    assert "within 18 months" in by_id["F05_load_structure"]["text"]
    # The Small Cap exit load ("2% ... within 18 months") must be in F05.

    assert "within 18 months" not in by_id["F04_load_structure"]["text"]
    # And NOT in Mid Cap (which is "within 1 year"). This proves the chunks
    # weren't mixed up between the two look-alike funds.