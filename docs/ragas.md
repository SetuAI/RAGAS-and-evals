
# RAGAS — How to Measure the Quality of a RAG System

- This file is using ASD-STE100 method for explanation.

> **Writing rules used in this file.** This file uses the rules of ASD-STE100 (Simplified Technical English).
> Sentences are short. Each sentence gives one idea. The file uses the active voice and the present tense.
> Technical names (for example, "chunk", "embedding", "LLM") are given an explanation when they first occur.

---

## 1. What this file tells you

This file tells you:

1. What problem a RAG system can have.
2. What RAGAS is.
3. Why we use RAGAS.
4. Which data RAGAS needs.
5. How RAGAS calculates a score.
6. What each RAGAS metric measures, with a mutual fund example.
7. How the session terms (groundedness, completeness, answer relevance, Precision@K) connect to RAGAS.
8. What RAGAS cannot do.

---

## 2. First, the words you must know

| Word                         | Meaning                                                                                                                                               |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| **RAG**                | Retrieval-Augmented Generation. The system finds text in your documents. Then it gives that text to an LLM. The LLM writes the answer from that text. |
| **LLM**                | Large Language Model. A model that reads text and writes text. GPT-4o is an LLM.                                                                      |
| **Chunk**              | A small part of a document. We cut each document into chunks before we store it.                                                                      |
| **Retrieval**          | The step that finds the chunks that are related to the question.                                                                                      |
| **Retrieved contexts** | The chunks that the retrieval step returns. The LLM reads only these chunks.                                                                          |
| **Response**           | The answer that the RAG system writes.                                                                                                                |
| **Reference**          | The correct answer. A person writes it before the test. It is also called the "ground truth".                                                         |
| **Claim**              | One fact in a sentence. "The expense ratio is 0.62% and the exit load is 1%" has two claims.                                                          |
| **Metric**             | A rule that gives a number. The number tells you how good one part of the system is.                                                                  |
| **Score**              | The number that a metric gives. In RAGAS, most scores are between 0 and 1. A higher score is better (one exception is shown in Section 7.6).          |
| **Embedding**          | A list of numbers that shows the meaning of a text. Two texts with a similar meaning have similar lists of numbers.                                   |
| **Hallucination**      | A fact in the response that does not come from the documents. The LLM made the fact.                                                                  |

---

## 3. The problem: a RAG system can fail in two places

A RAG system does two jobs. Each job can fail.

**The flow of a RAG system:**

```
Question
   │
   ▼
[ 1. Retrieval ] ── finds chunks ──► Retrieved contexts
   │
   ▼
[ 2. Generation ] ── LLM reads the chunks ──► Response
```

**Failure in Step 1 (retrieval):**

- The retrieval step does not find the correct chunk.
- Or, it finds the correct chunk, but it puts the chunk at the bottom of the list.
- Or, it returns many chunks that are not related to the question.

**Failure in Step 2 (generation):**

- The LLM adds a fact that is not in the chunks. This is a hallucination.
- The LLM gives an answer to a different question.
- The LLM gives only a part of the answer.

**Example of a failure (mutual fund):**

- Question: "What is the expense ratio of the Sahyadri Flexi Cap Fund, Direct Plan?"
- The document says: Direct Plan = 0.62%. Regular Plan = 1.78%.
- The system says: "The expense ratio is 1.78%."
- The answer is wrong. But where did the system fail?
  - Did retrieval return only the Regular Plan chunk? Then **Step 1** failed.
  - Did retrieval return the correct chunk, and the LLM read the wrong line? Then **Step 2** failed.

You must know **where** the failure occurs. Then you can repair the correct step. RAGAS helps you find this.

---

## 4. What is RAGAS?

**RAGAS** means **R**etrieval **A**ugmented **G**eneration **As**sessment.

RAGAS is an open-source Python library. It gives a set of metrics for RAG systems.

- Some metrics measure **Step 1 (retrieval)**.
- Some metrics measure **Step 2 (generation)**.

