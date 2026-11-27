
# project_understanding.md — Factsheet Fact-Checker

---

## 1. The scenario: why we are building this

**Sahyadri Mutual Fund** (a made-up company) manages 10 schemes. It has a support team of 40 people who answer questions from investors and distributors over chat and phone.

Every day, the team gets about 1,500 questions like these:

- "What is the exit load if I redeem my Mid Cap units after 8 months?"
- "What is the expense ratio of the bluechip fund?"
- "Who manages the Corporate Bond Fund, and since when?"
- "Can I redeem my Tax Saver SIP instalment from last year?"

To answer, a support person opens the right factsheet PDF, finds the right table and reads out the number. This takes 3 to 5 minutes per question, and people make mistakes, such as reading the Regular Plan expense ratio instead of the Direct Plan one.

Sahyadri wants an AI assistant that reads the factsheets and answers in seconds. The engineering team builds a RAG system. Before launch, the **Head of Compliance** blocks it and asks four questions:

1. "If the assistant tells an investor the exit load is 1% when it is actually 2%, we get a complaint and possibly a regulatory issue. **How do you prove it does not make up numbers?**"
2. "Two of our funds are both called 'Bluechip'. **What happens when an investor does not say which one?**"
3. "**How do you know it found the right part of the right document?**"
4. "Next month you will change the chunk size or the model. **How do you prove the new version is not worse?**"

"I tried 10 questions and it looked fine" does not answer any of these. Compliance needs **numbers**, measured the same way every time, on the same set of test questions.

**This is why we use RAGAS.** RAGAS turns each of the compliance questions into a score:

| Compliance question                                             | What we measure                                                      | Metric                                     |
| --------------------------------------------------------------- | -------------------------------------------------------------------- | ------------------------------------------ |
| Does it make up numbers?                                        | Is every fact in the answer present in the retrieved chunks?         | **Faithfulness**                     |
| Does it actually answer what was asked?                         | Does the answer address the question?                                | **Response Relevancy**               |
| Did it find the right part of the right document, near the top? | Are the useful chunks at the top of the results?                     | **Context Precision**                |
| Did it find everything needed?                                  | Do the retrieved chunks contain every fact the correct answer needs? | **Context Recall**                   |
| Is the new version worse?                                       | Run all metrics again on the same test set and compare               | **Regression testing** (Session 5.3) |

Our project builds this assistant and then produces the evidence Compliance asked for.

---

## 2. What we build, in one view

```
                         ┌────────────────────── ONE-TIME SETUP ──────────────────────┐
  10 factsheet PDFs ───► │ pdf_loader → chunker → embeddings → Chroma vector store    │
                         └─────────────────────────────────────────────────────────────┘

                         ┌──────────────────── EACH QUESTION ─────────────────────────┐
  User question ───────► │ ambiguity_checker                                          │
                         │    ├── clear      → retriever (1 query)                    │
                         │    └── ambiguous  → query_expander (4 queries)             │
                         │                     → retriever × 4 (in parallel)          │
                         │                     → deduplicator                         │
                         │ → reranker (keep top 5) → generator → answer + citations   │
                         └─────────────────────────────────────────────────────────────┘

                         ┌───────────────────── EVALUATION ───────────────────────────┐
  Golden test set ─────► │ run every question through the pipeline                    │
                         │ → Precision@K / Recall@K / F1@K (plain Python)             │
                         │ → our own judges (groundedness, completeness, relevance)   │
                         │ → RAGAS (faithfulness, relevancy, precision, recall)       │
                         │ → score table: naive RAG vs our pipeline                   │
                         └─────────────────────────────────────────────────────────────┘
```

---

## 3. Step 0 — One-time setup (ingestion)

This runs once, before anyone asks a question. Command: `python3 -m src.ingestion.ingest`

1. **`pdf_loader.py`** opens each of the 10 PDFs and reads the text from every page.
2. **`chunker.py`** splits each factsheet into one chunk per section. A factsheet has 11 sections (Fund at a Glance, Investment Objective, NAV and Expense Ratio, Load Structure, Performance, Holdings, and so on), so we get about 110 chunks in total.
3. Each chunk is tagged with where it came from:
   ```json
   {
     "chunk_id": "F04_load_structure",
     "fund_id": "F04",
     "fund_name": "Sahyadri Mid Cap Fund",
     "section": "load_structure",
     "text": "Exit load: 1% if redeemed or switched out within 1 year (365 days) from the date of allotment. Nil if redeemed after 1 year. Minimum SIP amount: Rs 500 per month..."
   }
   ```
