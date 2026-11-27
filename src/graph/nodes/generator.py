"""
================================================================================
src/graph/nodes/generator.py  -  NODE 6: WRITE A GROUNDED, CITED ANSWER
================================================================================

PURPOSE
-------
This is the LAST node. It sends the question and the top 5 reranked chunks to
the LLM, with strict rules (see GENERATOR_PROMPT in src/graph/prompts.py):
    1. use ONLY the chunks
    2. put the chunk ID after every fact, like [F05_load_structure]
    3. say "Not found in the documents." when the answer is missing
    4. for an ambiguous question, answer every meaning separately

Then it pulls the cited chunk IDs out of the answer, and writes both into the state:
    {"answer": "The exit load is 2% ... [F05_load_structure]",
     "citations": ["F05_load_structure"]}

WHAT PROBLEM DOES IT SOLVE
--------------------------
An LLM already "knows" a lot about mutual funds in general. Without rules, it
mixes that general knowledge with the chunks. The answer then holds facts that
no Sahyadri document supports. That's a HALLUCINATION. For a fund house, it
can mean a wrong exit load told to an investor.

    No rules  : "The exit load is 1% within 1 year, which is standard for small cap funds."
                 → wrong (Sahyadri Small Cap is 2% within 18 months), and no source
    Our rules : "The exit load is 2% if redeemed within 18 months; nil after 18 months. [F05_load_structure]"
                 → every fact traces back to a chunk

The citations also let anyone (and RAGAS) check each fact against its chunk.
This node is what RAISES RAGAS faithfulness.

CLEANING THE CITATIONS
----------------------
We keep ONLY the chunk IDs that were really given to the LLM. If the LLM
writes an ID that doesn't exist, like [F11_nav], it's dropped from citations.

WHERE IT FITS
-------------
    reranker
          │   best 5 chunks
          ▼
    generator   ← THIS FILE
          │
          ▼
         END    → answer + citations

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY   one gpt-4o-mini call per question.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.nodes.generator

    The demo first calls the retriever, so it also needs data/chroma_db/.

EXPECTED OUTPUT
---------------
    Answer   : The exit load of Sahyadri Small Cap Fund is 2% if redeemed within 18 months
               from the date of allotment, and nil after 18 months. [F05_load_structure]
    Citations: ['F05_load_structure']
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import re
# "re" is Python's REGULAR EXPRESSIONS module: it finds patterns in text.
# Here, we use it to find citations like "[F05_load_structure]" in the answer.

from src.config import get_llm
# The shared chat model (gpt-4o-mini).

from src.graph.prompts import GENERATOR_PROMPT
# The grounded-answer prompt, with its 6 rules.

from src.graph.state import GraphState
# The shape of the shared state. Used only in the type hint.


# ==============================================================================
# SECTION 1 - HELPERS
# ==============================================================================

CITATION_PATTERN = re.compile(r"\[(F\d{2}_[a-z_]+)\]")
# The pattern of one citation in the answer. Let's read it piece by piece:
#   \[            a real "[" (the \ means "this exact character")
#   (             start of GROUP 1: the part we keep
#     F\d{2}      "F" followed by exactly two digits         → "F05"
#     _[a-z_]+    "_" then one or more small letters or "_"  → "_load_structure"
#   )             end of group 1
#   \]            a real "]"
#
#   "... 18 months. [F05_load_structure]"   → finds "F05_load_structure"
#   "... see [1]"                           → no match: not our ID format


def format_chunks(chunks: list[dict]) -> str:
    # Takes the reranked chunks. Gives back ONE text, where each chunk starts
    # with its [chunk_id] on its own line, and a "---" line between chunks:
    #   [F05_load_structure]
    #   Fund: Sahyadri Small Cap Fund | ...
    #
    #   ---
    #
    #   [F05_fund_at_a_glance]
    #   ...
    """Turn the reranked chunks into one text block, each chunk starting with its [chunk_id]."""
    # The function's one-line description.

    blocks = [f"[{chunk['chunk_id']}]\n{chunk['text']}" for chunk in chunks]
    # One text block per chunk: its ID in square brackets, a line break, then its text.

    return "\n\n---\n\n".join(blocks)
    # Join the blocks, with a "---" line between them, so the LLM sees clearly
    # where one chunk ends and the next begins.

# Here, we can notice: the LLM SEES each chunk's ID right above its text.
# That's how it knows which ID to write after each fact.


def extract_citations(answer: str, allowed_ids: set[str]) -> list[str]:
    # Takes the answer, and the IDs we actually sent to the LLM. Gives back
    # the cited IDs, in the order they first appear, keeping only real ones.
    #   answer = "... 2% [F05_load_structure] ... [F99_fake] ... [F05_load_structure]"
    #   allowed_ids = {"F05_load_structure", "F05_performance", ...}
    #   →  ["F05_load_structure"]
    """Return the cited chunk IDs in order of first appearance, keeping only IDs that were given to the LLM."""
    # The function's one-line description.

    cited = []
    # The cited IDs, in order. Starts empty.

    for chunk_id in CITATION_PATTERN.findall(answer):
        # Go through every ID found inside [...] in the answer.
        #   .findall(answer)   gives back group 1 of every match, as a list

        if chunk_id in allowed_ids and chunk_id not in cited:
            # Keep it only if BOTH:
            #   it's a chunk we really sent (not made up), AND
            #   we haven't already listed it

            cited.append(chunk_id)
            # Add it to the list.

    return cited
    # Give back the clean list of citations.


# ==============================================================================
# SECTION 2 - THE NODE
# ==============================================================================

def generator(state: GraphState) -> dict:
    # Takes the state (question, is_ambiguous, ambiguity_reason and
    # reranked_chunks are used). Gives back two keys: answer and citations.
    """Write the grounded answer from the reranked chunks and extract its citations."""
    # The function's one-line description.

    chunks = state.get("reranked_chunks", [])
    # The best 5 chunks from the reranker. [] if there are none.

    if state.get("is_ambiguous"):
        # Was the question ambiguous?

        ambiguity_note = f"The question is ambiguous: {state.get('ambiguity_reason', '')}"
        # Then tell the LLM, and why. This switches on rule 4 in the prompt:
        # answer every meaning separately.

    else:
        # The question was clear.

        ambiguity_note = "The question is clear."
        # Say so, so rule 4 does NOT apply.

    prompt = GENERATOR_PROMPT.format(
        # Fill the three blanks in the grounded prompt.

        ambiguity_note=ambiguity_note,
        # {ambiguity_note} → clear, or ambiguous with the reason.

        question=state["question"],
        # {question} → the user's question.

        chunks=format_chunks(chunks) if chunks else "(no chunks retrieved)",
        # {chunks} → the 5 chunks with their IDs. If there are none, we say so
        # in words, so the LLM doesn't see an empty space and guess.
    )

    answer = get_llm().invoke(prompt).content
    # Send the prompt, and take the answer text.
    #   .invoke(prompt)   gives back an AIMessage (the model's reply object)
    #   .content          the reply's text
    # This is the ONE OpenAI call in this node.

    citations = extract_citations(answer, allowed_ids={c["chunk_id"] for c in chunks})
    # Pull out the cited chunk IDs.
    #   {c["chunk_id"] for c in chunks}   a SET of the IDs we sent. A set
    #                                     answers "is this ID in here?" instantly.

    return {"answer": answer, "citations": citations}
    # Give back the answer and its citations. This is the end of the graph.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.nodes.generator

    from src.graph.nodes.retriever import retriever
    # Imported here, ONLY for this demo: we need real chunks to answer from.

    question = "What is the exit load of Sahyadri Small Cap Fund?"
    # The test question.

    top5 = retriever({"query": question})["retrieved_chunks"][:5]
    # The first 5 chunks from vector search. We skip the reranker here, to
    # keep the demo light (no 1 GB model to load).

    result = generator({"question": question, "is_ambiguous": False, "reranked_chunks": top5})
    # Call the node with a tiny state.

    print("Answer   :", result["answer"])
    print("Citations:", result["citations"])
    # Show the answer and the chunk IDs it cites.