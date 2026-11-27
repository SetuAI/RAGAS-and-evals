"""
================================================================================
src/graph/prompts.py  -  EVERY PROMPT THE PIPELINE SENDS TO THE LLM
================================================================================

PURPOSE
-------
This file keeps all prompt text in ONE place:
    AMBIGUITY_PROMPT   used by src/graph/nodes/ambiguity_checker.py
    EXPANSION_PROMPT   used by src/graph/nodes/query_expander.py
    GENERATOR_PROMPT   used by src/graph/nodes/generator.py   (the grounded answer)
    NAIVE_PROMPT       used by src/naive_rag.py               (the "before" version)

WHAT PROBLEM DOES IT SOLVE
--------------------------
Prompts change far more often than code. When a student wants to test
"What if the generator may use its own knowledge?", they change ONE text here
and run the evaluation again. They never touch a node's logic.

It also puts the grounded prompt and the naive prompt side by side, so the
class can see exactly WHICH rules raise faithfulness:

    NAIVE_PROMPT      "Use the context to help answer."
                      → the model may add facts from its own memory
    GENERATOR_PROMPT  "Use ONLY the chunks. Cite every fact. Say 'Not found' if missing."
                      → the model must stay inside the chunks

HOW A PROMPT IS FILLED IN
-------------------------
Each prompt has BLANKS written in curly brackets, like {question}.
The node fills them with .format():
    AMBIGUITY_PROMPT.format(fund_catalogue="...", question="What is ...?")
Every {name} is replaced by the value given for that name.

WHERE IT FITS
-------------
    src/graph/prompts.py   ← THIS FILE
          │
          ├──► ambiguity_checker.py   (AMBIGUITY_PROMPT)
          ├──► query_expander.py      (EXPANSION_PROMPT)
          ├──► generator.py           (GENERATOR_PROMPT)
          └──► src/naive_rag.py       (NAIVE_PROMPT)

WHAT IT NEEDS IN .env
---------------------
    Nothing. This file only holds text.

HOW TO RUN (from the project folder)
------------------------------------
    Not run on its own. Each node imports the prompt it needs:
        from src.graph.prompts import AMBIGUITY_PROMPT

EXPECTED OUTPUT
---------------
    None.
================================================================================
"""


# ==============================================================================
# SECTION 1 - THE AMBIGUITY CHECK
# ==============================================================================

AMBIGUITY_PROMPT = """You check questions sent to the support assistant of Sahyadri Mutual Fund.

Sahyadri has exactly these 10 schemes:
{fund_catalogue}

Decide if the question is AMBIGUOUS. A question is ambiguous ONLY if it can be read
in more than one way AND those readings would lead to different answers:
1. The fund name used matches MORE THAN ONE scheme above (for example "bluechip fund").
2. The question asks a fund-specific fact but names NO fund at all.
3. It asks for NAV or expense ratio but does not say Direct Plan or Regular Plan.
4. It asks how a fund "performed" or its "returns" without a time period.
5. It uses a vague judgement word such as "best", "good" or "safe".

A question is NOT ambiguous when:
- It names exactly one scheme and asks a fact that has one answer (for example exit load, fund manager, benchmark).
- It names a fund that is not in the list above. Mark it NOT ambiguous; the answer step will say it was not found.

Question: {question}"""
# The instructions for the ambiguity checker.
# The triple quotes """ ... """ let one text run across many lines.
#
# Let's read what it tells the model:
#   1. Here is the full list of 10 funds. Without it, the model can't know
#      that "bluechip" matches TWO funds.
#   2. "Ambiguous" means: more than one reading, AND the readings give
#      DIFFERENT answers. Then 5 concrete cases of that.
#   3. Two cases that are NOT ambiguous, to stop the model from expanding
#      everything. The second one matters most: a fund that doesn't exist
#      ("Sahyadri Gold Fund") must NOT be expanded. The generator should
#      simply say it wasn't found.
#
# The blanks:
#   {fund_catalogue}   the 10 fund names, one per line
#   {question}         the user's question


# ==============================================================================
# SECTION 2 - THE QUERY EXPANSION
# ==============================================================================