RAGAS uses an LLM to examine the output of your RAG system. This LLM is the **judge**. This method has the name **"LLM-as-judge"**.

The judge LLM is not the same job as the LLM in your RAG system:

- The RAG LLM **writes** the answer.
- The judge LLM **examines** the answer and gives a score.

---

## 5. Why do we use RAGAS?

### 5.1 Without RAGAS

Without RAGAS, a person reads each answer and decides "good" or "bad".

This method has problems:

1. It is slow. 50 questions can take one full day.
2. Two persons can give different decisions for the same answer.
3. "Good" and "bad" are not numbers. You cannot compare two versions of the system.
4. The person sees only the final answer. The person does not see which step failed.

### 5.2 With RAGAS

With RAGAS:

1. The judge LLM examines 50 questions in a few minutes.
2. The same rule is used for each question.
3. You get numbers. For example: faithfulness = 0.71.
4. You get one number for retrieval and one number for generation. Thus you know which step failed.
5. You can do the test again after each change. You compare the old numbers and the new numbers.

### 5.3 How the team uses RAGAS

```
Make a change in the RAG system (for example, a new chunk size)
   │
   ▼
Run RAGAS on the same 50 test questions
   │
   ▼
Compare the new scores with the old scores
   │
   ├── Scores increased  ──► Keep the change
   │
   └── Scores decreased ──► Remove the change, or repair it
```

This is **regression testing**. We do it in Session 5.3.

---

## 6. The data that RAGAS needs

For each test question, RAGAS needs a set of data. This set is a **sample**.

| Field name in RAGAS    | What it contains                           | Who gives it                             |
| ---------------------- | ------------------------------------------ | ---------------------------------------- |
| `user_input`         | The question                               | You (in the test set)                    |
| `retrieved_contexts` | The list of chunks that retrieval returned | Your RAG system                          |
| `response`           | The answer that your RAG system wrote      | Your RAG system                          |
| `reference`          | The correct answer                         | You (a person writes it before the test) |

**Example of one sample:**

```json
{
  "user_input": "What is the exit load of the Sahyadri Flexi Cap Fund?",
  "retrieved_contexts": [
    "Exit Load: 1% if redeemed within 365 days from the date of allotment. Nil after 365 days.",
    "Minimum SIP amount: Rs 500 per month."
  ],
  "response": "The exit load is 1% if you redeem within 365 days. After 365 days, there is no exit load.",
  "reference": "1% if redeemed within 365 days of allotment; nil after 365 days."
}
```

**Important:** Some metrics need the `reference`. Some metrics do not need it. Section 9 gives a table.

A set of many samples is a **test set** (also called a **golden test set**). In Session 5.3 we make a test set with 50 samples.

---

## 7. The RAGAS metrics

Each metric in this section has the same parts:

- **What it measures**
- **Which data it uses**
- **How RAGAS calculates it** (step by step)
- **Example** (mutual fund)
- **What a low score tells you**

---

### 7.1 Faithfulness — "Does the answer come only from the chunks?"

**Step that it measures:** Step 2 (generation).

**What it measures:**
Faithfulness tells you if each fact in the response is in the retrieved chunks. A low score means that the LLM added facts. These facts are hallucinations.

**Data it uses:** `user_input`, `response`, `retrieved_contexts`. It does **not** use the `reference`.

**How RAGAS calculates it:**

1. The judge LLM divides the response into claims.
2. For each claim, the judge LLM reads the retrieved chunks.
3. The judge LLM decides: "Is this claim in the chunks? Yes or no?"
4. RAGAS uses this formula:

```
                 Number of claims that the chunks support
Faithfulness = ───────────────────────────────────────────
                      Total number of claims
```

**Example:**

- Question: "Give me the key details of the Sahyadri Flexi Cap Fund."
- Retrieved chunks contain: fund manager = R. Kulkarni, expense ratio (Direct) = 0.62%, benchmark = Nifty 500 TRI.
- Response: "The fund manager is R. Kulkarni. The Direct Plan expense ratio is 0.62%. The benchmark is Nifty 500 TRI. The fund gave 18% return last year."

