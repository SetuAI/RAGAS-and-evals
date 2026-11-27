# filerunner.md — Which File to Run, in Which Order

Run every command **from the project folder** (`factsheet-fact-checker/`), in the order below.

Each step lists:

- the command,
- what happens when you run it,
- why you run it,
- whether it calls OpenAI (**(needs key)** = needs `OPENAI_API_KEY` and costs a little money; **(free)** = free, no key needed).

---

## Quick list

```bash
# PART A — setup (once)
python3 -m venv .venv
source .venv/bin/activate                     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                          # Windows: copy .env.example .env   → then add your key
python3 -m src.config

# PART B — data (optional: the PDFs already exist)
python3 data/generator/generate_factsheets.py --out data/factsheets
mv data/factsheets/fund_facts.json data/      # Windows: move data\factsheets\fund_facts.json data\

# PART C — ingestion (once)
python3 -m src.ingestion.pdf_loader
python3 -m src.ingestion.chunker
python3 -m src.ingestion.ingest

# PART D — each node on its own (for teaching)
python3 -m src.graph.nodes.deduplicator
python3 -m src.graph.build_graph
python3 -m src.graph.nodes.ambiguity_checker
python3 -m src.graph.nodes.query_expander
python3 -m src.graph.nodes.retriever
python3 -m src.graph.nodes.reranker
python3 -m src.graph.nodes.generator

# PART E — the full pipeline
python3 -m src.naive_rag "What is the NAV of Sahyadri Gold Fund?"
python3 -m src.run "What is the expense ratio of the bluechip fund?"
python3 -m src.run "What is the NAV of Sahyadri Gold Fund?" --naive

# PART F — evaluation
python3 -m eval.collect_answers
python3 -m eval.retrieval_metrics
python3 -m eval.custom_judges
python3 -m eval.run_ragas

# PART G — tests
pytest -v

# PART H — the web app (two terminals, both from the project folder)
cd frontend && npm install && cd ..           # once
python3 -m uvicorn backend.main:app --reload --port 8000     # terminal 1: the API
cd frontend && npm run dev                    # terminal 2: the UI → open http://localhost:5173
```

The same commands, one by one, with an explanation of each, follow below.

---

## PART A — Setup (run once)

