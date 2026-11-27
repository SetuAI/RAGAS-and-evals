
# file_understanding.md — What Each Folder and File Does

This file covers every folder and every file in the project. Each file gets two lines: **what it contains** and **what we code in it**.

Files marked **[5.3]** are added in Session 5.3. Everything else is built in Session 5.2.

```
factsheet-fact-checker/
├── README.md, requirements.txt, .env.example, .gitignore
├── docs/        ← theory files (no code)
├── data/        ← the factsheet PDFs, the correct answers, the vector store
├── src/         ← the RAG system (ingestion + LangGraph pipeline)
├── eval/        ← test questions and all the metric code
└── tests/       ← small automatic checks that the code works
```

---

## Fund IDs (F01 to F10)

Every fund has a short ID from F01 to F10. For example, F05 is the short ID for Sahyadri Small Cap Fund, the 5th of the 10 made-up funds.

| ID  | Fund                             |
| --- | -------------------------------- |
| F01 | Sahyadri Bluechip Fund           |
| F02 | Sahyadri Bluechip Index Fund     |
| F03 | Sahyadri Flexi Cap Fund          |
| F04 | Sahyadri Mid Cap Fund            |
| F05 | Sahyadri Small Cap Fund          |
| F06 | Sahyadri Tax Saver Fund          |
| F07 | Sahyadri Balanced Advantage Fund |
| F08 | Sahyadri Liquid Fund             |
| F09 | Sahyadri Short Duration Fund     |
| F10 | Sahyadri Corporate Bond Fund     |

### Where you will see F05

| Where                 | Example                            | What it means                                                                                                                                  |
| --------------------- | ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| PDF file name         | `F05_sahyadri_small_cap_fund.pdf` | `pdf_loader.py` reads the ID from the start of the file name.                                                                                  |
| Chunk ID              | `F05_load_structure`              | The Small Cap Fund's Load Structure section. The generator writes this in citations, like `[F05_load_structure]`.                              |
| Label in the golden set | `F05:load_structure`            | The same chunk, written with a colon. The retrieval metrics compare these labels.                                                              |

So `F05:load_structure` means "section 4 (Load Structure) of the Small Cap Fund's factsheet". That is the chunk holding its exit load: 2% if you sell within 18 months, nil after.

### Why short IDs

We use short IDs because the full name is long, and similar names are easy to mix up ("Bluechip Fund" vs "Bluechip Index Fund"). An ID like F05 cannot be confused with another fund, and it stays the same even if a fund's name changes.

---

## Root folder

| File                 | What it is                                                                                                                                                                                       |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `README.md`        | The first file a student opens. It explains how to set up the project, which commands to run in which order, and what each folder is for.                                                        |
| `requirements.txt` | The list of Python libraries with fixed versions (langgraph, langchain-openai, chromadb, pypdf, sentence-transformers, ragas, pytest). `pip install -r requirements.txt` installs all of them. |
| `.env.example`     | A blank template showing which secret keys are needed (`OPENAI_API_KEY`, `LANGSMITH_API_KEY`). Students copy it to `.env` and fill in their own keys.                                      |
| `.gitignore`       | Tells Git which files never to upload: `.env` (secret keys), `data/chroma_db/` (rebuilt by ingestion), and `eval/results/` (run outputs).                                                  |

---

## `docs/` — theory files

This folder has only explanations, no code. Students read these before they open the code.