| Claim                              | In the chunks? |
| ---------------------------------- | -------------- |
| Fund manager is R. Kulkarni        | Yes            |
| Direct Plan expense ratio is 0.62% | Yes            |
| Benchmark is Nifty 500 TRI         | Yes            |
| The fund gave 18% return last year | **No**   |

Faithfulness = 3 ÷ 4 = **0.75**

The "18% return" is not in the chunks. The LLM made this fact. It can be correct in the real world, but the system cannot prove it. For a mutual fund company, this is dangerous.

**What a low score tells you:**

- The LLM adds facts from its own training data.
- Repair: Change the prompt. Tell the LLM to use only the chunks. Tell the LLM to give a chunk ID for each fact. Tell the LLM to say "Not found in the documents" when the chunks do not have the answer.

> **Faithfulness does not check if the answer is correct.** It checks only if the answer agrees with the chunks. If the chunks are wrong, the answer can be wrong and faithfulness can still be 1.0.

---

### 7.2 Response Relevancy (Answer Relevancy) — "Does the answer reply to the question?"

**Step that it measures:** Step 2 (generation).

**What it measures:**
Response relevancy tells you if the response gives an answer to the question that the user asked. It does not check if the facts are correct. It checks only if the response is on the topic of the question.

A response gets a low score when:

- It gives an answer to a different question.
- It contains much text that is not necessary.
- It does not give an answer (for example, "I am not sure").

**Data it uses:** `user_input`, `response`. It does **not** use the `reference`.

**How RAGAS calculates it:**

1. The judge LLM reads only the response.
2. The judge LLM writes some questions (by default, 3) that this response can be an answer to.
3. RAGAS changes the original question into an embedding.
4. RAGAS changes each new question into an embedding.
5. RAGAS calculates the similarity between the original question and each new question. This is **cosine similarity**. It is a number between 0 and 1. A number near 1 means "same meaning".
6. RAGAS calculates the average of these numbers.

**Why this method works:**
If the response is a good answer to the question, then the questions that the judge writes from the response are similar to the original question.

**Example:**

- Original question: "What is the minimum SIP amount for the Sahyadri Liquid Fund?"
- **Response A:** "The minimum SIP amount is Rs 1,000 per month."
  - The judge writes: "What is the minimum SIP amount of the fund?", "How much must I invest each month in an SIP?", "What is the lowest monthly SIP?"
  - These questions are similar to the original question. Score is approximately **0.95**.
- **Response B:** "The Sahyadri Liquid Fund invests in short-term debt. Its benchmark is CRISIL Liquid Debt Index."
  - The judge writes: "What does the fund invest in?", "What is the benchmark of the fund?"
  - These questions are not similar to the original question. Score is approximately **0.40**.

**What a low score tells you:**

- The LLM does not focus on the question.
- Or, the retrieved chunks did not have the answer, and the LLM wrote about other things.
- Repair: Improve the prompt. Tell the LLM to give a direct answer first.

---

### 7.3 Context Precision — "Are the correct chunks at the top of the list?"

**Step that it measures:** Step 1 (retrieval).

**What it measures:**
Context precision tells you two things:

1. How many of the retrieved chunks are related to the question.
2. If the related chunks are at the **top** of the list.

The position is important. The LLM pays more attention to the first chunks. Also, if you send only the top 3 chunks to the LLM, a correct chunk at position 8 is lost.

**Data it uses:** `user_input`, `retrieved_contexts`, and the `reference` (one version of this metric does not need the reference; it uses the response).

**How RAGAS calculates it:**

1. For each chunk, the judge LLM decides: "Is this chunk useful to get the reference answer? Yes (1) or no (0)?"
2. At each position k, RAGAS calculates **Precision@k**:

