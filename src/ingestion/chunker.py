"""
================================================================================
src/ingestion/chunker.py  -  SPLIT EACH FACTSHEET INTO ONE CHUNK PER SECTION
================================================================================

PURPOSE
-------
This file takes the clean text of each factsheet (from pdf_loader.py) and
cuts it into 11 CHUNKS, one for each numbered section of the factsheet:

     1  fund_at_a_glance        5  performance           9  risk_ratios
     2  investment_objective    6  holdings             10  asset_allocation
     3  nav_expense             7  allocation_breakup   11  important_notes
     4  load_structure          8  portfolio_details

Every chunk gets TAGS that say exactly where it came from, and a HEADER LINE
at the top of its text that names the fund and the section:

    Fund: Sahyadri Small Cap Fund | Category: Small Cap Fund | Section: Load Structure and Investment Details

WHAT PROBLEM DOES IT SOLVE
--------------------------
Problem 1: fixed-size chunks cut facts in half.
    A common chunker cuts every 500 characters. That can split the exit load
    sentence across two chunks:
        chunk A: "... 2% if redeemed or switched out within"
        chunk B: "18 months from the date of allotment ..."
    Neither chunk now holds the whole fact. Our factsheets already have clear
    numbered sections, so we cut at the section headings. Each chunk holds
    one complete topic.

Problem 2: chunks from different funds look almost the same.
    The Load Structure section of Mid Cap and Small Cap reads nearly the same:
        Mid Cap   : "Exit load ... 1% if redeemed ... within 1 year ..."
        Small Cap : "Exit load ... 2% if redeemed ... within 18 months ..."
    Neither section's own text says which fund it belongs to. So we add the
    header line on top of every chunk. Now the embedding and the reranker
    both see the fund's name.

Problem 3: the test labels must stay the same if we re-chunk.
    Each chunk gets a fixed LABEL like "F05:load_structure". The golden test
    set uses these labels, not random IDs. So Precision@K and Recall@K keep
    working even if we change how we chunk later.

WHERE IT FITS
-------------
    src/ingestion/pdf_loader.py                 (PDF → clean text)
          │
          ▼
    src/ingestion/chunker.py   ← THIS FILE      (clean text → 11 chunks per fund)
          │
          ▼
    src/ingestion/ingest.py                     (chunks → embeddings → Chroma)

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model is called.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.ingestion.chunker

EXPECTED OUTPUT
---------------
    Total chunks: 110  (10 funds x 11 sections)

    --- Example chunk: F05_load_structure ---
    Fund: Sahyadri Small Cap Fund | Category: Small Cap Fund | Section: Load Structure and Investment Details
    Item
    Details
    Entry load
    Not applicable (no entry load is charged on any mutual fund scheme).
    Exit load
    2% if redeemed or switched out within 18 months from the date of allotment. Nil if
    redeemed after 18 months.
    ...
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import re
# "re" is Python's REGULAR EXPRESSIONS module: it finds patterns in text.
# Here, we use it to find the section heading lines, like
#   "4. Load Structure and Investment Details"

from src.ingestion.pdf_loader import load_all_factsheets
# Gives us the cleaned text of all 10 factsheets, one dictionary per fund.


# ==============================================================================
# SECTION 1 - SECTION NUMBER → FIXED SECTION NAME
# ==============================================================================

SECTION_SLUGS = {
    # A DICTIONARY: section number → short fixed name (a "slug").
    #
    # Why name sections by NUMBER, not by their heading text? Because the
    # heading text of sections 6, 7 and 8 changes with the fund type:
    #   section 7 is "Sector Allocation" for equity funds,
    #   but "Credit Quality" for debt funds.
    # The NUMBER is always the same. So "7" is always "allocation_breakup".

    1: "fund_at_a_glance",
    # Name, category, launch date, manager, benchmark, AUM, riskometer.

    2: "investment_objective",
    # What the fund is trying to achieve.

    3: "nav_expense",
    # NAV and expense ratio, for the Direct and Regular plans.

    4: "load_structure",
    # Entry load, exit load, minimum SIP, minimum lump sum, plans and options.

    5: "performance",
    # Returns for each period, next to the benchmark's returns.

    6: "holdings",
    # The top holdings and their weights.

    7: "allocation_breakup",
    # Sector allocation (equity funds) / credit quality (debt funds) /
    # equity-debt-cash split (Balanced Advantage Fund).

    8: "portfolio_details",
    # Market-cap split (equity) / maturity details (debt) / tracking details (index).

    9: "risk_ratios",
    # Standard deviation, beta, Sharpe ratio, turnover, or the risk class.

    10: "asset_allocation",
    # The minimum and maximum allocation limits from the scheme document.

    11: "important_notes",
    # Special notes for this fund, the tax note, the AMC's name.
}

HEADING_PATTERN = re.compile(r"^(\d{1,2})\. (.+)$")
# The pattern of a section heading line. re.compile() prepares it once, so
# it's fast to use many times. Let's read it piece by piece:
#   ^           the match must start at the BEGINNING of the line
#   (\d{1,2})   GROUP 1: a 1- or 2-digit number                 → "4"
#               \d means one digit; {1,2} means "1 or 2 of them"
#               the brackets ( ) "capture" it, so we can read it later
#   \.          a full stop (the \ means "a real dot", not "any character")
#   " "         one space
#   (.+)        GROUP 2: the rest of the line, the section title
#               . means any character; + means "one or more"
#   $           the match must end at the END of the line
#
#   "4. Load Structure and Investment Details"  → a match, number 4
#   "7.18% Government of India 2033"            → no match: no space after "7."
#   "91 Day T-Bill, Dec 2026"                   → no match: no dot after "91"


# ==============================================================================
# SECTION 2 - SPLITTING ONE FACTSHEET INTO SECTIONS
# ==============================================================================

def split_into_sections(text: str) -> tuple[list[str], list[tuple[int, str, list[str]]]]:
    # Takes one factsheet's clean text. Gives back two things:
    #   intro_lines   the lines BEFORE section 1 (fund name, category, type)
    #   sections      a list of (number, title, body lines), one per section
    #
    #   "-> tuple[...]" is a TYPE HINT. It only DESCRIBES what comes back.
    """Return (intro_lines, sections) where each section is (number, title, body_lines)."""
    # The function's one-line description.

    intro_lines = []
    # Lines before "1. Fund at a Glance". Starts empty.

    sections = []
    # One entry per numbered section, added as we find each heading.

    for line in text.splitlines():
        # Go through the factsheet one line at a time.

        match = HEADING_PATTERN.match(line)
        # Is this line a section heading?
        #   .match(line)   checks the pattern from the start of the line.
        #                  Gives back a "match" object if it fits, or None.

        if match and int(match.group(1)) in SECTION_SLUGS:
            # It IS a heading, AND its number is one we know (1 to 11).
            #   match.group(1)   the captured number, as text: "4"
            #   int(...)         turn the text "4" into the number 4

            sections.append((int(match.group(1)), match.group(2), []))
            # Start a new section: (number, title, an empty list for its lines).
            #   match.group(2)   the captured title: "Load Structure and Investment Details"

        elif sections:
            # Not a heading, and at least one section has already started.
            # A non-empty list counts as True.

            sections[-1][2].append(line)
            # Add this line to the body of the MOST RECENT section.
            #   sections[-1]   the last item in the list
            #   [2]            the third part of it: the list of body lines

        else:
            # Not a heading, and no section has started yet.

            intro_lines.append(line)
            # So this line is part of the intro at the top of the page.

    return intro_lines, sections
    # Give back both. "return a, b" gives back a TUPLE: two values together.

# Here, we can notice: we check "int(match.group(1)) in SECTION_SLUGS" as a
# safety net. If some table line ever looked like "12. Something", it would
# NOT start a fake twelfth section.


# ==============================================================================
# SECTION 3 - BUILDING THE CHUNKS FOR ONE FUND
# ==============================================================================

def chunk_factsheet(doc: dict) -> list[dict]:
    # Takes one loaded factsheet (a dictionary from pdf_loader.py).
    # Gives back its 11 chunks, each one a dictionary with tags and text.
    """Turn one loaded factsheet into 11 tagged chunks."""
    # The function's one-line description.

    intro_lines, sections = split_into_sections(doc["text"])
    # Separate the intro from the 11 sections.
    # "a, b = f()" UNPACKS the two values that f() gives back.

    category = intro_lines[1].split("|")[0].strip() if len(intro_lines) > 1 else ""
    # The fund's category, taken from the second intro line, which looks like:
    #   "Small Cap Fund  |  Sahyadri Mutual Fund  |  Factsheet as on 31 October 2026"
    #   intro_lines[1]   the second line (counting starts at 0)
    #   .split("|")      cut at each "|" → ["Small Cap Fund  ", "  Sahyadri ...", ...]
    #   [0]              the first piece → "Small Cap Fund  "
    #   .strip()         remove the spaces → "Small Cap Fund"
    # "if len(intro_lines) > 1 else ''": if there's no second line, use "".

    chunks = []
    # This fund's chunks are collected here.

    for number, title, body_lines in sections:
        # Go through the 11 sections in order. Each section is a tuple of
        # three parts, and we unpack them straight into three names.

        slug = SECTION_SLUGS[number]
        # The section's fixed name. For example 4 → "load_structure".

        header = f"Fund: {doc['fund_name']} | Category: {category} | Section: {title}"
        # The header line that names the fund and the section.
        #   "Fund: Sahyadri Small Cap Fund | Category: Small Cap Fund | Section: Load Structure ..."

        body = "\n".join(body_lines)
        # The section's own text: its lines joined back together.

        if number == 1:
            # For section 1 only...

            body = "\n".join(intro_lines[2:]) + "\n" + body
            # ...put the rest of the intro on top of the body. The intro holds
            # the scheme type ("An open-ended equity scheme ..."). Without this
            # step, that line would not be in any chunk.
            #   intro_lines[2:]   from the third line on. Lines 0 and 1 (fund
            #                     name and category) are already in the header.

        chunks.append({
            # Add this chunk to the list. Each chunk is a dictionary.

            "chunk_id": f"{doc['fund_id']}_{slug}",
            # A unique ID inside Chroma: "F05_load_structure".
            # The generator also uses it in citations: [F05_load_structure].

            "label": f"{doc['fund_id']}:{slug}",
            # The fixed label the golden test set uses: "F05:load_structure".

            "fund_id": doc["fund_id"],
            # "F05". Lets us count or filter chunks by fund.

            "fund_name": doc["fund_name"],
            # "Sahyadri Small Cap Fund".

            "category": category,
            # "Small Cap Fund".

            "section": slug,
            # "load_structure".

            "section_title": title,
            # "Load Structure and Investment Details". Easy for people to read.

            "source": doc["source"],
            # The PDF file name.

            "text": f"{header}\n{body}",
            # The text that gets embedded, searched, reranked and sent to the
            # LLM: the header line, then the section's body.
        })

    return chunks
    # Give back this fund's 11 chunks.

#   Example
#   -------
#   in  : the Small Cap factsheet
#   out : 11 dictionaries. The 4th one is:
#         {"chunk_id": "F05_load_structure", "label": "F05:load_structure",
#          "text": "Fund: Sahyadri Small Cap Fund | ... | Section: Load Structure ...\nItem\nDetails\n..."}


# ==============================================================================
# SECTION 4 - BUILDING THE CHUNKS FOR ALL FUNDS
# ==============================================================================

def build_all_chunks() -> list[dict]:
    # Takes nothing. Loads all 10 factsheets, and gives back every chunk from
    # every fund in one list (110 chunks).
    """Load all factsheets and return every chunk from every fund in one list."""
    # The function's one-line description.

    all_chunks = []
    # Chunks from all 10 funds go here.

    for doc in load_all_factsheets():
        # pdf_loader.py gives back one cleaned document per fund.

        fund_chunks = chunk_factsheet(doc)
        # Cut this fund into its chunks.

        if len(fund_chunks) != len(SECTION_SLUGS):
            # Did this fund give back a number of chunks OTHER than 11?
            #   !=   means "is not equal to"

            print(f"WARNING: {doc['fund_id']} produced {len(fund_chunks)} chunks, expected {len(SECTION_SLUGS)}")
            # Print a warning, but don't stop. So we SEE the problem (for
            # example, a PDF layout changed), and the other funds still load.

        all_chunks.extend(fund_chunks)
        # Add this fund's chunks to the full list.
        #   .extend(list)   add every item of list (not the list itself as one item)

    return all_chunks
    # Give back all 110 chunks.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.ingestion.chunker
    # When another file imports this one, nothing below runs.

    chunks = build_all_chunks()
    # Build every chunk.

    print(f"Total chunks: {len(chunks)}  (10 funds x 11 sections)")
    # Should say 110.

    example = next(c for c in chunks if c["chunk_id"] == "F05_load_structure")
    # Pick out one chunk to show.
    #   (c for c in chunks if ...)   go through the chunks, keeping only the one we want
    #   next(...)                    take the first one found

    print(f"\n--- Example chunk: {example['chunk_id']} ---")
    # A title line. "\n" adds an empty line before it.

    print(example["text"])
    # The header line, then the section's text.