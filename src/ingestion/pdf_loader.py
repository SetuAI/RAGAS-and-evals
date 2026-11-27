"""
================================================================================
src/ingestion/pdf_loader.py  -  READ EVERY FACTSHEET PDF INTO CLEAN TEXT
================================================================================

PURPOSE
-------
This file opens each of the 10 factsheet PDFs, reads the text of all its
pages, joins the pages into ONE text per fund, and removes the lines that
repeat on every page (the footer, the page number, the disclaimer).

It gives back one dictionary per fund:
    {
      "fund_id"  : "F05",
      "fund_name": "Sahyadri Small Cap Fund",
      "source"   : "F05_sahyadri_small_cap_fund.pdf",
      "num_pages": 2,
      "text"     : "Sahyadri Small Cap Fund\nSmall Cap Fund | ...\n1. Fund at a Glance\n..."
    }

WHAT PROBLEM DOES IT SOLVE
--------------------------
Problem 1: a section can cross a page break.
    Section 6 (Top 10 Holdings) often starts on page 1 and ends on page 2.

        page 1: "... 6. Portfolio - Top 10 Holdings / HDFC Bank 9.4% ... ITC 3.8%"
        page 2: "TCS 3.7% / Axis Bank 3.2% / Kotak 3.0% / 7. Sector Allocation ..."

    If we cut the text page by page, the holdings table would be split in
    two. So we JOIN the pages first. The chunker cuts by section afterwards.

Problem 2: repeated noise.
    Every page ends with a footer line and "Page 1" / "Page 2". The last page
    ends with a long disclaimer. These lines say nothing about the fund. But
    if we kept them, they would be inside many chunks, and those chunks would
    look more alike to the search than they really are. So we remove them.

WHERE IT FITS
-------------
    data/factsheets/*.pdf
          │
          ▼
    src/ingestion/pdf_loader.py   ← THIS FILE   (PDF → clean text)
          │
          ▼
    src/ingestion/chunker.py                    (clean text → 11 chunks per fund)
          │
          ▼
    src/ingestion/ingest.py                     (chunks → embeddings → Chroma)

WHAT IT NEEDS IN .env
---------------------
    Nothing. No model is called.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.ingestion.pdf_loader

EXPECTED OUTPUT
---------------
    Loaded 10 factsheets
    F01  Sahyadri Bluechip Fund               2 pages   3,311 characters
    ...
    F10  Sahyadri Corporate Bond Fund         2 pages   3,300 characters
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from pathlib import Path
# "Path" lets us list the files in a folder and read each file's name.

from pypdf import PdfReader
# "PdfReader" opens a PDF file. It gives us:
#   reader.pages                  the list of pages
#   page.extract_text()           the text on one page
#   reader.metadata.title         the PDF's "title" property

from src.config import FACTSHEET_DIR
# The folder that holds the 10 PDFs: data/factsheets/.
# It's defined once, in config.py, so every file uses the same folder.


# ==============================================================================
# SECTION 1 - THE NOISE WE REMOVE
# ==============================================================================

FOOTER_MARKER = "FICTIONAL - for training only"
# A piece of text that appears in the footer line of EVERY page:
#   "Sahyadri Small Cap Fund | Factsheet as on 31 October 2026 | FICTIONAL - for training only"
# Any line that contains it is a footer, so we drop it.

DISCLAIMER_MARKER = "FICTIONAL DOCUMENT"
# The first words of the disclaimer paragraph at the END of each factsheet.
# When we reach it, we stop reading: everything after it is disclaimer.

# Here, we can notice: we look for a fixed PIECE of the footer, not the whole
# footer line. The whole line contains the fund's name, which is different in
# every PDF. The piece we look for is the same in all of them.


# ==============================================================================
# SECTION 2 - CLEANING ONE PDF'S TEXT
# ==============================================================================

def clean_text(raw_text: str) -> str:
    # Takes the joined text of all pages. Gives it back without the footer
    # lines, page numbers, disclaimer and empty lines.
    """Remove footer lines, page numbers and the closing disclaimer from the joined PDF text."""
    # The function's one-line description.

    kept_lines = []
    # The lines we decide to KEEP go into this list. It starts empty.

    for line in raw_text.splitlines():
        # Go through the text one line at a time.
        #   .splitlines()   cut the text at every line break → a list of lines

        stripped = line.strip()
        # Remove spaces at the start and the end of the line.
        #   "   Exit load   "  →  "Exit load"

        stripped = stripped.replace("\x7f", "-").strip()
        # pypdf reads the bullet sign "•" as an invisible character, written
        # "\x7f" in code. We swap it for a visible "-", so the LLM sees a
        # normal list item.
        #   .replace(old, new)   swap every "old" for "new"

        if stripped.startswith(DISCLAIMER_MARKER):
            # Does this line start the disclaimer?

            break
            # Yes. "break" leaves the loop at once. Nothing after the
            # disclaimer is kept.

        if FOOTER_MARKER in stripped:
            # Is this a footer line?
            #   "a in b"   True if the text a is found anywhere inside b

            continue
            # Yes. "continue" skips the rest of this loop round, and goes to
            # the next line. So the footer is NOT kept.

        if stripped.startswith("Page ") and stripped[5:].isdigit():
            # Is this a page-number line, like "Page 1" or "Page 2"?
            #   stripped[5:]   everything from position 5 on. "Page " is 5
            #                  characters long, so this is the number part: "1"
            #   .isdigit()     True if that part is only digits

            continue
            # Yes. Skip it.

        if stripped:
            # Is anything left on this line? An empty text "" counts as False.

            kept_lines.append(stripped)
            # Yes. Keep it.
            #   .append(x)   add x to the end of the list

    return "\n".join(kept_lines)
    # Put the kept lines back together into one text, one line each.
    #   "\n".join(list)   join the items, with a line break "\n" between them

#   Examples
#   --------
#   "Sahyadri Liquid Fund | Factsheet as on 31 October 2026 | FICTIONAL - for training only"
#        → contains FOOTER_MARKER        → dropped
#   "Page 2"                             → page number → dropped
#   "Exit load"                          → normal content → kept
#   "FICTIONAL DOCUMENT - created only ..."
#        → starts the disclaimer         → stop reading here


# ==============================================================================
# SECTION 3 - LOADING ONE PDF
# ==============================================================================

def load_pdf(pdf_path: Path) -> dict:
    # Takes the path of ONE PDF. Gives back a dictionary with the fund's ID,
    # name, file name, page count and cleaned text.
    """Read one factsheet PDF and return its fund ID, fund name, page count and cleaned text."""
    # The function's one-line description.

    reader = PdfReader(pdf_path)
    # Open the PDF.

    pages_text = [page.extract_text() or "" for page in reader.pages]
    # The text of every page, as a list. A LIST COMPREHENSION: a "for" inside [ ].
    #   for page in reader.pages   go through the pages
    #   page.extract_text()        the text on that page
    #   or ""                      if a page has no text, extract_text() gives
    #                              back None. "None or ''" gives "". So we
    #                              always get text, never None.

    joined = "\n".join(pages_text)
    # Join all pages into ONE text, so no section is cut at a page break.

    fund_id = pdf_path.name.split("_")[0]
    # The fund's short ID, taken from the file name.
    #   pdf_path.name    "F05_sahyadri_small_cap_fund.pdf"
    #   .split("_")      cut at every "_" → ["F05", "sahyadri", "small", ...]
    #   [0]              the first piece → "F05"

    fund_name = reader.metadata.title if reader.metadata and reader.metadata.title else pdf_path.stem
    # The fund's full name.
    # The factsheet generator saved it as the PDF's "title" property, so
    # reader.metadata.title is "Sahyadri Small Cap Fund".
    #   a if condition else b   gives a when the condition is True, else b.
    # If the title is missing, we use the file name without ".pdf" (.stem),
    # so the code never crashes.

    return {
        # Give back everything about this fund, as one dictionary.

        "fund_id": fund_id,
        # "F05". Short and fixed. Used in chunk IDs and in the test labels.

        "fund_name": fund_name,
        # "Sahyadri Small Cap Fund". The chunker puts it at the top of every
        # chunk, so search knows which fund a chunk is about.

        "source": pdf_path.name,
        # The original file name, shown in citations.

        "num_pages": len(reader.pages),
        # How many pages. Only used in the summary print.

        "text": clean_text(joined),
        # The cleaned text. The chunker cuts this into sections.
    }


# ==============================================================================
# SECTION 4 - LOADING ALL PDFs
# ==============================================================================

def load_all_factsheets(folder: Path = FACTSHEET_DIR) -> list[dict]:
    # Takes a folder (data/factsheets/ unless we say otherwise). Gives back a
    # list with one dictionary per PDF, F01 first.
    #   folder: Path = FACTSHEET_DIR   a DEFAULT value: if no folder is given,
    #                                  this one is used
    """Load every PDF in the factsheet folder, sorted by file name (F01 first, F10 last)."""
    # The function's one-line description.

    pdf_paths = sorted(folder.glob("*.pdf"))
    # Find every PDF in the folder, and sort them by name: F01, F02, ..., F10.

    if not pdf_paths:
        # Did we find NO PDFs? An empty list counts as False, so
        # "not pdf_paths" is True when the list is empty.

        raise FileNotFoundError(f"No PDFs found in {folder}. Copy the 10 factsheets there first.")
        # Stop the program with a clear message.
        #   raise   stop here, and report this error
        # Without this, the problem would only show up later, as a confusing
        # error somewhere else.

    return [load_pdf(path) for path in pdf_paths]
    # Load each PDF, and collect the 10 dictionaries in a list.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.ingestion.pdf_loader
    # When another file imports this one, nothing below runs.

    documents = load_all_factsheets()
    # Load all 10 factsheets.

    print(f"Loaded {len(documents)} factsheets")
    # Should say 10.

    for doc in documents:
        # One summary line per fund.

        print(f"{doc['fund_id']}  {doc['fund_name']:<36} {doc['num_pages']} pages   {len(doc['text']):,} characters")
        # Print the ID, name, page count and text length.
        #   :<36   pad the name to 36 characters, so the columns line up
        #   :,     write the number with commas: 3311 → 3,311