```
                Number of useful chunks in the top k positions
Precision@k = ─────────────────────────────────────────────────
                                  k
```

3. RAGAS adds the Precision@k values **only at the positions where the chunk is useful**.
4. RAGAS divides this total by the number of useful chunks.

```
                     Sum of (Precision@k at each useful position)
Context Precision = ────────────────────────────────────────────────
                        Total number of useful chunks in the list
```

**Example:**

- Question: "What is the exit load of the Sahyadri Mid Cap Fund?"
- Retrieval returns 5 chunks:

| Position (k) | Chunk content                                 | Useful?       | Precision@k   |
| ------------ | --------------------------------------------- | ------------- | ------------- |
| 1            | Mid Cap Fund — Exit load: 1% within 1 year   | **Yes** | 1 ÷ 1 = 1.00 |
| 2            | Small Cap Fund — Exit load: 1% within 1 year | No            | (not used)    |
| 3            | Mid Cap Fund — Load structure details in SID | **Yes** | 2 ÷ 3 = 0.67 |
| 4            | Mid Cap Fund — Top 10 holdings               | No            | (not used)    |
| 5            | Liquid Fund — Graded exit load table         | No            | (not used)    |

Context Precision = (1.00 + 0.67) ÷ 2 = **0.83**

**Compare: the same chunks in a bad order:**

| Position (k) | Useful?       | Precision@k   |
| ------------ | ------------- | ------------- |
| 1            | No            | —            |
| 2            | No            | —            |
| 3            | No            | —            |
| 4            | **Yes** | 1 ÷ 4 = 0.25 |
| 5            | **Yes** | 2 ÷ 5 = 0.40 |

Context Precision = (0.25 + 0.40) ÷ 2 = **0.33**

The two lists contain the same useful chunks. But the second list puts them at the bottom. Thus the score is lower.

**What a low score tells you:**

- Retrieval returns many chunks that are not related.
- Or, the useful chunks are at the bottom of the list.
- Repair: Add a **re-ranker**. A re-ranker reads the question and each chunk again, and puts the most related chunks at the top. We add a re-ranker in our project.

---

### 7.4 Context Recall — "Did retrieval find all the necessary information?"

**Step that it measures:** Step 1 (retrieval).

**What it measures:**
Context recall tells you if the retrieved chunks contain **all** the facts that are necessary for the correct answer. A low score means that retrieval did not find some of the facts.

This is the **completeness** of retrieval.

**Data it uses:** `user_input`, `retrieved_contexts`, `reference`. The `reference` is **necessary**.

**How RAGAS calculates it:**

1. The judge LLM divides the **reference** (the correct answer) into claims.
2. For each claim, the judge LLM reads the retrieved chunks.
3. The judge LLM decides: "Can I find this claim in the chunks? Yes or no?"
4. RAGAS uses this formula:

```
                  Number of reference claims found in the chunks
Context Recall = ───────────────────────────────────────────────────
                       Total number of claims in the reference
```

**Example:**

- Question: "Compare the expense ratios of the Direct and Regular plans of the Sahyadri Large Cap Fund, and give the exit load."
- Reference (correct answer): "Direct Plan expense ratio is 0.55%. Regular Plan expense ratio is 1.65%. Exit load is 1% within 365 days. There is no exit load after 365 days."

| Reference claim                     | Found in the retrieved chunks? |
| ----------------------------------- | ------------------------------ |
| Direct Plan expense ratio is 0.55%  | Yes                            |
| Regular Plan expense ratio is 1.65% | **No**                   |
| Exit load is 1% within 365 days     | Yes                            |
| No exit load after 365 days         | Yes                            |

Context Recall = 3 ÷ 4 = **0.75**

The chunk with the Regular Plan expense ratio is missing. The LLM cannot give a complete answer.

**What a low score tells you:**

- Retrieval did not find all the necessary chunks.
- Repair: Retrieve more chunks (increase K). Use **query expansion**: write the question in different ways and retrieve for each version. We use query expansion in our project.

