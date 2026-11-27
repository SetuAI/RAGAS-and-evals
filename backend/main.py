"""
================================================================================
MAIN.PY — THE FASTAPI APP
================================================================================

PURPOSE
-------
Creates the web server that the React frontend talks to. It adds no new RAG
logic: every route calls code that already exists in src/ and eval/.

    browser (React, port 5173) ──/api/...──► FastAPI (port 8000) ──► src/graph, eval/results

HOW TO RUN (from the project folder)
----------
    uvicorn backend.main:app --reload --port 8000

Then open http://localhost:8000/docs to try every endpoint by hand.
================================================================================
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routers import ask, eval, funds, health

app = FastAPI(
    title="Sahyadri Factsheet Fact-Checker API",
    description="Ask the LangGraph RAG pipeline questions, browse the funds, and read the evaluation results.",
    version="1.0.0",
)

# CORS: the browser blocks a page on one port (5173) from calling another port
# (8000) unless the server allows it. In development Vite's proxy already avoids
# this, but allowing the dev origins keeps a direct VITE_API_URL working too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (health, ask, funds, eval):      # Every route lives under /api, e.g. /api/ask
    app.include_router(module.router, prefix="/api")


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"message": "Sahyadri fact-checker API. See /docs for every endpoint."}
