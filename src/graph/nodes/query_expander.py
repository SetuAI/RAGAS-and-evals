"""
================================================================================
src/graph/nodes/query_expander.py  -  NODE 2: TURN AN AMBIGUOUS QUESTION INTO 4 QUERIES
================================================================================

PURPOSE
-------
This node runs ONLY when ambiguity_checker said the question is ambiguous.
It asks the LLM for exactly 4 search queries, one for each possible meaning,
and writes them into state["queries"]. build_graph.py then starts 4
retrievers at the same time, one per query.

WHAT PROBLEM DOES IT SOLVE
--------------------------
One search with "expense ratio of the bluechip fund" gives back whichever
chunks are closest to that vague phrase. It might return the Bluechip Fund's
chunk, and miss the Bluechip INDEX Fund completely. Then the LLM can only
answer one meaning, and Context Recall drops.

With expansion, every meaning gets its OWN search:

    "Expense ratio of the bluechip fund?"
        → "Sahyadri Bluechip Fund Direct Plan expense ratio"        → finds F01_nav_expense
        → "Sahyadri Bluechip Fund Regular Plan expense ratio"       → finds F01_nav_expense
        → "Sahyadri Bluechip Index Fund Direct Plan expense ratio"  → finds F02_nav_expense
        → "Sahyadri Bluechip Index Fund Regular Plan expense ratio" → finds F02_nav_expense

The same chunk can be found by more than one query. deduplicator.py removes
those repeats.

ALWAYS EXACTLY 4
----------------
The prompt ASKS for 4 queries, but an LLM doesn't always obey. It might give
back 3, or 6. So the code below FORCES exactly 4:
    more than 4  → keep the first 4
    fewer than 4 → fill the gaps with the original question
Then the rest of the graph never has to handle 3 or 6.

WHERE IT FITS
-------------
    ambiguity_checker
      │ is_ambiguous = True
      ▼
    query_expander   ← THIS FILE
      │
      └──► retriever × 4  (one per query, at the same time)

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   one gpt-4o-mini call per ambiguous question.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.nodes.query_expander

EXPECTED OUTPUT
---------------
    Question: What is the expense ratio of the bluechip fund?
      1. Sahyadri Bluechip Fund Direct Plan expense ratio
      2. Sahyadri Bluechip Fund Regular Plan expense ratio
      3. Sahyadri Bluechip Index Fund Direct Plan expense ratio
      4. Sahyadri Bluechip Index Fund Regular Plan expense ratio
    (The wording will vary. There will always be exactly 4.)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from pydantic import BaseModel, Field
# "pydantic" describes the exact SHAPE of the LLM's reply.
#   BaseModel   the class we build the reply shape from
#   Field       adds a description to a field, which the LLM also sees

from src.config import NUM_EXPANDED_QUERIES, get_fund_catalogue, get_llm
# From our settings file:
#   NUM_EXPANDED_QUERIES   4
#   get_fund_catalogue()   the 10 fund names, so the queries use FULL names
#   get_llm()              the shared chat model

from src.graph.prompts import EXPANSION_PROMPT
# The prompt text, with the expansion rules.

from src.graph.state import GraphState
# The shape of the shared state. Used only in the type hint.


# ==============================================================================
# SECTION 1 - THE SHAPE OF THE LLM'S REPLY
# ==============================================================================

class ExpandedQueries(BaseModel):
    # The exact shape the LLM's reply must have: one list of texts.
    """The list of search queries the LLM must return."""
    # The class's one-line description.

    queries: list[str] = Field(description=f"Exactly {NUM_EXPANDED_QUERIES} short search queries, one per meaning.")
    # A list of query texts. The description tells the LLM we want exactly 4.


# ==============================================================================
# SECTION 2 - THE NODE
# ==============================================================================

def query_expander(state: GraphState) -> dict:
    # Takes the state (question and ambiguity_reason are needed). Gives back
    # one key: queries, a list of exactly 4 texts.
    """Ask the LLM for NUM_EXPANDED_QUERIES queries and write exactly that many into the state."""
    # The function's one-line description.

    fund_list = "\n".join(f"- {line}" for line in get_fund_catalogue())
    # The 10 funds as one text, one per line.

    prompt = EXPANSION_PROMPT.format(
        # Fill the blanks in the prompt.

        fund_catalogue=fund_list,
        # {fund_catalogue} → the full fund names, so the queries use them.

        reason=state["ambiguity_reason"],
        # {reason} → why it's ambiguous. This tells the LLM WHICH meanings to
        # split: two funds? two plans? both?

        num_queries=NUM_EXPANDED_QUERIES,
        # {num_queries} → 4.

        question=state["question"],
        # {question} → the original question.
    )

    result = get_llm().with_structured_output(ExpandedQueries).invoke(prompt)
    # Send the prompt, and get back an ExpandedQueries object.
    # This is the ONE OpenAI call in this node.

    queries = [q.strip() for q in result.queries if q.strip()][:NUM_EXPANDED_QUERIES]
    # Clean the list, and keep at most 4. A LIST COMPREHENSION:
    #   for q in result.queries   go through the LLM's queries
    #   q.strip()                 remove spaces at the start and end
    #   if q.strip()              skip any query that is empty after that
    #   [:NUM_EXPANDED_QUERIES]   keep only the first 4 ("[:4]" = positions 0 to 3)

    while len(queries) < NUM_EXPANDED_QUERIES:
        # While we have FEWER than 4 queries...
        #   while condition:   repeat the indented line as long as the
        #                      condition is True

        queries.append(state["question"])
        # ...add the original question. So we always end with exactly 4.

    return {"queries": queries}
    # Give back the 4 queries. build_graph.py reads them, and starts one
    # retriever per query.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.nodes.query_expander

    question = "What is the expense ratio of the bluechip fund?"
    # An ambiguous test question.

    result = query_expander({
        # Call the node with a tiny state.

        "question": question,
        "ambiguity_reason": "'bluechip fund' matches two schemes and no plan (Direct/Regular) is given.",
        # A reason like the one ambiguity_checker would write.
    })

    print(f"Question: {question}")
    # Show the question.

    for i, q in enumerate(result["queries"], start=1):
        # Go through the queries, numbered from 1.

        print(f"  {i}. {q}")
        # Print each query.