**Context precision and context recall together:**

|                                     | Context recall is high                                  | Context recall is low                                  |
| ----------------------------------- | ------------------------------------------------------- | ------------------------------------------------------ |
| **Context precision is high** | Good. All facts found, at the top.                      | Correct chunks at the top, but some facts are missing. |
| **Context precision is low**  | All facts found, but with much noise, or at the bottom. | Bad. Retrieval does not work.                          |

---

### 7.5 Factual Correctness — "Is the answer the same as the correct answer?"

**Step that it measures:** Step 2 (generation), and the full system.

**What it measures:**
Factual correctness compares the facts in the response with the facts in the reference. Faithfulness compares the response with the **chunks**. Factual correctness compares the response with the **correct answer**.

**Data it uses:** `response`, `reference`.

**How RAGAS calculates it:**

1. The judge LLM divides the response into claims.
2. The judge LLM divides the reference into claims.
3. The judge LLM puts each claim into one of three groups:

| Group                         | Meaning                                                                                  |
| ----------------------------- | ---------------------------------------------------------------------------------------- |
| **TP** (True Positive)  | The claim is in the response **and** in the reference.                             |
| **FP** (False Positive) | The claim is in the response, but **not** in the reference. (Extra or wrong fact.) |
| **FN** (False Negative) | The claim is in the reference, but **not** in the response. (Missing fact.)        |

4. RAGAS calculates one of these numbers. You select which one:

```
Precision = TP ÷ (TP + FP)     → "How many facts in the answer are correct?"
Recall    = TP ÷ (TP + FN)     → "How many correct facts did the answer include?"
F1        = 2 × Precision × Recall ÷ (Precision + Recall)   → a balance of the two
```

**Example:**

- Reference: "Direct Plan expense ratio is 0.55%. Regular Plan expense ratio is 1.65%. Exit load is 1% within 365 days."
- Response: "Direct Plan expense ratio is 0.55%. Exit load is 1% within 365 days. Minimum SIP is Rs 100."

| Group | Claims                     | Count |
| ----- | -------------------------- | ----- |
| TP    | 0.55% Direct; 1% exit load | 2     |
| FP    | Minimum SIP is Rs 100      | 1     |
| FN    | 1.65% Regular              | 1     |

- Precision = 2 ÷ 3 = 0.67
- Recall = 2 ÷ 3 = 0.67
- F1 = 2 × 0.67 × 0.67 ÷ (0.67 + 0.67) = **0.67**

**Recall mode** is the **completeness** of the answer: "Did the answer give all the necessary facts?"

---

### 7.6 Noise Sensitivity — "Do unrelated chunks cause wrong answers?"

**Step that it measures:** Step 2 (generation), when retrieval gives unrelated chunks.

**What it measures:**
Noise sensitivity tells you how frequently the response contains **wrong** claims. The test also finds which chunks caused them.

> **For this metric, a lower score is better.** 0 means "no wrong claims".

**Data it uses:** `user_input`, `response`, `reference`, `retrieved_contexts`.

**How RAGAS calculates it (simple version):**

1. The judge LLM divides the response into claims.
2. For each claim, the judge LLM compares it with the reference. Is the claim correct or wrong?
3. For each wrong claim, the judge LLM examines if an unrelated chunk caused it.
4. Score = number of wrong claims ÷ total number of claims.

**Example:**

- Question: "What is the exit load of the Sahyadri Mid Cap Fund?"
- Retrieval also returned the **Small Cap Fund** chunk: "Exit load: 2% within 18 months."
- Response: "The exit load is 2% within 18 months."
- The claim is wrong. The Small Cap chunk caused it. Noise sensitivity is high (bad).

**What a high score tells you:**

- The LLM gets confused by chunks of other funds.
- Repair: Add a re-ranker to remove unrelated chunks. Add metadata filters (for example, filter by fund name).

---

### 7.7 Other metrics in RAGAS (short list)