| File                                  | What it is                                                                                                                                                                        |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ragas.md`                          | Explains what RAGAS is, why we need it, and how each metric is calculated, with mutual fund examples. Read it before the evaluation part of Session 5.2.                          |
| `file_understanding.md`             | This file. A two-line description of every folder and file in the project.                                                                                                        |
| `project_understanding.md`          | The business scenario, the full flow from question to answer, the RAGAS metrics we calculate, and what the outputs look like.                                                     |
| `pipeline.md`                       | Walks through the LangGraph graph node by node: what goes into each node, what comes out, and which node runs next. Read it before opening `src/graph/`.                        |
| `multimodal_rag.md` **[5.3]** | Explains why a text-only RAG system cannot answer questions whose answer is inside a chart or table. Then it shows how images are turned into searchable text and sent to GPT-4o. |

---

## `data/` — the input data

### `data/generator/`

| File                       | What it is                                                                                                                                                                                                                                 |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `funds_data.py`          | One Python list holding every number for the 10 made-up Sahyadri funds: NAV, expense ratio, exit load, returns, holdings, managers. This is the single source of truth; the PDFs and the answer file are both built from it.               |
| `generate_factsheets.py` | Reads `funds_data.py` and draws one 2-page PDF factsheet per fund using reportlab. It also writes `fund_facts.json`. **[5.3]** A `--with-charts` option adds a NAV-vs-benchmark line chart and a sector pie chart to each PDF. |

### `data/factsheets/`

| File                           | What it is                                                                                                                                                                              |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `F01_…pdf` to `F10_…pdf` | The 10 factsheets that the RAG system searches. In 5.2 they hold text and tables only. **[5.3]** They are regenerated with charts, and some facts then exist only inside a chart. |

### Other files in `data/`

| File / Folder               | What it is                                                                                                                                                                      |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `fund_facts.json`         | Every correct value for all 10 funds in machine-readable form. We use it to write the golden test set answers and to check that those answers are correct.                      |
| `images/` **[5.3]** | The chart and table images cut out of the PDFs, saved as PNG files. Each file name says which fund and which section it came from (for example, `F03_sector_allocation.png`). |
| `chroma_db/`              | The vector database folder. `ingest.py` creates it automatically. It stores every chunk, its embedding and its tags (fund, section, type). It is never uploaded to Git.       |

---

## `src/` — the RAG system

| File             | What it is                                                                                                                                                                                                                                                                                 |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `config.py`    | All settings in one place: model names (GPT-4o-mini for answering, text-embedding-3-small for embeddings), K values (10 to retrieve, 5 after reranking), and folder paths. It also creates the LLM, the embedding model and the reranker once, so every other file imports them from here. |
| `naive_rag.py` | The "before" version: retrieve 5 chunks, then ask the LLM to answer with no rules. We run it only to show how often it makes up numbers, so the grounded version has something to be compared against.                                                                                     |
| `run.py`       | The command-line entry point. `python3 -m src.run "your question"` sends the question through the graph and prints the answer, the citations and a trace of every step.                                                                                                                   |

### `src/ingestion/` — PDFs into the vector store

| File                                   | What it is                                                                                                                                                                                                                                    |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pdf_loader.py`                      | Opens each PDF with pypdf and returns the text of every page, along with the file name and page number. It only reads text; it changes nothing.                                                                                               |
| `chunker.py`                         | Splits each factsheet's text into one chunk per section (Fund at a Glance, NAV and Expense Ratio, Load Structure, and so on). It tags every chunk with `fund_id`, `fund_name` and `section`, so we always know where a chunk came from. |
| `image_extractor.py` **[5.3]** | Finds the charts and tables on each PDF page and saves them as PNG files in `data/images/`. It records which fund and section each image belongs to.                                                                                        |
| `image_captioner.py` **[5.3]** | Sends each PNG to GPT-4o and gets back a text description (for example, "Pie chart: Financial Services 28.6%, IT 14.2% …"). That description becomes a searchable chunk tagged `type: image`.                                              |
| `ingest.py`                          | Runs the whole ingestion in order: load PDFs → make chunks → (5.3: extract and caption images) → create embeddings → save to Chroma. It prints how many chunks were stored per fund.                                                      |

### `src/graph/` — the LangGraph pipeline

| File               | What it is                                                                                                                                                                                                                                               |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `state.py`       | Defines the shared state that every node reads from and writes to: `question`, `is_ambiguous`, `reason`, `queries`, `retrieved_chunks`, `reranked_chunks`, `answer` and `citations`. It is a TypedDict, so every field has a fixed type. |
| `prompts.py`     | Every prompt text in one file: the ambiguity-check prompt, the query-expansion prompt and the grounded-answer prompt. Keeping them together lets students change a prompt without touching the logic.                                                    |
| `build_graph.py` | Connects the nodes into a LangGraph graph and adds the conditional edge: ambiguous questions go to the expander, clear questions go straight to the retriever. It returns the compiled graph that `run.py` and the evaluation scripts call.            |

### `src/graph/nodes/` — one file per step

