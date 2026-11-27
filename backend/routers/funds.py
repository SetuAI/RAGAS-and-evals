"""
FUNDS.PY — THE 10 SAHYADRI FUNDS

    GET /api/funds                 → one summary card per fund
    GET /api/funds/{fund_id}       → every fact for one fund (from data/fund_facts.json)
    GET /api/funds/{fund_id}/chunks→ the 11 chunks of that fund, exactly as stored in Chroma
    GET /api/funds/{fund_id}/pdf   → the factsheet PDF itself (shown inside the page)

The chunks endpoint lets students compare "what the PDF says" with "what the
retriever actually searches".
"""

import json
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.config import FACTSHEET_DIR, FUND_FACTS_FILE, get_vector_store
from src.ingestion.chunker import SECTION_SLUGS

router = APIRouter(prefix="/funds", tags=["funds"])

SECTION_ORDER = {slug: number for number, slug in SECTION_SLUGS.items()}   # "load_structure" → 4, to sort chunks 1..11


@lru_cache
def load_facts() -> dict:
    """The whole fund_facts.json (read once). Empty or missing file → no funds."""
    text = FUND_FACTS_FILE.read_text(encoding="utf-8") if FUND_FACTS_FILE.exists() else ""
    return json.loads(text) if text.strip() else {"funds": []}


def load_funds() -> list[dict]:
    return load_facts()["funds"]


def find_fund(fund_id: str) -> dict:
    """Return one fund by ID ("F05"), or a 404 error the UI can show."""
    fund = next((f for f in load_funds() if f["id"] == fund_id.upper()), None)
    if fund is None:
        raise HTTPException(status_code=404, detail=f"No fund with ID {fund_id}")
    return fund


@router.get("")
def list_funds() -> list[dict]:
    """Small summary per fund: enough for the cards on the Funds page."""
    return [
        {key: fund.get(key) for key in
         ("id", "name", "category", "riskometer", "aum_cr", "benchmark", "expense_ratio", "nav", "returns")}
        for fund in load_funds()
    ]


@router.get("/{fund_id}")
def fund_detail(fund_id: str) -> dict:
    facts = load_facts()
    return {**find_fund(fund_id), "as_on": facts.get("as_on"), "amc": facts.get("amc")}


@router.get("/{fund_id}/chunks")
def fund_chunks(fund_id: str) -> list[dict]:
    """The fund's chunks from Chroma, in section order 1 → 11."""
    fund = find_fund(fund_id)
    stored = get_vector_store().get(where={"fund_id": fund["id"]}, include=["documents", "metadatas"])
    chunks = [{**meta, "text": text} for text, meta in zip(stored["documents"], stored["metadatas"])]
    return sorted(chunks, key=lambda c: SECTION_ORDER.get(c.get("section"), 99))


@router.get("/{fund_id}/pdf")
def fund_pdf(fund_id: str) -> FileResponse:
    fund = find_fund(fund_id)
    path = FACTSHEET_DIR / fund["file_name"]
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{fund['file_name']} is not in data/factsheets/")
    return FileResponse(path, media_type="application/pdf", filename=path.name,
                        content_disposition_type="inline")   # "inline" → the browser shows it instead of downloading