RAGAS has more metrics. You do not need them in this session. Know that they exist:

| Metric                            | What it measures                                                                                     |
| --------------------------------- | ---------------------------------------------------------------------------------------------------- |
| **Context Entity Recall**   | Are the important names and numbers of the reference (fund names, percentages, dates) in the chunks? |
| **Context Relevance**       | Are the retrieved chunks related to the question? (No reference necessary.)                          |
| **Response Groundedness**   | Is the response supported by the chunks? (Similar to faithfulness, with a different judge method.)   |
| **Semantic Similarity**     | Does the response have the same meaning as the reference? (Uses embeddings, not claims.)             |
| **Answer Correctness**      | A mix of factual correctness and semantic similarity.                                                |
| **Multimodal Faithfulness** | Faithfulness when the chunks include images (charts, tables). We use this in Session 5.3.            |

---

## 8. How the session terms connect to RAGAS

The session plan uses some terms. This table shows the related RAGAS metric for each term.

| Session term               | Question it asks                                     | RAGAS metric                                                                                       |
| -------------------------- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| **Groundedness**     | Is each fact in the answer supported by the chunks?  | **Faithfulness** (or Response Groundedness)                                                  |
| **Completeness**     | Does the answer contain all the necessary facts?     | Retrieval side: **Context Recall**. Answer side: **Factual Correctness (recall mode)** |
| **Answer relevance** | Does the answer reply to the question?               | **Response Relevancy**                                                                       |
| **Precision@K**      | Of the top K chunks, how many are useful?            | Part of **Context Precision**                                                                |
| **Recall@K**         | Of all the useful chunks, how many are in the top K? | Similar to **Context Recall**                                                                |
| **F1@K**             | A balance of Precision@K and Recall@K                | Not a RAGAS metric. We calculate it in Python.                                                     |

### 8.1 Precision@K, Recall@K, F1@K (no LLM necessary)

These three metrics are older than RAGAS. They do not use an LLM. You need a list of the correct chunk IDs for each question.

**Example:** For one question, the correct chunks are C4, C9, and C12. Retrieval returns the top 5: C4, C7, C9, C2, C15.

```
Useful chunks in the top 5 = C4, C9 → 2

Precision@5 = 2 ÷ 5 = 0.40     (2 of the 5 retrieved chunks are useful)
Recall@5    = 2 ÷ 3 = 0.67     (2 of the 3 correct chunks were found)
F1@5        = 2 × 0.40 × 0.67 ÷ (0.40 + 0.67) = 0.50
```

**Difference from RAGAS Context Precision:**

- Precision@K does not look at the order of the chunks. C4 at position 1 or position 5 gives the same Precision@5.
- RAGAS Context Precision gives a higher score when useful chunks are at the top.

---

## 9. Which metric needs which data

| Metric              | `user_input` | `retrieved_contexts` | `response` | `reference` | Measures                |
| ------------------- | :------------: | :--------------------: | :----------: | :-----------: | ----------------------- |
| Faithfulness        |       ✔       |           ✔           |      ✔      |      —      | Generation              |
| Response Relevancy  |       ✔       |           —           |      ✔      |      —      | Generation              |
| Context Precision   |       ✔       |           ✔           |      —      |      ✔      | Retrieval               |
| Context Recall      |       ✔       |           ✔           |      —      |      ✔      | Retrieval               |
| Factual Correctness |       —       |           —           |      ✔      |      ✔      | Full system             |
| Noise Sensitivity   |       ✔       |           ✔           |      ✔      |      ✔      | Generation (with noise) |

**Important:** Faithfulness and response relevancy do not need a reference. You can use them on live user questions in production. The other metrics need a reference. You use them on a golden test set.

---

## 10. How to run RAGAS (short code)

> RAGAS changes its code between versions. Pin the version in `requirements.txt`. This example uses the `evaluate()` function of RAGAS 0.2 / 0.3.