4. Each chunk's text is turned into an **embedding**, a list of numbers that represents its meaning. Chunks with similar meanings get similar numbers.
5. All chunks, their embeddings and their tags are saved in **Chroma**, the vector database, in `data/chroma_db/`.

**Output of this step:** about 110 searchable chunks, each one traceable to a fund and a section.

---

## 4. The question flow — from question to answer

We follow two real questions through the pipeline: one ambiguous, one clear.

### Question A (ambiguous): "What is the expense ratio of the bluechip fund?"

#### Node 1 — `ambiguity_checker`

- **Input:** the question.
- **What it does:** sends the question to the LLM with a list of rules. The question is ambiguous if no fund is named, if more than one fund matches the name, if the plan (Direct or Regular) is missing, if the time period is missing, or if it uses vague words like "best" or "good".
- **Output written to state:**
  ```json
  {
    "is_ambiguous": true,
    "reason": "'bluechip fund' matches two schemes (Sahyadri Bluechip Fund and Sahyadri Bluechip Index Fund), and the plan (Direct or Regular) is not given."
  }
  ```
- **Next step:** because `is_ambiguous` is true, the graph goes to `query_expander`. If it were false, it would go straight to `retriever`.

#### Node 2 — `query_expander` (runs only for ambiguous questions)

- **Input:** the question and the reason.
- **What it does:** asks the LLM for exactly 4 queries, one for each possible meaning.
- **Output written to state:**
  ```json
  "queries": [
    "Expense ratio of Sahyadri Bluechip Fund Direct Plan",
    "Expense ratio of Sahyadri Bluechip Fund Regular Plan",
    "Expense ratio of Sahyadri Bluechip Index Fund Direct Plan",
    "Expense ratio of Sahyadri Bluechip Index Fund Regular Plan"
  ]
  ```
- If the question has fewer than 4 meanings, the LLM fills the remaining slots with rewordings of the same meanings, so there are always 4 queries.

#### Node 3 — `retriever` × 4 (runs in parallel)

- **Input:** one query each.
- **What it does:** LangGraph starts 4 copies of the retriever at the same time. Each one searches Chroma and returns its top 10 chunks.
- **Output:** 4 lists of 10 chunks = 40 results. Many repeat. For example, `F01_nav_expense` appears in the lists for query 1 and query 2.

#### Node 4 — `deduplicator`

- **Input:** the 4 lists.
- **What it does:** merges them into one list and removes repeated `chunk_id`s, keeping the first position each chunk appeared in.
- **Output:** about 15 to 20 unique chunks.

#### Node 5 — `reranker`

- **Input:** the original question and the unique chunks.
- **What it does:** the `bge-reranker-base` model reads each (question, chunk) pair together and gives a relevance score. This is more accurate than the vector search, which only compared embeddings.
- **Output:** the top 5 chunks, best first:
  ```
  1. F01_nav_expense        (Bluechip Fund — NAV and Expense Ratio)
  2. F02_nav_expense        (Bluechip Index Fund — NAV and Expense Ratio)
  3. F02_important_notes    ("This is NOT the same scheme as Sahyadri Bluechip Fund…")
  4. F01_fund_at_a_glance
  5. F02_fund_at_a_glance
  ```

#### Node 6 — `generator`

- **Input:** the question, the reason it was ambiguous, and the top 5 chunks.
- **What it does:** sends them to the LLM with strict rules:
  1. Use only the facts in these chunks.
  2. Put the chunk ID next to every fact.
  3. If the question was ambiguous, answer every meaning separately.
  4. If the answer is not in the chunks, say "Not found in the documents."