EXPANSION_PROMPT = """The question below is ambiguous. Rewrite it as exactly {num_queries} search queries.

Sahyadri's schemes:
{fund_catalogue}

Why it is ambiguous: {reason}

Rules:
- Each query covers ONE possible meaning of the question.
- Always write the FULL scheme name (for example "Sahyadri Bluechip Index Fund", not "bluechip").
- Write the plan name ("Direct Plan" or "Regular Plan") when the meaning depends on it.
- If there are fewer than {num_queries} meanings, use the remaining slots to reword the
  same meanings with different words (for example "expense ratio" → "total expense ratio TER").
- Keep each query short, like a search phrase."""
# The instructions for the query expander.
#
# Let's read what it tells the model:
#   1. Make exactly {num_queries} (4) queries.
#   2. One meaning per query. That's the whole point: each meaning gets its
#      own search, so no meaning is missed.
#   3. Use FULL fund names and plan names. Search works better with the exact
#      words the factsheets use.
#   4. If there are fewer than 4 meanings, reword them. So we always get 4.
#
# The blanks:
#   {num_queries}      4 (from config.NUM_EXPANDED_QUERIES)
#   {fund_catalogue}   the 10 fund names
#   {reason}           why the checker said it's ambiguous. This tells the
#                      model WHICH meanings to split.

EXPANSION_PROMPT += "\n\nQuestion: {question}"
# Add the question at the end.
#   +=   "add this to the end of the text that's already there"
# The blank {question} is filled in by query_expander.py.


# ==============================================================================
# SECTION 3 - THE GROUNDED ANSWER (OUR PIPELINE)
# ==============================================================================

GENERATOR_PROMPT = """You are the support assistant of Sahyadri Mutual Fund.
Answer the question using ONLY the factsheet chunks below.

Rules:
1. Use only facts written in the chunks. Do not use your own knowledge, even if you think you know the answer.
2. After every fact, write the chunk ID it came from in square brackets, for example [F05_load_structure].
3. If the chunks do not contain the answer, reply exactly: "Not found in the documents." and then say in one line what the documents do cover.
4. If the question was ambiguous (see note), answer EACH possible meaning separately, then ask the user which one they meant.
5. Copy numbers exactly as written in the chunks (keep %, Rs, days, months).
6. Be short and direct. Start with the answer, not with an introduction.

Ambiguity note: {ambiguity_note}

Question: {question}

Factsheet chunks:
{chunks}"""
# The instructions for the final answer. This is the prompt that REDUCES
# HALLUCINATIONS.
#
# Let's read the 6 rules:
#   1. ONLY the chunks. Even if the model "knows" a typical exit load, it must
#      not use it. A typical value is not THIS fund's value.
#   2. A chunk ID after every fact. So anyone (and RAGAS) can check each fact
#      against its chunk.
#   3. A fixed reply when the answer is missing: "Not found in the documents."
#      A fixed phrase means our evaluation can count refusals reliably.
#   4. For ambiguous questions: answer every meaning, then ask which one.
#   5. Copy numbers exactly. "0.0070%" must not become "0.007%" or "0.01%".
#   6. Answer first, no introduction.
#
# The blanks:
#   {ambiguity_note}   "The question is clear." or "The question is ambiguous: <reason>"
#   {question}         the user's question
#   {chunks}           the top 5 chunks, each starting with its [chunk_id]


# ==============================================================================
# SECTION 4 - THE NAIVE ANSWER (THE "BEFORE" VERSION)
# ==============================================================================

NAIVE_PROMPT = """Use the context below to help answer the question.

Context:
{chunks}

Question: {question}"""
# The loose prompt used by src/naive_rag.py.
# The blanks:
#   {chunks}     the top 5 chunks, as plain text (no chunk IDs)
#   {question}   the user's question

# Here, we can notice: NAIVE_PROMPT has no "only", no citations and no
# "Not found" rule. Ask it about "Sahyadri Gold Fund" (which doesn't exist),
# and it may make up a NAV. Ask the grounded pipeline the same question, and
# it must reply "Not found in the documents." RAGAS faithfulness and our
# refusal check turn that difference into numbers.