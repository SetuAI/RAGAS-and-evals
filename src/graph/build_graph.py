"""
================================================================================
src/graph/build_graph.py  -  CONNECT THE 6 NODES INTO ONE LANGGRAPH PIPELINE
================================================================================

PURPOSE
-------
This file creates the graph, adds the 6 nodes, and connects them:

    START
      │
      ▼
    ambiguity_checker
      │
      ├── is_ambiguous = False ──► Send(retriever, original question) ──┐
      │                                                                  │
      └── is_ambiguous = True ──► query_expander                         │
                                     │                                   │
                                     ├──► Send(retriever, query 1) ──┐   │
                                     ├──► Send(retriever, query 2) ──┤   │
                                     ├──► Send(retriever, query 3) ──┤   │   (all at the same time)
                                     └──► Send(retriever, query 4) ──┤   │
                                                                     ▼   ▼
                                                                  deduplicator
                                                                      │
                                                                      ▼
                                                                   reranker
                                                                      │
                                                                      ▼
                                                                   generator ──► END

WHAT PROBLEM DOES IT SOLVE
--------------------------
1. ONE place for the order of steps.
   Each node only knows its own job. This file is the ONLY place that decides
   the order. So changing the flow (for example, taking out the reranker to
   measure what it adds) is a one-line change, here.

2. Searching 4 queries at the same time.
   LangGraph's Send() starts one retriever run per query, all in the same
   step. The graph waits until ALL 4 runs finish, joins their results (thanks
   to the reducer in state.py), and only then runs the deduplicator, ONCE.

       Without Send:  query 1 → wait → query 2 → wait → query 3 → wait → query 4
       With Send:     query 1, 2, 3, 4 at the same time → deduplicator

TWO KINDS OF EDGE
-----------------
    add_edge(a, b)                    after a, ALWAYS go to b
    add_conditional_edges(a, f, ...)  after a, call the function f. Its result
                                      decides where to go next.

WHERE IT FITS
-------------
    src/graph/state.py  +  src/graph/nodes/*.py
          │
          ▼
    src/graph/build_graph.py   ← THIS FILE   (wires them into one graph)
          │
          ├──► src/run.py                 (ask one question)
          └──► eval/collect_answers.py    (run the golden set)

WHAT IT NEEDS IN .env
---------------------
    Building the graph needs nothing. RUNNING it needs OPENAI_API_KEY
    (the nodes call OpenAI).

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.graph.build_graph

    This prints the graph as a Mermaid diagram. No model is called.

EXPECTED OUTPUT
---------------
    graph TD;
        __start__ --> ambiguity_checker;
        ambiguity_checker -.-> query_expander;
        ambiguity_checker -.-> retriever;
        ...
        generator --> __end__;
    (Paste it into https://mermaid.live to see the picture.)
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

from langgraph.graph import END, START, StateGraph
# From LangGraph:
#   StateGraph   the class that builds a graph around a shared state
#   START        the fixed entry point of every graph
#   END          the fixed exit point

from langgraph.types import Send
# "Send(node_name, input)" means: run this node, with THIS input.
# When a routing function gives back several Send objects, LangGraph runs
# them all at the same time.

from src.graph.nodes.ambiguity_checker import ambiguity_checker
# Node 1: clear or ambiguous?

from src.graph.nodes.deduplicator import deduplicator
# Node 4: remove repeated chunks.

from src.graph.nodes.generator import generator
# Node 6: write the grounded, cited answer.

from src.graph.nodes.query_expander import query_expander
# Node 2: turn an ambiguous question into 4 queries.

from src.graph.nodes.reranker import reranker
# Node 5: keep the best 5 chunks.

from src.graph.nodes.retriever import retriever
# Node 3: search Chroma with one query.

from src.graph.state import GraphState
# The shape of the shared state.


# ==============================================================================
# SECTION 1 - ROUTING FUNCTIONS (they decide where to go next)
# ==============================================================================

def route_after_ambiguity_check(state: GraphState):
    # Takes the state, right after ambiguity_checker. Gives back WHERE to go:
    #   ambiguous → the name "query_expander"
    #   clear     → one Send: run the retriever with the original question
    """Clear question → one retriever run with the original question. Ambiguous → go to the expander."""
    # The function's one-line description.

    if state["is_ambiguous"]:
        # Did ambiguity_checker say True?

        return "query_expander"
        # Then go to the expander next. A plain node NAME means: go there,
        # with the full state.

    return [Send("retriever", {"query": state["question"]})]
    # Otherwise, run the retriever ONCE, with the original question as its query.
    # A list of Send objects means: run these nodes, each with its own input.


def fan_out_to_retrievers(state: GraphState) -> list[Send]:
    # Takes the state, right after query_expander. Gives back 4 Send objects,
    # one per query.
    """Start one retriever run per expanded query; LangGraph runs them in parallel."""
    # The function's one-line description.

    return [Send("retriever", {"query": q}) for q in state["queries"]]
    # One Send per query: 4 queries → 4 Send objects → 4 retriever runs, all
    # at the same time.

# Here, we can notice: a routing function can give back EITHER a node name
# ("query_expander"), OR a list of Send objects.
#   a name   → go to that node, with the full state
#   a Send   → run that node, with THIS small input
# The first function above uses both.


# ==============================================================================
# SECTION 2 - BUILD AND COMPILE THE GRAPH
# ==============================================================================

def build_graph():
    # Takes nothing. Gives back the compiled graph, ready to run with
    # graph.invoke({"question": "..."}).
    """Create, connect and compile the factsheet fact-checker graph."""
    # The function's one-line description.

    graph = StateGraph(GraphState)
    # A new, empty graph, whose shared state has the shape of GraphState.

    graph.add_node("ambiguity_checker", ambiguity_checker)
    graph.add_node("query_expander", query_expander)
    graph.add_node("retriever", retriever)
    graph.add_node("deduplicator", deduplicator)
    graph.add_node("reranker", reranker)
    graph.add_node("generator", generator)
    # Register the 6 nodes. Each one gets a NAME (the text) and the FUNCTION
    # to run. The edges below refer to the nodes by these names.

    graph.add_edge(START, "ambiguity_checker")
    # Every run begins with the ambiguity check.

    graph.add_conditional_edges("ambiguity_checker", route_after_ambiguity_check, ["query_expander", "retriever"])
    # After the ambiguity check, call route_after_ambiguity_check() to decide
    # the next step.
    #   ["query_expander", "retriever"]   every place it MIGHT go. LangGraph
    #                                     needs this list to check the graph
    #                                     and to draw it.

    graph.add_conditional_edges("query_expander", fan_out_to_retrievers, ["retriever"])
    # After the expander, call fan_out_to_retrievers(): 4 retriever runs.

    graph.add_edge("retriever", "deduplicator")
    # When ALL retriever runs are done, deduplicate. Once.

    graph.add_edge("deduplicator", "reranker")
    # Then rerank.

    graph.add_edge("reranker", "generator")
    # Then write the answer.

    graph.add_edge("generator", END)
    # Then finish.

    return graph.compile()
    # Check that the graph is valid (every node reachable, every edge pointing
    # to a real node), and turn it into a runnable object.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.graph.build_graph

    print(build_graph().get_graph().draw_mermaid())
    # Print the graph as Mermaid text. No model is called.
    #   .get_graph()      a description of the nodes and edges
    #   .draw_mermaid()   that description as Mermaid diagram text