- **Final output (what the user gets):**
  ```json
  {
    "question": "What is the expense ratio of the bluechip fund?",
    "answer": "Sahyadri has two funds with 'Bluechip' in the name:\n\n• Sahyadri Bluechip Fund (actively managed large cap): Direct Plan 0.55%, Regular Plan 1.65% [F01_nav_expense]\n• Sahyadri Bluechip Index Fund (tracks Nifty 50): Direct Plan 0.18%, Regular Plan 0.62% [F02_nav_expense]\n\nPlease tell me which fund and plan you hold for a single figure.",
    "citations": ["F01_nav_expense", "F02_nav_expense"],
    "trace": {
      "is_ambiguous": true,
      "reason": "'bluechip fund' matches two schemes…",
      "queries": ["…4 queries…"],
      "chunks_before_dedup": 40,
      "chunks_after_dedup": 17,
      "chunks_after_rerank": 5,
      "time_taken_seconds": 4.2
    }
  }
  ```

### Question B (clear): "What is the exit load of Sahyadri Small Cap Fund?"

| Node                  | What happens                                                                                                                    |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `ambiguity_checker` | `is_ambiguous: false`, because one fund is named and exit load does not depend on the plan.                                   |
| `query_expander`    | **Skipped.**                                                                                                              |
| `retriever`         | Runs once with the original question → top 10 chunks.                                                                          |
| `deduplicator`      | Runs but removes nothing, because a single list of 10 has no repeats. (It always runs, which keeps the graph simpler.)          |
| `reranker`          | Top 5. `F05_load_structure` is first. `F04_load_structure` (Mid Cap, which has a similar-looking exit load) is pushed down. |
| `generator`         | "The exit load is 2% if redeemed within 18 months from the date of allotment, and nil after 18 months. [F05_load_structure]"    |

This answer is a good test of the reranker. If the Mid Cap chunk had stayed at the top, the LLM could answer "1% within 1 year", which is the wrong fund's exit load.

### Question C (not in documents): "What is the NAV of Sahyadri Gold Fund?"

Sahyadri has no Gold Fund. The retriever still returns 10 chunks, because vector search always returns something. But none of them mention a gold fund, so the generator must answer:

> "Not found in the documents. Sahyadri's factsheets cover 10 schemes, and none is a Gold Fund."

The naive version (`naive_rag.py`) often makes up a NAV here. This is the clearest demo of why grounding matters.

---

## 5. Evaluation — producing the evidence for Compliance

### 5.1 The golden test set (`eval/datasets/golden_set_v1.json`)

25 questions, written by us, each with the correct answer taken from `fund_facts.json`:

| Type           | Count | Example                                                        |
| -------------- | ----- | -------------------------------------------------------------- |
| Clear          | 10    | "What is the minimum SIP for Sahyadri Liquid Fund?"            |
| Ambiguous      | 10    | "What is the NAV of the bluechip fund?" (two funds, two plans) |
| Not answerable | 5     | "What is the NAV of Sahyadri Gold Fund?"                       |

One item looks like this:

```json
{
  "id": "Q07",
  "question": "What is the exit load of Sahyadri Small Cap Fund?",
  "type": "clear",
  "reference": "2% if redeemed within 18 months from the date of allotment; nil after 18 months.",
  "relevant": ["F05:load_structure"]
}
```

`relevant` uses `fund:section` labels instead of chunk IDs. Labels stay the same even if we change how we chunk, so the test set never needs rewriting.

### 5.2 What we calculate, in teaching order

**Layer 1 — Retrieval metrics in plain Python (no LLM)** — `retrieval_metrics.py`

| Metric                | Question it answers                                     |
| --------------------- | ------------------------------------------------------- |
| **Precision@5** | Of the top 5 chunks, how many are useful?               |
| **Recall@5**    | Of all the useful chunks, how many are in the top 5?    |
| **F1@5**        | A single number that balances Precision@5 and Recall@5. |

**Layer 2 — Our own LLM judges** — `custom_judges.py`

| Metric                     | How our judge calculates it                                                                             |
| -------------------------- | ------------------------------------------------------------------------------------------------------- |
| **Groundedness**     | Split the answer into claims → check each claim against the chunks → supported claims ÷ total claims |
| **Completeness**     | List the facts in the correct answer → count how many the generated answer includes ÷ total facts     |
| **Answer relevance** | Ask the judge: "Does this answer address this question?" → score from 0 to 1                           |

**Layer 3 — RAGAS (the same ideas, automated and standardised)** — `run_ragas.py`