### A1. Create a virtual environment (free)

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
```

**What happens:** a folder `.venv/` is created with its own copy of Python. After `activate`, your terminal shows `(.venv)` at the start of the line.
**Why:** the project's libraries are installed into this folder only, so they don't clash with other projects on your computer.

### A2. Install the libraries (free)

```bash
pip install -r requirements.txt
```

**What happens:** pip downloads every library listed in `requirements.txt` (LangGraph, LangChain, Chroma, pypdf, RAGAS, sentence-transformers, pytest …). This takes a few minutes, mostly for PyTorch.
**Why:** every file in the project imports these libraries, so nothing else runs without them.

### A3. Add your API key (free)

```bash
cp .env.example .env               # Windows: copy .env.example .env
```

Then open `.env` and fill in `OPENAI_API_KEY=sk-...`.
**What happens:** a `.env` file is created. `src/config.py` reads it every time the project starts.
**Why:** every step marked (needs key) below needs this key. The key stays in `.env`, which is never pushed to GitHub.

### A4. Check the setup — `src/config.py` (free)

```bash
python3 -m src.config
```

**What happens:** it prints the project folder, the number of PDFs found (should be **10**), the three model names, and `OpenAI key found : True`.
**Why:** it confirms that the paths, the PDFs and the key are all in place before you spend any money.

---

## PART B — Data (optional)

The 10 PDFs and `fund_facts.json` are already provided. Run this part **only** if you changed a number in `data/generator/funds_data.py`.

### B1. Rebuild the factsheets — `data/generator/generate_factsheets.py` (free)

```bash
python3 data/generator/generate_factsheets.py --out data/factsheets
mv data/factsheets/fund_facts.json data/     # Windows: move data\factsheets\fund_facts.json data\
```

**What happens:** it checks that every percentage table adds up to 100%, then draws the 10 two-page PDFs into `data/factsheets/` and writes `fund_facts.json`. The second line moves the answer key into `data/`, where the evaluation looks for it.
**Why:** the PDFs (which the RAG system reads) and the answer key (which the evaluation reads) are rebuilt from the same source, so they always agree.

> If you run B1, you must run C3 (`ingest`) again so Chroma holds the new text.

---

## PART C — Ingestion (run once)

### C1. Read the PDFs — `src/ingestion/pdf_loader.py` (free)

```bash
python3 -m src.ingestion.pdf_loader
```

**What happens:** it opens the 10 PDFs, joins each fund's pages into one text, removes the footer, page numbers and disclaimer, and prints one line per fund (pages and number of characters).
**Why:** it checks that the PDFs can be read cleanly. This step only reads; it saves nothing.

### C2. Cut into chunks — `src/ingestion/chunker.py` (free)

```bash
python3 -m src.ingestion.chunker
```

**What happens:** it splits each factsheet into 11 chunks, one per section, and prints `Total chunks: 110` plus one example chunk (the Small Cap exit load).
**Why:** you can see exactly what each chunk looks like, with the `Fund: … | Section: …` header line on top, before anything is embedded.

### C3. Embed and store — `src/ingestion/ingest.py` (needs key)

```bash
python3 -m src.ingestion.ingest
```

**What happens:** it builds the 110 chunks, empties the old Chroma collection, sends each chunk to OpenAI to get its embedding (1,536 numbers), and saves everything in `data/chroma_db/`. Then it prints chunks per fund (11 each) and a test search, where `F05:load_structure` should be at or near the top.
**Why:** the retriever can only search chunks that are stored in Chroma. This costs well under 1 US cent. Run it again only when the PDFs or the chunker change.

---

## PART D — Each node on its own (for teaching)

These steps run one node at a time, so students can see each step's input and output before it is hidden inside the graph. Every step after C3 needs `data/chroma_db/` to exist.

### D1. Deduplicator — `src/graph/nodes/deduplicator.py` (free)

```bash
python3 -m src.graph.nodes.deduplicator
```

**What happens:** it gives the node 6 hand-made chunks, some repeated, and prints `Before: 6 chunks → After: 3 chunks`, keeping the copy with the smallest distance for each ID.
**Why:** it shows how repeats are removed. It runs with no API key and no database, so it's a safe first node to show.

### D2. Graph structure — `src/graph/build_graph.py` (free)

```bash
python3 -m src.graph.build_graph
```

**What happens:** it builds the graph and prints it as Mermaid text. Nothing is called.
**Why:** paste the output into https://mermaid.live to see the whole flow (ambiguity check → expand → retrieve → dedup → rerank → generate) before running it.

### D3. Ambiguity checker — `src/graph/nodes/ambiguity_checker.py` (needs key)

```bash
python3 -m src.graph.nodes.ambiguity_checker
```

**What happens:** it sends 3 test questions to the LLM and prints the decision for each: Small Cap exit load → `False`; bluechip expense ratio → `True`; Sahyadri Gold Fund → `False`.
**Why:** it shows how the pipeline decides whether a question needs expansion. The wording of the reasons will vary, but the True/False answers should not.

### D4. Query expander — `src/graph/nodes/query_expander.py` (needs key)

```bash
python3 -m src.graph.nodes.query_expander
```

**What happens:** it turns "What is the expense ratio of the bluechip fund?" into exactly 4 search queries (two funds × two plans) and prints them.
**Why:** it shows how one vague question becomes 4 precise searches, one per meaning.

### D5. Retriever — `src/graph/nodes/retriever.py` (needs key)

```bash
python3 -m src.graph.nodes.retriever
```

**What happens:** it searches Chroma with "exit load small cap" and prints the 10 closest chunks with their distances. You will see Mid Cap's chunk very close to Small Cap's.
**Why:** it shows how rough vector search is on its own, which is the reason for the next step.

### D6. Reranker — `src/graph/nodes/reranker.py` (needs key; first run downloads ~1 GB)

```bash
python3 -m src.graph.nodes.reranker
```

**What happens:** it retrieves 10 chunks, prints their order from vector search, then reranks them with the cross-encoder and prints the top 5 with scores. `F05:load_structure` should be first.
**Why:** it shows the reranker putting the right fund's chunk at the top. The first run downloads the model; later runs load it from your computer.

### D7. Generator — `src/graph/nodes/generator.py` (needs key)

```bash
python3 -m src.graph.nodes.generator
```

**What happens:** it retrieves 5 chunks for the Small Cap exit-load question (skipping the reranker to keep it light) and prints the grounded answer with `[F05_load_structure]` citations.
**Why:** it shows the grounding rules at work: facts only from the chunks, and a chunk ID after every fact.

---

## PART E — The full pipeline

### E1. Naive RAG — `src/naive_rag.py` (needs key)

```bash
python3 -m src.naive_rag "What is the NAV of Sahyadri Gold Fund?"
```

**What happens:** it retrieves 5 chunks and answers with a loose prompt: no rules, no citations. It prints the chunks used and the answer, which may invent a NAV for a fund that doesn't exist.
**Why:** this is the "before" picture. Show it to the class first, so they can see the problem the pipeline solves.

### E2. Full pipeline, ambiguous question — `src/run.py` (needs key)

```bash
python3 -m src.run "What is the expense ratio of the bluechip fund?"
```

**What happens:** the question goes through all 6 nodes. It prints the answer with citations, then a trace: `Ambiguous: True`, the 4 queries, `40 → after dedup ~15-20 → after rerank 5`, the top 5 chunks and the time taken.
**Why:** this is the whole system in one command, with every step visible. When an answer is wrong, the trace shows which step failed.

### E3. Full pipeline vs naive, side by side — `src/run.py --naive` (needs key)

```bash
python3 -m src.run "What is the NAV of Sahyadri Gold Fund?" --naive
```

**What happens:** it runs the pipeline (which should reply "Not found in the documents.") and then the naive version on the same question, and prints both answers.
**Why:** this is the clearest live demo of the difference grounding makes.

Try these too:

```bash
python3 -m src.run "What is the exit load of Sahyadri Small Cap Fund?"     # clear question, no expansion
python3 -m src.run "Which is the safest Sahyadri fund?"                     # vague word → ambiguous
python3 -m src.run "What is the YTM?"                                       # no fund named → ambiguous
```

---

## PART F — Evaluation (the RAGAS part of Session 5.2)

Run these **in this order**. F1 must run first, because F2, F3 and F4 all read the file it saves.

### F1. Collect the answers — `eval/collect_answers.py` (needs key)

```bash
python3 -m eval.collect_answers
```

**What happens:** it runs all 25 golden-set questions through **both** systems (naive and pipeline) and saves every answer, its 5 chunk texts and their labels to `eval/results/answers_v1.json`. It takes about 2–4 minutes.
**Why:** the answers are made once and scored many times. All three scoring scripts then judge the same answers, and you only pay for the answering once.

### F2. Retrieval metrics — `eval/retrieval_metrics.py` (free)

```bash
python3 -m eval.retrieval_metrics
```

**What happens:** for the 20 answerable questions, it compares the labels of the 5 chunks with the correct labels and prints Precision@5, Recall@5 and F1@5 per question and on average, naive next to pipeline. It saves `eval/results/retrieval_v1.csv`.
**Why:** it tests the **search step alone**, with plain counting and no LLM. It is free, instant and gives the same result every time.

### F3. Our own judges — `eval/custom_judges.py` (needs key)

```bash
python3 -m eval.custom_judges
```

**What happens:** a judge LLM scores groundedness, completeness and answer relevance for every answer, and the 5 unanswerable questions are checked for "Not found". It prints the averages and saves a CSV that lists every unsupported claim and missing fact.
**Why:** students see **how** an LLM judge works, claim by claim, before RAGAS does the same thing for them. Open the CSV to see why a score is low.

### F4. RAGAS — `eval/run_ragas.py` (needs key)

```bash
python3 -m eval.run_ragas
```

**What happens:** RAGAS scores faithfulness, answer relevancy, context precision and context recall for both systems. It prints one table showing naive vs pipeline, the change between them, our own judges' scores alongside, and refusal accuracy, then names the 3 weakest pipeline answers.
**Why:** this is the standard, automated evaluation and the final evidence for the session. Read the 3 weakest answers yourself, because a judge LLM can also be wrong.

---

## PART G — Tests

### G1. Run all tests — `tests/` (free; the ambiguity tests need the key)

```bash
pytest -v
```

**What happens:** pytest runs 26 checks:

- that chunking is correct,
- that the deduplicator works,
- that the golden set's labels and numbers are valid,
- and 10 known ambiguity cases.

Without an API key, the 10 ambiguity tests are **skipped** rather than failed.
**Why:** run it after any change to the code, a prompt or the golden set. It catches breakage in seconds, before a paid evaluation run. Expected: `26 passed` with a key, or `16 passed, 10 skipped` without one.

Run one test file only:

```bash
pytest tests/test_chunker.py -v
```

---

## PART H — The web app (FastAPI backend + React UI)

The web app adds no new RAG logic. The backend calls the same graph as `src/run.py` and reads the same files the evaluation scripts save, and the UI shows them:

```
browser (React, port 5173) ──/api/...──► FastAPI (port 8000) ──► src/graph, eval/results
```

You need two terminals, both opened in the project folder. Do C3 (`ingest`) first, so Chroma has chunks.

### H1. Install the UI libraries — `frontend/` (free, once)

```bash
cd frontend
npm install
cd ..
```

**What happens:** npm reads `frontend/package.json` and downloads React and Vite into `frontend/node_modules/` (about 30 MB).
**Why:** the UI is a React app, and these libraries build and serve it. You run this only once, or again if `package.json` changes. It needs Node.js 18 or newer: check with `node -v`. If `npm` is not found, install Node.js first (on a Mac: `brew install node`).

Also install the two backend libraries, if you installed `requirements.txt` before they were added to it:

```bash
pip install fastapi uvicorn
```

### H2. Start the backend — `backend/main.py` (free to start; questions need the key)

```bash
python3 -m uvicorn backend.main:app --reload --port 8000
```

**What happens:** FastAPI starts on http://localhost:8000. `--reload` restarts it automatically whenever you save a `.py` file. Leave this terminal open: it prints one line per request.
**Why:** the UI cannot run Python. Every question and every score goes through this server.
Check that it works: open http://localhost:8000/docs. It lists every endpoint, and you can try each one in the browser (start with `GET /api/health`).

| Endpoint                          | What it does                                                        |
| --------------------------------- | ------------------------------------------------------------------- |
| `GET /api/health`               | Is the key set, and how many chunks are in Chroma                   |
| `POST /api/ask`                 | Runs the full graph and returns the answer, chunks and trace        |
| `POST /api/ask/stream`          | Same, but sends one event per node as it finishes (the UI uses this) |
| `GET /api/funds`                | The 10 funds, from `data/fund_facts.json`                         |
| `GET /api/funds/F05/chunks`     | The 11 chunks of one fund, exactly as stored in Chroma              |
| `GET /api/funds/F05/pdf`        | The factsheet PDF                                                   |
| `GET /api/eval/v1/summary`      | Naive vs pipeline averages from `eval/results/`                   |
| `GET /api/eval/v1/questions`    | Every golden question with both answers and all its scores          |
| `POST /api/eval/run`            | Starts one of the F1–F4 scripts in the background                   |

The first question you ask loads the reranker. If D6 was never run, this downloads about 1 GB, and that question takes a minute or two. After that, a question takes about 5–10 seconds.

### H3. Start the UI — `frontend/` (free)

In a **second** terminal:

```bash
cd frontend
npm run dev
```

**What happens:** Vite starts on http://localhost:5173. Open that address in your browser. Vite forwards every `/api/...` request to the backend on port 8000, so both must be running.
**Why:** this is the screen you show in class. Saving any file in `frontend/src/` updates the page instantly.

The dot in the top-right corner shows the backend's state:

| Dot   | Meaning                                                    |
| ----- | ---------------------------------------------------------- |
| Green | Ready: the key is set and Chroma has chunks                |
| Amber | Backend running, but no key in `.env` or Chroma is empty |
| Red   | Backend not running: do H2                                 |

### H4. What each page does

| Page           | What you can do                                                                                                                                                                                                                                                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Ask**        | Ask a question, or click a golden-set example. The six steps of the graph light up as they finish. An ambiguous question shows four retriever lanes filling in parallel. Click a citation such as `F05:load_structure` to open that chunk. Each chunk shows how far the reranker moved it (for example "▲ 1 from #2"). Turn on **Compare with naive RAG** to see both answers side by side. |
| **Funds**      | Browse the 10 funds: key facts, a riskometer, returns vs benchmark, and top holdings. The **Chunks** tab shows the 11 chunks the retriever really searches. The **Factsheet PDF** tab shows the PDF. The "Ask →" buttons send a ready-made question to the Ask page.                                                                         |
| **Evaluation** | Run F1 → F4 with one button each and watch their output live. Then compare naive vs pipeline for every metric, and open any golden question to read both answers, the golden labels vs the retrieved labels, and what the judge marked unsupported. F2–F4 stay disabled until F1 has run.                                                    |

The Evaluation page's buttons run exactly the same commands as PART F (`python3 -m eval.collect_answers --set v1`, and so on). F1, F3 and F4 call OpenAI and cost a little money; F2 is free. Only one runs at a time.

To stop either server, press `Ctrl+C` in its terminal.

---

## Summary: what to run, and when

| Situation                                    | Run                                                                  |
| -------------------------------------------- | -------------------------------------------------------------------- |
| First time ever                              | A1 → A2 → A3 → A4 → C3                                           |
| Before class, to check everything works      | A4 → G1 → E2                                                       |
| Teaching the pipeline step by step           | C1 → C2 → D1 → D2 → D3 → D4 → D5 → D6 → D7 → E1 → E2 → E3 |
| Teaching evaluation (RAGAS)                  | F1 → F2 → F3 → F4                                                 |
| After changing a prompt or a node            | G1 → F1 → F2 → F3 → F4                                           |
| After changing a number in `funds_data.py` | B1 → C3 → G1 → F1 → F2 → F3 → F4                               |
| After changing `chunker.py`                | C2 → C3 → G1 → F1 → F2 → F3 → F4                               |
| Demo in class with the web app               | A4 → C3 → H1 (once) → H2 + H3 → open http://localhost:5173        |

## If something goes wrong

| Error                                                     | Cause                                     | Fix                                                      |
| --------------------------------------------------------- | ----------------------------------------- | -------------------------------------------------------- |
| `No PDFs found in .../data/factsheets`                  | The PDFs aren't in the folder             | Copy the 10 PDFs into `data/factsheets/`               |
| `OpenAI key found : False`                              | `.env` is missing or empty              | Do step A3                                               |
| A search returns nothing, or `reranked_chunks` is empty | Chroma is empty                           | Run C3 (`ingest`)                                      |
| `FileNotFoundError: .../answers_v1.json`                | F2, F3 or F4 was run before F1            | Run F1 first                                             |
| `ModuleNotFoundError: No module named 'src'`            | The command was run from the wrong folder | `cd` into `factsheet-fact-checker/` and run it again |
| `No module named uvicorn` or `fastapi`                  | The backend libraries are not installed   | `pip install fastapi uvicorn`                          |
| `npm: command not found`                                | Node.js is not installed                  | Install Node.js 18+ (Mac: `brew install node`), then H1 |
| UI shows a red dot / "Backend offline"                  | H2 is not running                         | Start the backend in a second terminal (H2)              |
| `Address already in use` (port 8000 or 5173)            | An old server is still running            | Press `Ctrl+C` in its terminal, or use `--port 8001`     |
| First question in the UI takes 1–2 minutes              | The reranker is downloading (~1 GB, once) | Wait; later questions take seconds                       |
