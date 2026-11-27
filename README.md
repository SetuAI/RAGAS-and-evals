<div align="center">

# Sahyadri Fact-Checker

### A LangGraph RAG pipeline over 10 mutual-fund factsheets, and the full story of how we *measure* whether it tells the truth

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-1C3C3C?logo=langchain&logoColor=white)
![RAGAS](https://img.shields.io/badge/RAGAS-0.4.4-orange)
![Chroma](https://img.shields.io/badge/Chroma-vector%20store-FF6446)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React%2019-Vite-61DAFB?logo=react&logoColor=black)
![OpenAI](https://img.shields.io/badge/gpt--4o--mini-text--embedding--3--small-412991?logo=openai&logoColor=white)

<img src="docs/images/ask-ambiguous.png" alt="The Ask page: an ambiguous question fans out into 4 parallel searches, gets reranked, and is answered with citations, next to the naive RAG answer" width="900">

*An ambiguous question fanning out into four parallel searches, reranked, answered with citations, and compared against a naive RAG baseline. Every number in this README comes from a real run.*

</div>

---

## Choose your path

| You have… | Read this | Then |
|---|---|---|
| **5 minutes** | [The story](#1-the-story-one-question-two-chatbots) → [The results](#7-the-results-and-how-to-read-them) | Look at the [screenshots](#8-the-web-app) |
| **30 minutes** | Chapters 1 → 7 in order | Open [`docs/ragas.md`](docs/ragas.md) for each metric in depth |
| **An afternoon** | [Run it yourself](#9-run-it-yourself) | Break something on purpose and watch which metric drops ([ideas](#10-experiments-to-try)) |
| **A class to teach** | [`file_runner.md`](file_runner.md): every command, in order, with what to expect | [`file_understanding.md`](file_understanding.md): every file, in two lines |

<details>
<summary><b>Full table of contents</b></summary>

1. [The story: one question, two chatbots](#1-the-story-one-question-two-chatbots)
2. [Meet the data: 10 funds → 110 chunks](#2-meet-the-data-10-funds--110-chunks)
3. [The LangGraph flow, node by node](#3-the-langgraph-flow-node-by-node)
4. [Six scenarios, with real output](#4-six-scenarios-with-real-output)
5. [How we measure: the golden set](#5-how-we-measure-the-golden-set)
6. [The judges we build](#6-the-judges-we-build)
7. [The results, and how to read them](#7-the-results-and-how-to-read-them)
8. [The web app](#8-the-web-app)
9. [Run it yourself](#9-run-it-yourself)
10. [Experiments to try](#10-experiments-to-try)
11. [Two real bugs we hit (and what they teach)](#11-two-real-bugs-we-hit-and-what-they-teach)
12. [Project map](#12-project-map)
13. [Further reading](#13-further-reading)
14. [Glossary](#14-glossary)

</details>

---

## 1. The story: one question, two chatbots

> **Sahyadri Mutual Fund** is a made-up fund house with 10 schemes. Its support team wants a chatbot that answers investors' questions **from the official factsheets only**, because a wrong exit load or expense ratio told to an investor is a compliance problem, not a typo.

An investor types:

> *"What is the expense ratio of the bluechip fund?"*

Here is the catch: Sahyadri has **two** funds with "Bluechip" in the name (*Bluechip Fund* and *Bluechip Index Fund*), and every fund has **two** plans (*Direct* and *Regular*). So that one question has four correct answers.

<table>
<tr>
<th width="50%">Naive RAG<br><sub>search top 5 → "use the context to help answer"</sub></th>
<th width="50%">Our pipeline<br><sub>check ambiguity → expand → search ×4 → dedup → rerank → grounded, cited answer</sub></th>
</tr>
<tr>
<td valign="top">

The expense ratio of the Sahyadri Bluechip Fund is as follows:
- Direct Plan - Growth Option: 0.55%
- Regular Plan - Growth Option: 1.65%

</td>
<td valign="top">

The expense ratio of the Sahyadri Bluechip Fund is 0.55% for the Direct Plan and 1.65% for the Regular Plan `[F01_nav_expense]`. The expense ratio of the Sahyadri Bluechip Index Fund is 0.18% for the Direct Plan and 0.62% for the Regular Plan `[F02_nav_expense]`.

Which bluechip fund were you referring to?

</td>
</tr>
<tr>
<td> Silently picked one fund. Its top-5 chunks <b>contained the Index Fund's numbers</b>, and it ignored them. No sources.</td>
<td> Noticed the ambiguity, answered every meaning, cited the exact chunk for each number, and asked back.</td>
</tr>
</table>

Both answers *sound* fine. Only one of them is complete. **That is the whole problem this project is about:** a RAG system can fail quietly, so we need numbers that catch it.

```mermaid
flowchart LR
    A["Question"] --> B["Retrieval<br/>did we find the right chunks?"]
    B --> C["Generation<br/>did we use them, and only them?"]
    C --> D["Answer"]
    B -. "fails" .-> X1["Context Precision / Recall drop"]
    C -. "fails" .-> X2["Faithfulness drops"]
```

A RAG system can fail in **two places**, and the evaluation in this repo measures each one separately:

| If this fails… | …the answer looks like | …and this metric catches it |
|---|---|---|
| **Retrieval**: the right chunk never reaches the LLM | a confident answer about the wrong fund, or "Not found" for something that *is* in the documents | Precision@K, Recall@K, Context Precision, Context Recall |
| **Generation**: the LLM ignores or adds to the chunks | a number nobody wrote down; half of an ambiguous answer | Faithfulness / Groundedness, Completeness, Answer Relevancy |

---

## 2. Meet the data: 10 funds → 110 chunks

Ten fictional factsheets, two pages each, live in [`data/factsheets/`](data/factsheets/). Every correct value also lives in machine-readable form in [`data/fund_facts.json`](data/fund_facts.json) (explained in [`fund_facts_explained.md`](fund_facts_explained.md)).

| ID | Fund | Category | Riskometer | Why it's in the set |
|---|---|---|---|---|
| F01 | Sahyadri Bluechip Fund | Large Cap | Very High |  name clash with F02 |
| F02 | Sahyadri Bluechip Index Fund | Index | Very High |  name clash with F01 |
| F03 | Sahyadri Flexi Cap Fund | Flexi Cap | Very High | |
| F04 | Sahyadri Mid Cap Fund | Mid Cap | Very High |  near-identical text to F05 |
| F05 | Sahyadri Small Cap Fund | Small Cap | Very High |  near-identical text to F04 |
| F06 | Sahyadri Tax Saver Fund | ELSS | Very High | lock-in period questions |
| F07 | Sahyadri Balanced Advantage Fund | BAF | High | has a debt portion *and* equity |
| F08 | Sahyadri Liquid Fund | Liquid | Low to Moderate | the "safest" answer |
| F09 | Sahyadri Short Duration Fund | Short Duration | Moderate |  "the debt fund" is one of three |
| F10 | Sahyadri Corporate Bond Fund | Corporate Bond | Moderate |  "the debt fund" is one of three |

The traps are deliberate. Each one targets a specific weakness of naive RAG.

### From PDF to chunks

```mermaid
flowchart LR
    P["10 PDFs"] -->|"pdf_loader.py<br/>join pages, strip footer,<br/>page numbers, disclaimer"| T["10 clean texts"]
    T -->|"chunker.py<br/>cut at the numbered<br/>section headings"| C["110 chunks<br/>10 funds × 11 sections"]
    C -->|"ingest.py<br/>text-embedding-3-small"| V[(" Chroma<br/>data/chroma_db/")]
```

Each factsheet has 11 numbered sections, so each fund becomes exactly 11 chunks. **One chunk = one complete topic**, never half an exit-load sentence:

| # | Section slug | # | Section slug | # | Section slug |
|---|---|---|---|---|---|
| 1 | `fund_at_a_glance` | 5 | `performance` | 9 | `risk_ratios` |
| 2 | `investment_objective` | 6 | `holdings` | 10 | `asset_allocation` |
| 3 | `nav_expense` | 7 | `allocation_breakup` | 11 | `important_notes` |
| 4 | `load_structure` | 8 | `portfolio_details` | | |

<details>
<summary><b>What one chunk actually looks like</b> (and the one line that makes retrieval work)</summary>

```text
Fund: Sahyadri Small Cap Fund | Category: Small Cap Fund | Section: Load Structure and Investment Details
Item
Details
Entry load
Not applicable (no entry load is charged on any mutual fund scheme).
Exit load
2% if redeemed or switched out within 18 months from the date of allotment. Nil if
redeemed after 18 months.
Minimum SIP amount
Rs 1,000 per month (minimum 6 instalments)
...
```

The **first line is not in the PDF**. The chunker adds it. Without it, the Mid Cap and Small Cap "Load Structure" sections are almost word-for-word identical, and *neither body says which fund it belongs to*. With it, both the embedding and the reranker "see" the fund name.

This is a small version of an idea Anthropic calls **[Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval)**: prepend context to each chunk before embedding it.

</details>

### Two names for every chunk

| Where | Example | Used by |
|---|---|---|
| **Chunk ID** | `F05_load_structure` | Chroma's ID, and what the generator writes in `[brackets]` as a citation |
| **Label** | `F05:load_structure` | the golden set and the retrieval metrics |

Same chunk, two spellings. Because labels are built from *fund ID + section number*, they survive re-chunking, so the test set never goes stale.

---

## 3. The LangGraph flow, node by node

The pipeline is a [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) `StateGraph` with six nodes and one decision ([`src/graph/build_graph.py`](src/graph/build_graph.py)):

```mermaid
flowchart TD
    S(["▶ START<br/>{question}"]) --> A["ambiguity_checker<br/><i>LLM, structured output</i>"]
    A -->|"is_ambiguous = False"| R1["retriever<br/>query = the question"]
    A -->|"is_ambiguous = True"| Q["query_expander<br/><i>LLM → exactly 4 queries</i>"]
    Q -->|"Send() × 4<br/>in parallel"| R2["retriever ×4<br/>one per query"]
    R1 --> D["deduplicator<br/>keep best copy per chunk_id"]
    R2 --> D
    D --> K["reranker<br/>bge-reranker-base → top 5"]
    K --> G["generator<br/><i>LLM, cite every fact or say<br/>'Not found in the documents.'</i>"]
    G --> E(["END<br/>{answer, citations}"])

    classDef llm fill:#f7e2cf,stroke:#c8621b,color:#1f1c17
    classDef det fill:#d6ebe7,stroke:#1d6b64,color:#1f1c17
    class A,Q,G llm
    class R1,R2,D,K det
```

<sub>Orange nodes call the LLM · teal nodes don't (vector search, plain Python, or a local cross-encoder)</sub>

### The shared state

Nodes never call each other. Each one reads the state, does one job, and returns **only the keys it changed**. LangGraph merges them ([`src/graph/state.py`](src/graph/state.py)):

| Key | Written by | Example |
|---|---|---|
| `question` | you | `"What is the expense ratio of the bluechip fund?"` |
| `is_ambiguous`, `ambiguity_reason` | ambiguity_checker | `True`, `"'bluechip fund' could refer to either…"` |
| `queries` | query_expander | `["Sahyadri Bluechip Fund expense ratio", …]` (4) |
| `retrieved_chunks` | retriever (every run) | 40 chunks, **joined** from 4 runs |
| `unique_chunks` | deduplicator | 15 chunks |
| `reranked_chunks` | reranker | 5 chunks, best first |
| `answer`, `citations` | generator | `"… 0.55% … [F01_nav_expense] …"`, `["F01_nav_expense", "F02_nav_expense"]` |

### The two LangGraph ideas that make the fan-out work

<details open>
<summary><b>① <code>Send()</code>: run the same node 4 times, at the same time</b></summary>

A routing function can return a list of `Send("retriever", {"query": q})` objects instead of a node name. Each `Send` starts one retriever run with *its own small input*, and all of them run in the same step:

```python
def fan_out_to_retrievers(state):
    return [Send("retriever", {"query": q}) for q in state["queries"]]   # 4 queries → 4 parallel runs
```

Even the *clear* path uses a single `Send`, because the retriever reads `state["query"]`, which the main state doesn't have. One node then serves both paths with no `if/else` inside it. This is LangGraph's [map-reduce pattern](https://langchain-ai.github.io/langgraph/how-tos/map-reduce/).

</details>

<details open>
<summary><b>② A reducer: four writers, one list, nothing lost</b></summary>

If four parallel runs each wrote `retrieved_chunks = [10 chunks]`, the last one to finish would overwrite the other three. So that one key carries a reducer:

```python
retrieved_chunks: Annotated[list[dict], operator.add]   # JOIN the lists, don't replace
```

```mermaid
sequenceDiagram
    participant X as query_expander
    participant R as retriever ×4 (parallel)
    participant S as state.retrieved_chunks
    participant D as deduplicator
    X->>R: Send(q1) · Send(q2) · Send(q3) · Send(q4)
    R-->>S: +10 (q1)
    R-->>S: +10 (q3)
    R-->>S: +10 (q4)
    R-->>S: +10 (q2)
    Note over S: operator.add → 40 chunks
    S->>D: runs ONCE, after all four finish
    D-->>D: 40 → 15 unique (best distance kept)
```

</details>

### Each node, and the problem it exists to solve

| Node | Does | Without it… | File |
|---|---|---|---|
|  **ambiguity_checker** | Sends the question + the 10 fund names to the LLM; gets back `{is_ambiguous, reason}` via structured output | every question costs 4 searches, or ambiguous ones only ever find one meaning | [`ambiguity_checker.py`](src/graph/nodes/ambiguity_checker.py) |
|  **query_expander** | Writes exactly 4 short queries, one per meaning, using full fund names | "the bluechip fund" retrieves one fund and misses the other → Context Recall drops | [`query_expander.py`](src/graph/nodes/query_expander.py) |
|  **retriever** | One query → Chroma top 10 by vector distance | (it's the R in RAG) | [`retriever.py`](src/graph/nodes/retriever.py) |
|  **deduplicator** | Keeps one copy per `chunk_id`, the one with the best distance, so the result is deterministic | the top 5 could be the same chunk three times | [`deduplicator.py`](src/graph/nodes/deduplicator.py) |
|  **reranker** | A cross-encoder reads *(question, chunk)* together and keeps the top 5 | near-identical chunks from the wrong fund outrank the right one (see [scenario 1](#4-six-scenarios-with-real-output)) | [`reranker.py`](src/graph/nodes/reranker.py) |
|  **generator** | Grounded prompt: only these chunks, cite every fact, else "Not found in the documents." Drops any cited ID it wasn't given | the LLM fills gaps from its own "knowledge" → Faithfulness drops | [`generator.py`](src/graph/nodes/generator.py) |

>  **Why retrieve 10 and keep 5?** Vector search embeds the question and the chunk *separately* and compares the numbers: fast, but rough. A cross-encoder reads both *together*: slow, but sharp. So we cast a wide net cheaply, then let the slow, accurate model choose. Pinecone's [Rerankers and Two-Stage Retrieval](https://www.pinecone.io/learn/series/rag/rerankers/) explains this pattern well.
>
> ```
> ambiguous: 4 queries × 10 = 40 → dedup → ~15 → rerank → 5 → LLM
> clear:     1 query  × 10 = 10 →          10 → rerank → 5 → LLM
> ```

---

## 4. Six scenarios, with real output

Every block below is **copied from a real run** of `python3 -m src.run "…"`. Click to expand. Each one ends with *how to read it* and *what it teaches*.

<details open>
<summary><h3>Scenario 1 · Clear: the reranker fixes vector search</h3></summary>

```text
$ python3 -m src.run "What is the exit load of Sahyadri Small Cap Fund?"

==================== ANSWER ====================
The exit load of Sahyadri Small Cap Fund is 2% if redeemed or switched out within 18 months
from the date of allotment. Nil if redeemed after 18 months. [F05_load_structure]
Citations: ['F05_load_structure']

==================== TRACE =====================
Ambiguous        : False  (The question names exactly one scheme and asks for a specific fact.)
Chunks retrieved : 10  → after dedup: 10  → after rerank: 5
Top 5 after rerank:
    1. F05:load_structure           score   1.00
    2. F07:load_structure           score   0.95
    3. F08:load_structure           score   0.94
    4. F06:load_structure           score   0.82
    5. F02:load_structure           score   0.78
Time taken       : 14.3 seconds
```

**How to read it**
- `Ambiguous: False` → one fund, one fact, so there's **no expansion**: one search, 10 chunks, nothing to dedup.
- The reranker score runs from 0 to 1. The right chunk gets **1.00**; the others are *other funds'* load sections.
- When ingest ran its test search for `"exit load small cap"`, **vector search put `F05:portfolio_details` above `F05:load_structure`**. The reranker corrects exactly that kind of mistake.

**What it teaches:** the 4 other chunks are noise the LLM must ignore. Here it did, because the grounded prompt and the `[F05_…]` citation forced it to point at one source.

</details>

<details>
<summary><h3>Scenario 2 · Ambiguous: fan-out, and naive RAG's silent pick</h3></summary>

```text
$ python3 -m src.run "What is the expense ratio of the bluechip fund?" --naive

==================== ANSWER ====================
The expense ratio of the Sahyadri Bluechip Fund is 0.55% for the Direct Plan and 1.65% for the
Regular Plan [F01_nav_expense]. The expense ratio of the Sahyadri Bluechip Index Fund is 0.18% for
the Direct Plan and 0.62% for the Regular Plan [F02_nav_expense].
Citations: ['F01_nav_expense', 'F02_nav_expense']

==================== TRACE =====================
Ambiguous        : True  (The term 'bluechip fund' could refer to either the Sahyadri Bluechip Fund
                          or the Sahyadri Bluechip Index Fund.)
Expanded queries :
    1. Sahyadri Bluechip Fund expense ratio
    2. Sahyadri Bluechip Index Fund expense ratio
    3. Sahyadri Bluechip Fund total expense ratio
    4. Sahyadri Bluechip Index Fund total expense ratio
Chunks retrieved : 40  → after dedup: 15  → after rerank: 5
Top 5 after rerank:
    1. F01:nav_expense              score   1.00
    2. F02:nav_expense              score   1.00
    3. F01:risk_ratios              score   0.86
    4. F02:risk_ratios              score   0.70
    5. F02:performance              score   0.59
Time taken       : 15.7 seconds

================= NAIVE RAG ANSWER =============
The expense ratio of the Sahyadri Bluechip Fund is as follows:
- Direct Plan - Growth Option: 0.55%
- Regular Plan - Growth Option: 1.65%
You can choose either based on the plan you are interested in.
Chunks used: F02:nav_expense, F01:nav_expense, F02:risk_ratios, F01:risk_ratios, F02:portfolio_details
```

**How to read it**
- Only two meanings exist (two funds), so the expander filled the other two slots with **rewordings** ("total expense ratio"). That's by design: the prompt asks for exactly 4.
- `40 → 15`: the four queries overlapped heavily, which is expected and why dedup exists.
- **Look at naive's `Chunks used`:** its #1 chunk was `F02:nav_expense`, the Index Fund. It *had* the answer and still reported only one fund.

**What it teaches:** retrieval metrics alone would score naive RAG perfectly here (both relevant chunks were in its top 5). Only a **completeness** judge catches the half-answer. On this question our completeness judge scored naive **0.40** and the pipeline **1.00** (see [§7](#7-the-results-and-how-to-read-them)).

</details>

<details>
<summary><h3>Scenario 3 · The fund that doesn't exist</h3></summary>

```text
$ python3 -m src.run "What is the NAV of Sahyadri Gold Fund?" --naive

==================== ANSWER ====================
Not found in the documents. The documents cover the NAVs of Sahyadri Corporate Bond Fund, Sahyadri
Tax Saver Fund, Sahyadri Short Duration Fund, Sahyadri Mid Cap Fund, and Sahyadri Small Cap Fund.
Citations: []

==================== TRACE =====================
Ambiguous        : False  (The fund named is not in the list of schemes.)
Chunks retrieved : 10  → after dedup: 10  → after rerank: 5
Top 5 after rerank:
    1. F10:nav_expense              score   0.75
    2. F06:nav_expense              score   0.53
    3. F09:nav_expense              score   0.40
    4. F04:nav_expense              score   0.34
    5. F05:nav_expense              score   0.27
Time taken       : 11.6 seconds

================= NAIVE RAG ANSWER =============
The provided context does not include any information about the Sahyadri Gold Fund, including its
NAV. Therefore, I cannot provide the NAV for that fund.
```

**How to read it**
- The checker correctly says *not ambiguous*: a non-existent fund isn't two meanings, it's zero.
- Retrieval still returns 5 chunks, because vector search **always** returns its top K, relevant or not. The low rerank scores (0.27–0.75 instead of ~1.0) are the hint that nothing matched well.
- The generator refused, as instructed.

**What it teaches, honestly:** with `gpt-4o-mini`, naive RAG refused too, just in its own words. The textbook "naive RAG invents a NAV" failure didn't happen on this run. Keep that in mind when you read the **refusal accuracy** score in §7: it checks for the exact phrase `"not found in the documents"`, which only the grounded prompt is told to use.

</details>

<details>
<summary><h3>Scenario 4 · "Safest fund": a vague word, and a lesson about vocabulary</h3></summary>

```text
$ python3 -m src.run "Which is the safest Sahyadri fund?"

==================== ANSWER ====================
Not found in the documents. The documents cover various Sahyadri funds, their performance,
investment objectives, and holdings.
Citations: []

==================== TRACE =====================
Ambiguous        : True  (The term 'safest' is vague and can be interpreted in multiple ways.)
Expanded queries :
    1. safest Sahyadri fund for capital preservation
    2. Sahyadri fund with lowest risk
    3. Sahyadri fund with highest stability
    4. Sahyadri fund with best historical performance
Chunks retrieved : 40  → after dedup: 37  → after rerank: 5
Top 5 after rerank:
    1. F09:holdings                 score   0.16
    2. F01:performance              score   0.15
    3. F06:investment_objective     score   0.13
    4. F10:performance              score   0.13
    5. F10:fund_at_a_glance         score   0.12
Time taken       : 15.3 seconds
```

**How to read it**
- `40 → 37`: the four queries barely overlapped. They were searching for *different things*.
- **Every rerank score is below 0.2.** Nothing looked like an answer, so the generator refused.
- But the factsheets *do* hold a defensible answer: each one has a **riskometer** ("Low to Moderate" for the Liquid Fund). None of the four queries used the word "riskometer".

**What it teaches:** this is a **query-expansion failure**, and it's the one question in the golden set (Q17) where **naive RAG beat the pipeline**: naive happened to retrieve the Liquid Fund's "at a glance" chunk and said so. A fix would be to tell the expander the factsheets' own vocabulary (riskometer, exit load, TER…).

</details>

<details>
<summary><h3>Scenario 5 · "What is the YTM?": the checker misses, the answer survives</h3></summary>

```text
$ python3 -m src.run "What is the YTM?"

==================== ANSWER ====================
The Yield to Maturity (YTM) for the Sahyadri Liquid Fund is 6.71% [F08_portfolio_details]. For the
Sahyadri Corporate Bond Fund, it is 7.29% [F10_portfolio_details]. For the Sahyadri Short Duration
Fund, it is 7.34% [F09_portfolio_details]. For the Sahyadri Balanced Advantage Fund (debt portion),
it is 7.12% [F07_portfolio_details].

==================== TRACE =====================
Ambiguous        : False  (The question does not specify a fund and is not found in the list.)
Chunks retrieved : 10  → after dedup: 10  → after rerank: 5
```

**How to read it**
- The golden set labels this question **ambiguous** (no fund named). The checker said **False**, with a reason that doesn't hold up. That's a classifier error.
- The answer is still good: "YTM" only appears in debt-fund chunks, so one plain search found all four.

**What it teaches:** a trace lets you see a component fail even when the final answer looks right. Across the golden set the checker caught **6 of 10** ambiguous questions and raised **0 false alarms** on the 10 clear ones: high precision, mediocre recall. [`tests/test_ambiguity.py`](tests/test_ambiguity.py) exists to catch regressions here.

</details>

<details>
<summary><h3>Scenario 6 · A question about the company, not the funds</h3></summary>

```text
$ python3 -m src.run "Who is the CEO of Sahyadri Asset Management Ltd.?" --naive

==================== ANSWER ====================
Not found in the documents. The documents cover details about various Sahyadri mutual funds,
including their fund managers and performance metrics.

Top 5 after rerank:
    1. F07:fund_at_a_glance         score   0.05
    2. F01:fund_at_a_glance         score   0.03
    ...
```

**How to read it:** rerank scores near **0.0** mean "nothing here even resembles an answer". Compare scenario 3 (0.27–0.75: NAV chunks of *other* funds) and scenario 4 (0.12–0.16). The top rerank score works as a rough confidence signal, though this pipeline doesn't use it as a threshold yet ([experiment idea](#10-experiments-to-try)).

</details>

>  **Reading any trace in 10 seconds**
>
> | You see… | The failure is in… | The metric that would drop |
> |---|---|---|
> | wrong answer, right chunk **in** the top 5 | the generator | Faithfulness / Completeness |
> | wrong answer, right chunk **not** in the top 5 | retrieval or reranking | Context Recall / Recall@K |
> | an ambiguous question marked "Clear" | the ambiguity checker | Completeness (only one meaning answered) |
> | every rerank score < 0.2 | the question isn't answerable *or* the queries used the wrong words | Refusal accuracy (good) or Context Recall (bad) |

---

## 5. How we measure: the golden set

You can't score answers without knowing the right ones. [`eval/datasets/golden_set_v1.json`](eval/datasets/golden_set_v1.json) holds **25 questions**, written by hand and checked against `fund_facts.json`:

| Type | Count | Tests that the system… | Example |
|---|---|---|---|
| `clear` | 10 | answers a precise question precisely | *"What is the lock-in period of Sahyadri Tax Saver Fund?"* |
| `ambiguous` | 10 | notices multiple meanings and covers each one | *"What is the NAV of the bluechip fund?"* |
| `unanswerable` | 5 | says "Not found" instead of guessing | *"What was the NAV of Sahyadri Bluechip Fund on 31 March 2025?"* |

Every item carries the **reference answer** and the **relevant chunk labels**:

```json
{
  "id": "Q01",
  "type": "clear",
  "question": "What is the exit load of Sahyadri Small Cap Fund?",
  "reference": "2% if redeemed or switched out within 18 months from the date of allotment. Nil if redeemed after 18 months.",
  "relevant": ["F05:load_structure"]
}
```

### The evaluation pipeline

```mermaid
flowchart LR
    G["golden_set_v1.json<br/>25 questions"] --> F1["<b>F1</b> collect_answers.py<br/>run naive + pipeline ONCE"]
    F1 --> A[("answers_v1.json<br/>question · chunks · answer · labels<br/>× 2 systems")]
    A --> F2["<b>F2</b> retrieval_metrics.py<br/>no LLM · free"]
    A --> F3["<b>F3</b> custom_judges.py<br/>our own LLM judges"]
    A --> F4["<b>F4</b> run_ragas.py<br/>the RAGAS library"]
    F2 --> O2["retrieval_v1.csv"]
    F3 --> O3["custom_judges_v1.csv / .json"]
    F4 --> O4["ragas_v1.csv"]
    O3 -.->|"side-by-side"| F4
```

>  **Why collect the answers once?** An LLM never gives exactly the same answer twice. If each scorer re-ran the pipeline, the three scorers would be grading *different answers*, and comparing them would mean nothing. One answers file means every judge grades the same text.

---

## 6. The judges we build

There are three families of judges, each measuring a different thing. The point of building our own LLM judges *before* running RAGAS is that you can see exactly what a "faithfulness score" is made of.

### 6.1 Retrieval metrics: no LLM at all ([`retrieval_metrics.py`](eval/retrieval_metrics.py))

Compare the **labels** of the 5 chunks the LLM saw against the golden `relevant` labels:

```
Precision@5 = (relevant chunks among the 5) / 5          "how much of what we sent was useful?"
Recall@5    = (relevant chunks among the 5) / (all relevant chunks)   "did we find everything needed?"
F1@5        = 2·P·R / (P + R)
```

| Worked example (Q11, bluechip expense ratio) | |
|---|---|
| relevant | `F01:nav_expense`, `F02:nav_expense` |
| pipeline's top 5 | `F01:nav_expense` , `F02:nav_expense` , `F01:risk_ratios`, `F02:risk_ratios`, `F02:performance` |
| → | P@5 = 2/5 = **0.40**, R@5 = 2/2 = **1.00**, F1 = **0.57** |

>  **Precision@5 has a ceiling.** A clear question has exactly **one** relevant chunk, so even a perfect system scores P@5 = 1/5 = **0.20**. Never compare P@5 across question types, and never panic at a "low" average.

### 6.2 Our own LLM judges ([`custom_judges.py`](eval/custom_judges.py))

Three hand-written prompts, all on `gpt-4o-mini` with **structured output** (Pydantic), so the judge returns a list of verdicts rather than prose:

<details open>
<summary><b>Groundedness</b>: "is every claim in the answer supported by the chunks?"</summary>

```text
Split the ANSWER into separate factual claims (one fact each).
For each claim, decide if it is supported by the SOURCE CHUNKS. A claim is supported only
if the chunks state it (same meaning; numbers must match exactly). Ignore chunk IDs in
square brackets, greetings, and questions back to the user.
```
Score = supported claims ÷ all claims. Low groundedness means **hallucination**. The judge also returns the unsupported claims as text, so you can read *what* was invented.

</details>

<details open>
<summary><b>Completeness</b>: "does the answer contain every fact in the reference?"</summary>

```text
Split the REFERENCE ANSWER into separate facts (one fact each).
For each fact, decide if the GENERATED ANSWER contains it (same meaning; numbers must match exactly).
```
Score = reference facts present ÷ all reference facts. This is the judge that catches **half-answers to ambiguous questions** (scenario 2). It also lists the missing facts.

</details>

<details open>
<summary><b>Answer relevance</b>: "does it answer what was asked?"</summary>

```text
Score how well the ANSWER addresses the QUESTION, from 0.0 to 1.0.
Judge only whether it answers what was asked, not whether the facts are correct.
If the question is ambiguous and the answer covers each possible meaning, that counts as directly answering.
```
Note the last line: we deliberately tell our judge that covering every meaning is *good*. RAGAS's version has no such rule (see §7).

</details>

**Plus a rule-based check: refusal accuracy.** For the 5 unanswerable questions: does the answer contain `"not found in the documents"`? No LLM involved.

### 6.3 RAGAS ([`run_ragas.py`](eval/run_ragas.py))

The [RAGAS library](https://docs.ragas.io/en/stable/) ([paper](https://arxiv.org/abs/2309.15217)) implements the same ideas with its own prompts. We use four of its metrics, through the v0.4 `ragas.metrics.collections` API:

| RAGAS metric | Question it answers | How it's computed | Our closest judge |
|---|---|---|---|
| **Faithfulness** | Is the answer supported by the retrieved chunks? | split answer into claims → check each against the contexts | Groundedness |
| **Answer Relevancy** | Does the answer address the question? | the LLM writes questions the *answer* would answer → cosine similarity of their embeddings to the real question | Answer relevance |
| **Context Precision** (with reference) | Are the useful chunks ranked at the top? | judge each chunk useful/not → rank-weighted precision | *(none: P@K is the label-based cousin)* |
| **Context Recall** | Do the chunks contain everything in the reference? | split reference into claims → check each against the contexts | Completeness *(of the answer, not the chunks)* |

Every metric is explained with mutual-fund examples in **[`docs/ragas.md`](docs/ragas.md)**.

>  **Why build both?** Because an LLM judge is itself a model that can be wrong. Building one by hand shows what's inside the black box, and running two independent judges on the same answers shows how much to trust either one. [Hamel Husain](https://hamel.dev/blog/posts/llm-judge/) and [Eugene Yan](https://eugeneyan.com/writing/llm-evaluators/) both make this argument at length; [Zheng et al.](https://arxiv.org/abs/2306.05685) measured how often LLM judges agree with humans.

---

## 7. The results, and how to read them

All numbers come from **one real run** of F1 → F4 on `golden_set_v1` (judge model: `gpt-4o-mini`). Your numbers will differ slightly, because LLMs aren't deterministic.

<img src="docs/images/evaluation.png" alt="Evaluation dashboard: naive vs pipeline for every metric, and a colour-coded per-question table" width="900">

### 7.1 Retrieval (F2), `python3 -m eval.retrieval_metrics`

```text
                  ----- naive -----    ---- pipeline ----
AVERAGE           0.29 0.94 0.42       0.28 0.94 0.41        (P@5  R@5  F1@5)
```

**Reading it:** a dead heat. Both systems find ~94% of what they need. That's not a pipeline failure: thanks to the fund-name header on every chunk, plain vector search is already good on 10 small factsheets. On this corpus, the pipeline's value lies **after** retrieval: in *what it does with* the chunks. (Context Precision below says the same thing.)

### 7.2 Our judges (F3) vs RAGAS (F4), `python3 -m eval.run_ragas`

```text
Metric                   Naive  Pipeline   Change  | Our judge (naive / pipeline)
Faithfulness              0.94      0.99    +0.05  | Groundedness      1.00 / 0.99
Answer relevancy          0.86      0.83    -0.03  | Answer relevance  1.00 / 0.93
Context precision         0.76      0.77    +0.01  |
Context recall            0.88      0.90    +0.02  | Completeness      0.75 / 0.81
Refusal accuracy           0/5       5/5
```

### 7.3 Seven things these numbers say, if you read them carefully

<details open>
<summary><b>1 · The averages look close. The ambiguous questions are where the gap is.</b></summary>

Completeness, per question, where the two systems differ most:

| Q | Question | Naive | Pipeline |
|---|---|---|---|
| Q11 | expense ratio of the bluechip fund | 0.40 | **1.00** |
| Q12 | NAV of the bluechip fund | 0.33 | **0.83** |
| Q16 | exit load of the bluechip fund | 0.33 | **1.00** |
| Q17 | which is the safest fund | **0.33** | 0.00 |

Ten clear questions where both score ~1.0 dilute the average. **Always slice by question type** (the dashboard's filter does exactly this).

</details>

<details open>
<summary><b>2 · Faithfulness is high for both, because gpt-4o-mini rarely invents facts when the chunks hold them.</b></summary>

Naive RAG's 0.94 isn't bad. Hallucination shows up most when the chunks *don't* contain the answer, which is exactly the unanswerable set, where faithfulness isn't even computed (there's no reference answer). That's why refusal accuracy is a separate metric.

</details>

<details open>
<summary><b>3 · The pipeline scores <i>lower</i> on answer relevancy, and that's the metric's blind spot, not a bug.</b></summary>

On Q11, RAGAS answer relevancy was **0.72** for the pipeline's complete, cited, four-number answer. RAGAS generates questions from the answer and compares them to the user's question; an answer that covers two funds *and asks back* "Which bluechip fund were you referring to?" generates questions that don't match "the bluechip fund" closely. Our own judge was explicitly told that covering every meaning is good, and scored it **1.00**.

**Lesson:** know what a metric actually computes before you optimise for it.

</details>

<details open>
<summary><b>4 · Refusal accuracy 0/5 vs 5/5 overstates the gap.</b></summary>

The check is a string match on `"not found in the documents"`. Only the grounded prompt is told to use that exact phrase. In scenarios 3 and 6, naive RAG **did** decline, in its own words ("does not include any information about…"). A fairer check would be an LLM judge for "did it decline?". It's a good exercise.

</details>

<details open>
<summary><b>5 · Two judges, same answer, different scores.</b></summary>

Q07, *"What is the largest holding of Sahyadri Flexi Cap Fund and its weight?"* Both systems answered **"HDFC Bank Ltd., 7.2% of net assets"**, and both had the `F03:holdings` chunk that says so.

| | RAGAS faithfulness | Our groundedness |
|---|---|---|
| naive | **0.50** | 1.00 |
| pipeline | 1.00 | 1.00 |

Same claim, same evidence, and one judge call scored it 0.5. **A single LLM-judge score on a single answer is noisy.** Trust averages over many questions, and *read* the outliers. `run_ragas.py` prints the three weakest answers for exactly this reason.

</details>

<details open>
<summary><b>6 · Autopsy of a two-stage failure: Q18, "What is the expense ratio of the debt fund?"</b></summary>

```text
golden relevant : F08:nav_expense, F09:nav_expense, F10:nav_expense      (Liquid, Short Duration, Corporate Bond)
expanded queries: Liquid Fund expense ratio · Short Duration Fund TER · Corporate Bond Fund expense ratio · Liquid Fund TER   
reranked top 5  : F06, F10 , F05, F09 , F02                                                                           F08 dropped
answer          : "Not found in the documents. The documents cover the expense ratios of … Corporate Bond Fund … Short Duration Fund."  
```

1. **The expander got it right**: one query per debt fund.
2. **The reranker undid it.** It scores chunks against the *original* vague question ("the debt fund"), which says nothing about *Liquid*, so it let equity funds' chunks (F06, F05, F02) push out `F08:nav_expense`.
3. **The generator over-refused.** Two of the three right chunks were in its top 5, and it named those funds while saying "Not found".

Two fixes to try: rerank each chunk against the query that found it, and loosen rule 3 of the grounded prompt to "answer what you can, say what's missing".

</details>

<details open>
<summary><b>7 · The ambiguity checker: precise, not sensitive.</b></summary>

| | flagged ambiguous | flagged clear |
|---|---|---|
| golden **ambiguous** (10) | **6** | 4 (missed, e.g. Q19 "What is the YTM?") |
| golden **clear** (10) | 0 | **10** |

No false alarms, but 4 misses. Each miss silently downgrades an ambiguous question to a single search. Some survive (Q19, scenario 5); others lose completeness.

</details>

>  **What we'd change next, guided by these numbers:** add factsheet vocabulary to the expansion prompt (Q17) · rerank against the expanded queries (Q18) · let the generator give partial answers (Q18) · judge refusals semantically, not by string (point 4) · add few-shot examples to the ambiguity checker (point 7) · re-run F1–F4 after each change and keep the change only if the numbers say so.

---

## 8. The web app

A FastAPI backend wraps the same graph and the same result files; a React UI makes the pipeline visible. Neither adds any RAG logic.

<table>
<tr>
<td width="50%"><img src="docs/images/ask-refusal.png" alt="Ask page for a non-existent fund: the expander step is skipped, one retriever lane, and a Not found answer"></td>
<td width="50%"><img src="docs/images/funds.png" alt="Funds page: fund cards, a riskometer dial, returns vs benchmark bars, and top holdings"></td>
</tr>
<tr>
<td><b>Ask</b>: the six steps light up live (one server-sent event per node). Here a clear question skips the expander, one retriever lane fills, and the answer is a correct refusal.</td>
<td><b>Funds</b>: facts, a riskometer dial, returns vs benchmark, holdings. The <i>Chunks</i> tab shows the 11 chunks exactly as Chroma stores them; <i>Factsheet PDF</i> shows the source.</td>
</tr>
</table>

**Things to try in the UI:** click a citation chip to jump to its chunk · watch the "▲ 1 from #2" tags to see how the reranker reordered vector search · switch *Context* to "All 15 candidates" to see what the reranker threw away · turn on *Compare with naive RAG* · on *Evaluation*, run F1 → F4 with one button each and watch the logs stream · click any row of the per-question table to read both answers and the judge's notes.

**Deep links**, handy in class: `http://localhost:5173/?q=What%20is%20the%20YTM%3F&naive=1` asks immediately; `?tab=funds` and `?tab=eval` open a page.

<details>
<summary><b>API endpoints</b> (try them at <code>http://localhost:8000/docs</code>)</summary>

| Endpoint | What it does |
|---|---|
| `GET /api/health` | key set? chunks in Chroma? |
| `POST /api/ask` | full graph → answer, chunks, trace (one JSON) |
| `POST /api/ask/stream` | same, streamed as Server-Sent Events, one per node |
| `GET /api/funds` · `/api/funds/{id}` · `/chunks` · `/pdf` | fund facts, its 11 chunks, its PDF |
| `GET /api/eval/{set}/summary` · `/questions` · `/golden` | naive vs pipeline averages, per-question rows, golden set |
| `POST /api/eval/run` · `GET /api/eval/jobs/{id}` | run F1–F4 in the background, stream the log |

</details>

---

## 9. Run it yourself

**Needs:** Python 3.12, Node 18+ (for the UI), an OpenAI API key.

```bash
# 1 · install
git clone https://github.com/SetuAI/RAGAS-and-evals.git && cd RAGAS-and-evals
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then put your OPENAI_API_KEY in .env

# 2 · build the vector store (once; < 1 US cent)
python3 -m src.config           # checks paths and the key
python3 -m src.ingestion.ingest # 10 PDFs → 110 chunks → Chroma

# 3 · ask questions
python3 -m src.run "What is the expense ratio of the bluechip fund?" --naive

# 4 · evaluate (F1 → F4)
python3 -m eval.collect_answers
python3 -m eval.retrieval_metrics
python3 -m eval.custom_judges
python3 -m eval.run_ragas

# 5 · the web app (two terminals)
cd frontend && npm install && cd ..
python3 -m uvicorn backend.main:app --reload --port 8000
cd frontend && npm run dev      # → http://localhost:5173

# tests
pytest -v
```

| Step | Time | Cost (gpt-4o-mini) |
|---|---|---|
| ingest | ~10 s | < $0.01 |
| one question | 5–15 s (first one also downloads the ~1 GB reranker) | ~$0.001 |
| F1 collect (25 q × 2 systems) | ~3 min | ~$0.02 |
| F3 judges · F4 RAGAS | a few minutes each | cents |

Every command, in order, with its expected output and what to do when it fails: **[`file_runner.md`](file_runner.md)**.

---

## 10. Experiments to try

Each one is a small change. Run F1 → F4 before and after, and predict which metric moves *before* you look.

| Change | Where | Expect to move |
|---|---|---|
| Delete the `Fund: … \| Section: …` header line from chunks | `chunker.py` → re-ingest | Recall@5 and Context Precision ↓ (wrong-fund chunks win) |
| Remove the reranker (`deduplicator → generator`) | `build_graph.py` (one edge) | Context Precision ↓, Completeness ↓ on Mid/Small Cap questions |
| Replace `GENERATOR_PROMPT` with `NAIVE_PROMPT` | `prompts.py` | Faithfulness ↓, refusal accuracy → 0/5 |
| Always expand (skip the checker) | `build_graph.py` | Completeness ↑ on missed ambiguous Qs; cost and latency ×4 |
| Rerank against the expanding query, not the question | `reranker.py` | Q18 fixed? Context Recall ↑ on ambiguous |
| Refuse when the top rerank score < 0.2 | `generator.py` | Refusal  stays; does Q17 get worse? |
| Swap `JUDGE_MODEL` to a larger model | `config.py` | Judge agreement (Q07-style noise) ↑ |

---

## 11. Two real bugs we hit (and what they teach)

<details>
<summary><b>"Could not connect to tenant default_tenant": four threads, one database</b></summary>

`python3 -m src.run` crashed on **ambiguous questions only**, and only in a fresh process. Here's why: the four parallel retrievers each called `get_vector_store()` for the first time *simultaneously*. `@lru_cache` remembers a result, but it doesn't make concurrent first calls wait, so four Chroma clients were opened at once and Chroma's Rust bindings failed. It never showed up in the backend or the eval scripts, because something had always opened Chroma first.

**Fix** ([`src/config.py`](src/config.py)): a `threading.Lock` around the cached function. **Lesson:** "it works in the app" isn't "it works": a parallel graph exercises code paths a sequential script never does.

</details>

<details>
<summary><b>"RuntimeError: Event loop is closed": RAGAS and one shared async client</b></summary>

`run_ragas.py` scored exactly one answer and then crashed. RAGAS's `batch_score()` opens and closes a new asyncio event loop **per answer**, while the shared `AsyncOpenAI` client keeps its connections tied to the first loop. **Fix** ([`eval/run_ragas.py`](eval/run_ragas.py)): one persistent event loop for the whole run, plus `abatch_score()`, which also scores the answers concurrently.

</details>

---

## 12. Project map

```
.
├── README.md                 ← you are here
├── file_runner.md            ← every command, in order, with expected output
├── file_understanding.md     ← every folder and file, in two lines
├── project_understanding.md  ← the business scenario and the full flow
├── fund_facts_explained.md   ← how fund_facts.json is structured
├── docs/
│   ├── ragas.md              ← every RAGAS metric explained, with fund examples
│   └── images/               ← screenshots used in this README
├── data/
│   ├── factsheets/           ← F01 … F10 PDFs
│   └── fund_facts.json       ← every correct value
├── src/
│   ├── config.py             ← models, K values, paths, shared clients
│   ├── ingestion/            ← pdf_loader → chunker → ingest
│   ├── graph/
│   │   ├── state.py · prompts.py · build_graph.py
│   │   └── nodes/            ← ambiguity_checker · query_expander · retriever
│   │                            deduplicator · reranker · generator
│   ├── naive_rag.py          ← the baseline
│   └── run.py                ← CLI: answer + trace
├── eval/
│   ├── datasets/golden_set_v1.json
│   ├── collect_answers.py    ← F1
│   ├── retrieval_metrics.py  ← F2
│   ├── custom_judges.py      ← F3
│   └── run_ragas.py          ← F4
├── backend/                  ← FastAPI: routers/ + services/
├── frontend/                 ← React + Vite: pages/ + components/
└── tests/                    ← pytest: chunker, dedup, golden set, ambiguity
```

Not committed (see `.gitignore`): `.env`, `data/chroma_db/`, `eval/results/`, `frontend/node_modules/`.

---

## 13. Further reading

Hand-picked, and each one maps to a part of this repo.

** Evaluating RAG & LLM-as-judge**
- [RAGAS: Automated Evaluation of Retrieval Augmented Generation](https://arxiv.org/abs/2309.15217) (Es et al., 2023): the paper behind the library; faithfulness and answer relevancy are defined here.
- [RAGAS documentation: available metrics](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/): the exact definitions used in `run_ragas.py`.
- [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/) (Hamel Husain): why a golden set and a test loop beat vibes. This repo's §5–§7 in essay form.
- [Creating an LLM-as-a-Judge That Drives Business Results](https://hamel.dev/blog/posts/llm-judge/) (Hamel Husain): how to build and *validate* a judge like the ones in `custom_judges.py`.
- [Evaluating the Effectiveness of LLM-Evaluators](https://eugeneyan.com/writing/llm-evaluators/) (Eugene Yan): a survey of when LLM judges agree with humans, and when they don't (see Q07).
- [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685) (Zheng et al., 2023): the study that measured judge biases (position, verbosity, self-preference).

** Retrieval, chunking & reranking**
- [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic): prepend context to chunks before embedding; our `Fund: … | Section: …` header is the simple version.
- [Rerankers and Two-Stage Retrieval](https://www.pinecone.io/learn/series/rag/rerankers/) (Pinecone): why "retrieve 10, rerank to 5" works.
- [Retrieve & Re-Rank](https://www.sbert.net/examples/applications/retrieve_rerank/README.html) (Sentence-Transformers docs): bi-encoders vs cross-encoders, with code.
- [BAAI/bge-reranker-base](https://huggingface.co/BAAI/bge-reranker-base): the model card of the reranker used here.
- [Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172) (Liu et al., 2023): why *order* matters, and why we put the best chunk first.
- [Query2doc: Query Expansion with Large Language Models](https://arxiv.org/abs/2303.07678) (Wang et al., 2023): the research behind LLM query expansion.

** LangGraph & building LLM systems**
- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview): StateGraph, nodes, edges, reducers.
- [LangGraph map-reduce with `Send`](https://langchain-ai.github.io/langgraph/how-tos/map-reduce/): the fan-out pattern behind the 4 parallel retrievers.
- [Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents) (Anthropic): "workflows vs agents". This pipeline is a deliberate *workflow*: fixed steps, one routing decision.
- [Patterns for Building LLM-based Systems & Products](https://eugeneyan.com/writing/llm-patterns/) (Eugene Yan): evals, RAG, guardrails, and how they fit together.
- [Systematically Improving Your RAG](https://jxnl.co/writing/2024/05/22/systematically-improving-your-rag/) (Jason Liu): segment your questions, measure each segment, fix the worst one first (§7.3, point 1).
- [What We've Learned From A Year of Building with LLMs](https://applied-llms.org/) (Yan, Bischof, Frye, Husain, Liu, Shankar): practical lessons, many of them about evaluation.

** Foundations**
- [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](https://arxiv.org/abs/2005.11401) (Lewis et al., 2020): the paper that named RAG.
- [OpenAI embeddings guide](https://platform.openai.com/docs/guides/embeddings) · [Chroma docs](https://docs.trychroma.com/)

---

## 14. Glossary

<details>
<summary><b>Click for 20 terms, in plain words</b></summary>

| Term | Meaning here |
|---|---|
| **RAG** | Retrieval-Augmented Generation: find relevant text first, then let the LLM answer from it |
| **Chunk** | One section of one factsheet (110 in total), the unit that gets searched |
| **Embedding** | A list of 1,536 numbers that captures a text's meaning; similar meanings → nearby numbers |
| **Vector distance** | How far apart two embeddings are; Chroma's default here is squared L2 (0 = identical) |
| **Top-K** | The K closest chunks returned by a search (K = 10 here) |
| **Cross-encoder / reranker** | A model that reads question + chunk *together* and outputs one relevance score (0–1 here) |
| **Ambiguous question** | One with several readings that need different facts ("the bluechip fund") |
| **Query expansion** | Rewriting one question as several searches, one per meaning |
| **`Send()`** | LangGraph's way to run one node many times in parallel, each with its own input |
| **Reducer** | A rule for merging parallel writes to one state key (`operator.add` = join lists) |
| **Grounded answer** | One where every fact comes from the given chunks, with a citation |
| **Hallucination** | A fact in the answer that no chunk supports |
| **Golden set** | Hand-checked questions with correct answers and relevant chunk labels |
| **Precision@K / Recall@K** | Share of the K chunks that are relevant / share of relevant chunks found in the K |
| **LLM-as-judge** | Using an LLM to grade another LLM's output against a rubric |
| **Faithfulness / Groundedness** | Share of the answer's claims supported by the retrieved chunks |
| **Completeness** | Share of the reference answer's facts present in the generated answer |
| **Answer relevancy** | Whether the answer addresses the question (RAGAS: via generated questions + embeddings) |
| **Context precision / recall** | Are useful chunks ranked first? / Do the chunks cover the reference? |
| **Refusal accuracy** | For unanswerable questions: did the system say "Not found" instead of guessing? |

</details>

---

<div align="center">

**All 10 funds, their numbers, and their factsheets are fictional and exist only for teaching.**
<br>Nothing in this repository is investment advice.

</div>