| RAGAS metric                 | Measures                                                           | Pipeline part it checks    | Needs correct answer? |
| ---------------------------- | ------------------------------------------------------------------ | -------------------------- | --------------------- |
| **Faithfulness**       | Every fact in the answer is in the chunks (= groundedness)         | generator                  | No                    |
| **Response Relevancy** | The answer addresses the question (= answer relevance)             | generator                  | No                    |
| **Context Precision**  | Useful chunks are at the top of the list                           | retriever + reranker       | Yes                   |
| **Context Recall**     | The chunks contain every fact needed (= completeness of retrieval) | retriever + query_expander | Yes                   |

**Session 5.3 adds:** **Multimodal Faithfulness**, which checks facts in the answer against both text chunks and chart images. That makes 5 metrics in total.

### 5.3 Which part of the pipeline moves which metric

This is the main teaching point: every part we add exists to improve a specific number.

| What we add                                 | What it changes                                            | Metric that should go up |
| ------------------------------------------- | ---------------------------------------------------------- | ------------------------ |
| Grounded prompt in `generator`            | The LLM stops adding facts from its own memory             | Faithfulness             |
| `query_expander` + parallel `retriever` | Ambiguous questions find chunks for every meaning          | Context Recall           |
| `reranker`                                | Correct chunks move to the top, wrong-fund chunks drop out | Context Precision        |
| "Answer each meaning separately" rule       | The answer covers what was actually asked                  | Response Relevancy       |

### 5.4 The expected output of the evaluation

After `python3 -m eval.run_ragas --set v1`, students get a table like the one below.

> The numbers below are **examples only**, to show the format. The real numbers come from running the code.

```
=== Factsheet Fact-Checker — Evaluation on golden_set_v1 (25 questions) ===

Metric                 Naive RAG    Our Pipeline    Change
---------------------------------------------------------
Precision@5              0.38          0.62         +0.24
Recall@5                 0.61          0.88         +0.27
F1@5                     0.47          0.73         +0.26
Faithfulness             0.71          0.96         +0.25
Response Relevancy       0.78          0.91         +0.13
Context Precision        0.55          0.84         +0.29
Context Recall           0.64          0.90         +0.26

Our judge vs RAGAS (same 25 questions):
  Groundedness (ours) 0.95  ↔  Faithfulness (RAGAS) 0.96
  Answer relevance (ours) 0.89  ↔  Response Relevancy (RAGAS) 0.91

Worst 3 questions (lowest faithfulness):  Q14, Q19, Q22  → saved to eval/results/
```

Each run also saves a CSV with one row per question: the question, the answer, the retrieved chunk IDs and every score. Students can open the worst questions and see exactly why they scored low.

---

## 6. What changes in Session 5.3

| Session 5.2 (this build)             | Session 5.3 (extension)                                      |
| ------------------------------------ | ------------------------------------------------------------ |
| Factsheets have text and tables only | Factsheets get charts (NAV vs benchmark, sector pie)         |
| 25 test questions                    | 50 test questions, 20 of them answerable only from a chart   |
| 4 RAGAS metrics                      | 4 RAGAS metrics + Multimodal Faithfulness                    |
| Run the evaluation by hand           | `harness.py` runs everything with one command              |
| Compare two versions by eye          | `compare_runs.py` + `thresholds.json` give PASS / FAIL   |
| —                                   | `test_regression.py` blocks any change that lowers a score |

This answers Compliance's fourth question: every future change is tested against the same 50 questions and is rejected automatically if any score drops below the agreed minimum.

---

## 7. Summary in five lines

1. **Problem:** support staff answer 1,500 factsheet questions a day, slowly and with mistakes.
2. **Solution:** a LangGraph RAG pipeline that checks for ambiguity, expands ambiguous questions into 4 queries, deduplicates, reranks, and answers only from cited chunks.
3. **Output for the user:** a cited answer that covers every meaning of an ambiguous question, or "Not found in the documents."
4. **Output for Compliance:** a score table with Precision@K, Recall@K, F1@K, faithfulness, response relevancy, context precision and context recall, comparing naive RAG with our pipeline.
5. **Why RAGAS:** it turns "it looks fine" into numbers that are measured the same way every time and can be compared after every change.