```python
# Import the evaluate function and the dataset class from RAGAS
from ragas import evaluate, EvaluationDataset

# Import the four metrics that we use in this session
from ragas.metrics import (
    Faithfulness,                      # Generation: are the facts in the chunks?
    ResponseRelevancy,                 # Generation: does the answer reply to the question?
    LLMContextPrecisionWithReference,  # Retrieval: are the useful chunks at the top?
    LLMContextRecall,                  # Retrieval: did we find all the necessary facts?
)

# Import the wrappers that let RAGAS use LangChain models as the judge
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import LangchainEmbeddingsWrapper
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

# Make the judge LLM (it examines the answers)
judge_llm = LangchainLLMWrapper(ChatOpenAI(model="gpt-4o-mini", temperature=0))

# Make the embedding model (ResponseRelevancy needs it to compare questions)
judge_emb = LangchainEmbeddingsWrapper(OpenAIEmbeddings(model="text-embedding-3-small"))

# One sample: the question, the chunks, the RAG answer, the correct answer
samples = [
    {
        "user_input": "What is the exit load of the Sahyadri Flexi Cap Fund?",
        "retrieved_contexts": [
            "Exit Load: 1% if redeemed within 365 days from the date of allotment. Nil after 365 days."
        ],
        "response": "The exit load is 1% if you redeem within 365 days. After that, it is nil.",
        "reference": "1% if redeemed within 365 days of allotment; nil after 365 days.",
    }
]

# Change the list of dictionaries into a RAGAS dataset
dataset = EvaluationDataset.from_list(samples)

# Run all four metrics on the dataset
result = evaluate(
    dataset=dataset,
    metrics=[
        Faithfulness(),
        ResponseRelevancy(),
        LLMContextPrecisionWithReference(),
        LLMContextRecall(),
    ],
    llm=judge_llm,
    embeddings=judge_emb,
)

# Show the average score of each metric
print(result)

# Show the score of each metric for each question, as a table
print(result.to_pandas())
```

---

## 11. What RAGAS cannot do

RAGAS is useful, but it has limits. Know these limits:

1. **The judge LLM can make mistakes.** The score is an estimate, not a fact. Always read some answers yourself.
2. **The score can change a little each time.** The judge LLM does not always give the same output. Use `temperature=0` and run the test more than one time.
3. **It costs money.** Each metric sends many calls to the judge LLM. 50 questions × 4 metrics can be 1,000+ API calls.
4. **The reference must be correct.** If the person writes a wrong reference, context recall and factual correctness give wrong scores.
5. **Faithfulness does not mean correct.** If a chunk contains old data (for example, last month's NAV), a faithful answer is still old.
6. **Numbers are difficult for the judge.** "0.62%" and "62 basis points" have the same meaning. The judge LLM can decide that they are different. Write the reference in the same format as the documents.

---

## 12. Summary

| Question you ask                                  | Metric              | Step        | Better score    |
| ------------------------------------------------- | ------------------- | ----------- | --------------- |
| Did the LLM add facts that are not in the chunks? | Faithfulness        | Generation  | Higher          |
| Does the answer reply to the question?            | Response Relevancy  | Generation  | Higher          |
| Are the useful chunks at the top of the list?     | Context Precision   | Retrieval   | Higher          |
| Did retrieval find all the necessary facts?       | Context Recall      | Retrieval   | Higher          |
| Is the answer the same as the correct answer?     | Factual Correctness | Full system | Higher          |
| Do unrelated chunks cause wrong answers?          | Noise Sensitivity   | Generation  | **Lower** |

**How each part of our project changes the scores:**

```
Query expansion  ──► finds more correct chunks       ──► Context Recall increases
Re-ranker        ──► puts correct chunks at the top  ──► Context Precision increases
                                                      ──► Noise Sensitivity decreases
Grounded prompt  ──► LLM uses only the chunks        ──► Faithfulness increases
Direct-answer    ──► LLM replies to the question     ──► Response Relevancy increases
prompt
```