| File                     | What it is                                                                                                                                                                                                                                                                                                                               |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ambiguity_checker.py` | Sends the question to the LLM with a rule list (no fund named, more than one fund matches, no plan given, no time period given, vague words like "best"). It writes `is_ambiguous` (true/false) and `reason` into the state.                                                                                                         |
| `query_expander.py`    | Runs only when the question is ambiguous. It asks the LLM for exactly 4 queries, one per possible meaning (for example, Bluechip Fund Direct, Bluechip Fund Regular, Bluechip Index Fund Direct, Bluechip Index Fund Regular).                                                                                                           |
| `retriever.py`         | Takes one query, searches Chroma and returns the top 10 chunks with their tags and similarity scores. For an expanded question, LangGraph runs it 4 times in parallel, once per query.                                                                                                                                                   |
| `deduplicator.py`      | Merges the 4 lists of results into one list and removes any chunk that appears more than once (same chunk ID). It keeps the first position each chunk appeared in.                                                                                                                                                                       |
| `reranker.py`          | Scores each (original question, chunk) pair with the `BAAI/bge-reranker-base` cross-encoder and keeps only the top 5. This puts the most useful chunks first and drops chunks about other funds.                                                                                                                                       |
| `generator.py`         | Sends the question and the top 5 chunks to the LLM with strict rules: use only these chunks, give a chunk ID for every fact, say "Not found in the documents" if the answer is missing, and cover each meaning if the question was ambiguous. **[5.3]** If an image chunk is in the top 5, it also sends the actual PNG to GPT-4o. |

---

## `eval/` — measuring the system

### `eval/datasets/`

| File                                   | What it is                                                                                                                                                                                                                       |
| -------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `golden_set_v1.json`                 | 25 test questions for Session 5.2: 10 clear, 10 ambiguous, 5 that the documents cannot answer. Each item has the question, the correct answer, and the relevant `fund:section` labels (for example, `"F04:load_structure"`). |
| `golden_set_v2.json` **[5.3]** | 50 test questions: the 25 from v1, plus 20 that can only be answered from a chart or table, plus 5 more. Used by the evaluation harness.                                                                                         |

### Metric and evaluation scripts

| File                                | What it is                                                                                                                                                                                                                                                                                       |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `retrieval_metrics.py`            | Calculates Precision@K, Recall@K and F1@K in plain Python, with no LLM. It compares the `fund:section` labels of the retrieved chunks against the correct labels in the golden set.                                                                                                            |
| `custom_judges.py`                | Our own LLM-as-judge prompts for groundedness, completeness and answer relevance, written by hand. Students see exactly how a judge works before RAGAS does it for them.                                                                                                                         |
| `run_ragas.py`                    | Runs the golden set through the pipeline, collects question / chunks / answer / correct answer, and scores them with RAGAS: faithfulness, response relevancy, context precision and context recall. **[5.3]** Adds multimodal faithfulness. It prints our scores next to the RAGAS scores. |
| `harness.py` **[5.3]**      | One command that runs the whole evaluation: every golden-set question → pipeline → all 5 metrics → a timestamped CSV in `results/`. This is the command to run after every change to the RAG system.                                                                                        |
| `thresholds.json` **[5.3]** | The minimum allowed score for each metric (for example, faithfulness ≥ 0.85). If a run falls below any of these, the change is rejected.                                                                                                                                                        |
| `compare_runs.py` **[5.3]** | Puts the previous run's CSV next to the latest one and prints a table per metric (old score, new score, change, PASS or FAIL against `thresholds.json`).                                                                                                                                       |
| `results/`                        | The folder where every evaluation run saves its CSV, named by date and time. It is never uploaded to Git.                                                                                                                                                                                        |

---

## `tests/` — automatic checks

Run them all with `pytest tests/`.

| File                                   | What it is                                                                                                                                                                      |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_chunker.py`                    | Checks that all 10 funds produce chunks and that every chunk has `fund_id`, `fund_name` and `section` tags. If chunking breaks, this test fails first.                    |
| `test_ambiguity.py`                  | Sends 5 known-clear and 5 known-ambiguous questions to the ambiguity checker and checks each one is classified correctly. It catches prompt changes that break the classifier.  |
| `test_deduplicator.py`               | Gives the deduplicator lists with overlapping chunks and checks that no chunk appears twice and the order is kept. It runs without any API call.                                |
| `test_regression.py` **[5.3]** | Runs the evaluation harness and fails if any metric falls below `thresholds.json`. This turns "run evals on every change" into a test that blocks a bad change automatically. |
