"""
================================================================================
src/graph/nodes/ambiguity_checker.py  -  NODE 1: IS THE QUESTION CLEAR OR AMBIGUOUS?
================================================================================

PURPOSE
-------
This is the FIRST node in the graph. It sends the question, plus the list of
Sahyadri's 10 funds, to the LLM, and gets back a fixed-shape decision:
    {"is_ambiguous": True or False, "reason": "..."}

build_graph.py then uses is_ambiguous to choose the next step:
    True   → query_expander  (make 4 queries, one per meaning)
    False  → retriever       (search once, with the original question)

WHAT PROBLEM DOES IT SOLVE
--------------------------
If we expanded EVERY question into 4 queries, a clear question would cost 4
searches, and pull in chunks from other funds for no reason.
If we NEVER expanded, an ambiguous question would only find chunks for one
of its meanings.

    "Exit load of Sahyadri Small Cap Fund?"   one fund, one answer   → NOT ambiguous → 1 search
    "Expense ratio of the bluechip fund?"     2 funds × 2 plans      → ambiguous     → 4 searches
    "NAV of Sahyadri Gold Fund?"              the fund doesn't exist → NOT ambiguous → 1 search,
                                                                       and the generator says "Not found"

So we expand ONLY when the question really has more than one meaning.

WHY A FIXED-SHAPE REPLY
-----------------------
We could ask the LLM "Is this ambiguous? Say yes or no." and then look for the
word "yes" in its reply. But free text breaks easily:
    "Yes, but only slightly."     → contains "yes"
    "It's not ambiguous, yes."    → also contains "yes"
So we use with_structured_output(): the LLM MUST reply in the exact shape of
the AmbiguityDecision class below. Then decision.is_ambiguous is always a
real True or False.

WHERE IT FITS
-------------
    START
      │
      ▼
    ambiguity_checker   ← THIS FILE
      │
      ├── is_ambiguous = True  ──► query_expander
      └── is_ambiguous = False ──► retriever

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   one gpt-4o-mini call per question.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.nodes.ambiguity_checker

EXPECTED OUTPUT
---------------
    What is the exit load of Sahyadri Small Cap Fund?
      → ambiguous: False | Names exactly one scheme; exit load has one answer.
    What is the expense ratio of the bluechip fund?
      → ambiguous: True  | 'bluechip fund' matches two schemes and no plan is given.
    What is the NAV of Sahyadri Gold Fund?
      → ambiguous: False | Sahyadri Gold Fund is not in the scheme list.
    (The reason's wording will vary. The True/False should not.)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from pydantic import BaseModel, Field
# "pydantic" describes the exact SHAPE of some data, and checks it.
#   BaseModel   the class we build our reply shape from
#   Field       adds a description to one field. The description is sent to
#               the LLM too, so it knows what each field should contain.

from src.config import get_fund_catalogue, get_llm
# From our settings file:
#   get_fund_catalogue()   the 10 fund names with their categories
#   get_llm()              the shared chat model (gpt-4o-mini)

from src.graph.prompts import AMBIGUITY_PROMPT
# The prompt text, with the 5 rules for "ambiguous".

from src.graph.state import GraphState
# The shape of the shared state. Used only in the function's type hint.


# ==============================================================================
# SECTION 1 - THE SHAPE OF THE LLM'S REPLY
# ==============================================================================

class AmbiguityDecision(BaseModel):
    # The exact shape the LLM's reply must have: two fields.
    """The structured decision the LLM must return."""
    # The class's one-line description.

    is_ambiguous: bool = Field(description="True only if the question has more than one meaning with different answers.")
    # A real True or False.

    reason: str = Field(description="One short sentence explaining the decision.")
    # A short explanation. We show it in the trace, and hand it to the
    # expander and the generator.


# ==============================================================================
# SECTION 2 - THE NODE
# ==============================================================================

def ambiguity_checker(state: GraphState) -> dict:
    # Takes the state (only "question" is needed). Gives back the two keys it
    # decides: is_ambiguous and ambiguity_reason.
    """Decide if the question is ambiguous and write the decision into the state."""
    # The function's one-line description.

    fund_list = "\n".join(f"- {line}" for line in get_fund_catalogue())
    # The 10 funds as one text, one per line, each with a "- " in front:
    #   - Sahyadri Bluechip Fund (Large Cap Fund)
    #   - Sahyadri Bluechip Index Fund (Index Fund)
    #   ...

    prompt = AMBIGUITY_PROMPT.format(fund_catalogue=fund_list, question=state["question"])
    # Fill the two blanks in the prompt:
    #   {fund_catalogue}   → the fund list
    #   {question}         → the user's question, read from the state

    structured_llm = get_llm().with_structured_output(AmbiguityDecision)
    # Wrap the shared LLM so its reply comes back as an AmbiguityDecision
    # object, not as free text.
    # (Behind the scenes, it uses OpenAI's tool calling, with our class as the
    # required shape.)

    decision = structured_llm.invoke(prompt)
    # Send the prompt. Get back AmbiguityDecision(is_ambiguous=..., reason=...).
    # This is the ONE OpenAI call in this node.

    return {"is_ambiguous": decision.is_ambiguous, "ambiguity_reason": decision.reason}
    # Give back ONLY the keys this node changed. LangGraph adds them to the
    # state, and build_graph.py reads is_ambiguous to choose the next node.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.nodes.ambiguity_checker
    # When the graph imports this file, nothing below runs.

    for question in [
        # Three test questions, one for each kind of decision.

        "What is the exit load of Sahyadri Small Cap Fund?",
        # Clear: one fund, one answer. Should be False.

        "What is the expense ratio of the bluechip fund?",
        # Ambiguous: two funds, and no plan. Should be True.

        "What is the NAV of Sahyadri Gold Fund?",
        # The fund doesn't exist. Should be False: the generator says "Not found".
    ]:
        result = ambiguity_checker({"question": question})
        # Call the node with a tiny state that holds only the question.

        print(question)
        print(f"  → ambiguous: {result['is_ambiguous']} | {result['ambiguity_reason']}")
        # Print the question, then the decision and its reason.