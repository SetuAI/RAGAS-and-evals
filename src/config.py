"""
================================================================================
src/config.py  -  ONE PLACE FOR EVERY SETTING AND EVERY SHARED MODEL
================================================================================

PURPOSE
-------
This file holds every setting the project uses:
    - folder paths       (where the PDFs are, where Chroma saves its data)
    - model names        (which OpenAI models answer, judge and embed)
    - retrieval numbers  (how many chunks to fetch, how many to keep)

It also creates the "heavy" objects that many files need, ONE time each:
    get_llm()             the chat model that answers questions
    get_judge_llm()       the chat model that SCORES answers (eval only)
    get_embeddings()      the model that turns text into numbers
    get_vector_store()    Chroma, where all chunks are saved and searched
    get_fund_catalogue()  the names of the 10 Sahyadri funds
    get_reranker()        the cross-encoder that re-scores chunks

WHAT PROBLEM DOES IT SOLVE
--------------------------
Without this file, every node would create its own model:
    retriever.py   →  OpenAIEmbeddings(model="text-embedding-3-small")
    ingest.py      →  OpenAIEmbeddings(model="text-embedding-3-large")   ← a typo

Now ingestion and search use DIFFERENT embedding models. Their numbers can't
be compared, and search returns random chunks. Nothing crashes. The answers
are just wrong, and it's very hard to find out why.

With this file, every other file imports from ONE place:
    from src.config import get_embeddings, RETRIEVE_K
So a setting is written once, and changing it changes it everywhere.

WHERE IT FITS
-------------
    src/config.py   ← THIS FILE
          │
          ├──► src/ingestion/*    (paths, embeddings, vector store)
          ├──► src/graph/nodes/*  (LLM, vector store, reranker, K values)
          ├──► src/naive_rag.py   (LLM, vector store)
          └──► eval/*             (judge LLM, paths)

WHAT IT NEEDS IN .env
---------------------
    OPENAI_API_KEY=sk-...       needed by every model call.
    The settings and paths below work even without it.

HOW TO RUN (from the project folder)
------------------------------------
    python -m src.config

    This only prints the settings. It makes NO OpenAI call.

EXPECTED OUTPUT
---------------
    Project root     : /.../factsheet-fact-checker
    Factsheet folder : /.../data/factsheets  (10 PDFs found)
    Answer model     : gpt-4o-mini
    Judge model      : gpt-4o-mini
    Embedding model  : text-embedding-3-small
    OpenAI key found : True
================================================================================
"""


# ── IMPORTS ───────────────────────────────────────────────────────────────────

import json
# "json" reads and writes JSON files. JSON is a text format for data, like
#   {"name": "Sahyadri Bluechip Fund", "category": "Large Cap Fund"}
# Here, we use it to read data/fund_facts.json in get_fund_catalogue().

import os
# "os" talks to the operating system. We use one thing from it:
#   os.getenv("OPENAI_API_KEY")   read the value of an environment variable.
# An environment variable is a named value that lives OUTSIDE the code,
# in the computer's settings. That's where the API key is kept.

import threading
# "threading.Lock" lets only ONE thread at a time run a block of code.
# get_vector_store() below needs it, because 4 retrievers run in parallel threads.

from functools import lru_cache
# "lru_cache" is a DECORATOR: a line starting with @ placed above a function.
# It makes the function remember its result.
#   1st call   → the function runs, and the result is saved
#   2nd call   → the saved result is given back, the function does NOT run again
# We use it so each heavy model is created only ONCE, however many times
# other files ask for it.

from pathlib import Path
# "Path" builds file and folder paths that work on Windows, Mac and Linux.
#   Path("data") / "factsheets"   →   data/factsheets   (or data\factsheets on Windows)

from dotenv import load_dotenv
# "load_dotenv" reads the .env file in the project folder, and turns each
# line like OPENAI_API_KEY=sk-... into an environment variable.
# After that, os.getenv("OPENAI_API_KEY") can find it.

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
# Two LangChain wrappers around OpenAI:
#   ChatOpenAI         a chat model: send text in, get text back (gpt-4o-mini)
#   OpenAIEmbeddings   an embedding model: send text in, get 1,536 numbers back
# A "wrapper" means: LangChain handles the API call for us, and gives every
# model the same simple methods, like .invoke().

from langchain_chroma import Chroma
# The LangChain wrapper around CHROMA, our vector database.
# A vector database stores each chunk together with its embedding (its list
# of numbers), and can quickly find the chunks whose numbers are closest to
# a question's numbers.


# ── LOAD THE SECRET KEYS ──────────────────────────────────────────────────────

load_dotenv()
# Read the .env file now, when this file is first imported.
# If there is no .env file, nothing breaks here. The error appears only later,
# when a model is actually called without a key.
#
# Here, we can notice: the API key is NEVER written inside the code. It stays
# in .env, and .env is listed in .gitignore. So the key is never pushed to
# GitHub by mistake.


# ==============================================================================
# SECTION 1 - FOLDER PATHS
# ==============================================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# The project folder, found from THIS file's own location.
#   __file__      the path of this file:  .../factsheet-fact-checker/src/config.py
#   .resolve()    turn it into a full path, with no "../" parts
#   .parent       its folder:             .../factsheet-fact-checker/src
#   .parent       one folder up:          .../factsheet-fact-checker   ← the project root
#
# Why not just write "data/factsheets"? Because a short path like that is read
# from the folder you RUN the command in. Run it from somewhere else, and it
# breaks. A path built from the project root works from anywhere.

DATA_DIR = PROJECT_ROOT / "data"
# The data folder.
# The "/" sign between two paths joins them: PROJECT_ROOT / "data" → .../data

FACTSHEET_DIR = DATA_DIR / "factsheets"
# Where the 10 factsheet PDFs are. pdf_loader.py reads every PDF in here.

FUND_FACTS_FILE = DATA_DIR / "fund_facts.json"
# The answer key: every correct value for all 10 funds.
# The RAG system never reads it. Only get_fund_catalogue() below and the
# evaluation scripts do.

CHROMA_DIR = DATA_DIR / "chroma_db"
# Where Chroma saves its database on disk. ingest.py creates this folder.
# Saving to disk means we embed the chunks ONCE, not every time the program starts.


# ==============================================================================
# SECTION 2 - MODEL NAMES
# ==============================================================================

ANSWER_MODEL = "gpt-4o-mini"
# The chat model the PIPELINE uses: to check ambiguity, to expand queries,
# and to write the final answer. Cheap and fast.

JUDGE_MODEL = "gpt-4o-mini"
# The chat model the EVALUATION uses to SCORE answers (eval/ only).
# gpt-4o-mini keeps class costs low. Switch it to "gpt-4o" for stricter,
# more reliable judging.
#
# Here, we can notice: this is a SEPARATE setting from ANSWER_MODEL. So the
# model that writes the answers doesn't have to be the model that grades them.

EMBEDDING_MODEL = "text-embedding-3-small"
# The OpenAI model that turns a piece of text into 1,536 numbers.
# Texts with similar meanings get similar numbers. That's how search works.

RERANKER_MODEL = "BAAI/bge-reranker-base"
# A free cross-encoder model from Hugging Face. It reads a question and a chunk
# TOGETHER and gives a relevance score.
# It runs on your own CPU. The first time, it downloads about 1 GB.

TEMPERATURE = 0
# How "creative" the chat model is allowed to be, from 0 upwards.
#   0       the model picks the most likely words every time → the same
#           question gives (almost) the same answer
#   higher  more varied answers
# For fund facts we want the same answer every time, so 0.


# ==============================================================================
# SECTION 3 - RETRIEVAL SETTINGS
# ==============================================================================

COLLECTION_NAME = "sahyadri_factsheets"
# The name of the collection inside Chroma that holds our chunks.
# A collection is like one table: one database can hold many of them.

RETRIEVE_K = 10
# Each search query asks Chroma for its 10 closest chunks.

RERANK_TOP_N = 5
# After reranking, only the best 5 chunks are sent to the LLM.

NUM_EXPANDED_QUERIES = 4
# An ambiguous question is turned into exactly 4 search queries.

# Here, we can notice: we FETCH more chunks (10) than we SEND (5).
# Vector search is fast but rough, so we fetch a wide set first.
# The reranker is slower but more accurate, so it picks the best 5 from it.
#
#     ambiguous question → 4 queries × 10 chunks = 40 → dedup → ~15-20 → rerank → 5
#     clear question     → 1 query   × 10 chunks = 10 →          10   → rerank → 5


# ==============================================================================
# SECTION 4 - SHARED MODEL OBJECTS
# ==============================================================================
# Each function below has @lru_cache on top. The first call creates the
# object. Every later call gives back that SAME object. So, for example, the
# 1 GB reranker is loaded into memory only once, even for 50 questions.

@lru_cache
# Remember the result: create the LLM once, then reuse it.

def get_llm() -> ChatOpenAI:
    # Takes nothing. Gives back the chat model the pipeline uses.
    # "-> ChatOpenAI" is a TYPE HINT: it only DESCRIBES what comes back.
    # Python doesn't check it.
    """Return the shared chat model used by every node."""
    # The function's one-line description.

    return ChatOpenAI(model=ANSWER_MODEL, temperature=TEMPERATURE)
    # Create the OpenAI chat model:
    #   model=ANSWER_MODEL        which model to call: "gpt-4o-mini"
    #   temperature=TEMPERATURE   0 → consistent answers
    # It reads OPENAI_API_KEY from the environment by itself.


@lru_cache
# Remember the result: create the judge once.

def get_judge_llm() -> ChatOpenAI:
    # Takes nothing. Gives back the chat model that SCORES answers.
    # Only eval/custom_judges.py uses it.
    """Return the chat model that scores answers in eval/custom_judges.py."""
    # The function's one-line description.

    return ChatOpenAI(model=JUDGE_MODEL, temperature=TEMPERATURE)
    # Same as get_llm(), but with JUDGE_MODEL.


@lru_cache
# Remember the result: create the embedding model once.

def get_embeddings() -> OpenAIEmbeddings:
    # Takes nothing. Gives back the embedding model.
    """Return the shared embedding model used by ingestion and retrieval."""
    # The function's one-line description.

    return OpenAIEmbeddings(model=EMBEDDING_MODEL)
    # Create the OpenAI embedding model: "text-embedding-3-small".

# Here, we can notice: ingest.py (which stores the chunks) and retriever.py
# (which searches them) BOTH get their embedding model from this one function.
# So they can never use two different models by mistake.


_VECTOR_STORE_LOCK = threading.Lock()
# One lock, shared by every thread that asks for the vector store.


def get_vector_store() -> Chroma:
    # Takes nothing. Gives back the Chroma collection with all the chunks.
    """Return the Chroma collection that stores all factsheet chunks (safe to call from parallel threads)."""
    # The function's one-line description.

    with _VECTOR_STORE_LOCK:
        # Only one thread at a time may pass this line.
        return _open_vector_store()

# Here, we can notice: why the lock?
# For an ambiguous question, the graph runs 4 retrievers in PARALLEL THREADS.
# In a fresh program (e.g. `python3 -m src.run "..."`), none of them has
# opened Chroma yet, so all 4 call this function at the same moment.
# @lru_cache only REMEMBERS the result; it does not make the other threads
# wait. Without the lock, 4 Chroma clients are created at once, and Chroma
# fails with "Could not connect to tenant default_tenant".
#   with the lock:   thread 1 opens Chroma → threads 2, 3, 4 wait, then get
#                    the same saved object from @lru_cache


@lru_cache
# Remember the result: open the vector store once.

def _open_vector_store() -> Chroma:
    # The real work. Called only through get_vector_store(), which holds the lock.
    # The "_" at the start of the name means "for use inside this file only".

    return Chroma(
        # Open the Chroma collection (or create it, if it doesn't exist yet).

        collection_name=COLLECTION_NAME,
        # Which collection to open: "sahyadri_factsheets".

        embedding_function=get_embeddings(),
        # The model Chroma uses to embed text. It's used twice:
        #   when ingest.py ADDS chunks   → each chunk is embedded
        #   when retriever.py SEARCHES   → the query is embedded

        persist_directory=str(CHROMA_DIR),
        # Save the database in data/chroma_db/, so it survives after the
        # program stops.
        #   str(...)   Chroma wants the path as plain text, not a Path object
    )


@lru_cache
# Remember the result: read the fund list once.

def get_fund_catalogue() -> list[str]:
    # Takes nothing. Gives back one line per fund, with its category:
    #   ["Sahyadri Bluechip Fund (Large Cap Fund)",
    #    "Sahyadri Bluechip Index Fund (Index Fund)", ...]
    """Return one line per fund, e.g. 'Sahyadri Mid Cap Fund (Mid Cap Fund)', read from fund_facts.json."""
    # The function's one-line description.

    facts = json.loads(FUND_FACTS_FILE.read_text(encoding="utf-8"))
    # Read the file, and turn its JSON text into Python dictionaries and lists.
    #   .read_text(encoding="utf-8")   the whole file as one text
    #   json.loads(...)                text → Python data ("load s" = load from a String)

    return [f"{fund['name']} ({fund['category']})" for fund in facts["funds"]]
    # Build one line per fund. This is a LIST COMPREHENSION: a "for" loop
    # written inside [ ], that builds a new list.
    #   for fund in facts["funds"]                  go through the 10 funds
    #   f"{fund['name']} ({fund['category']})"      make "Name (Category)"
    # The f before the quotes makes an F-STRING: the parts in { } are replaced
    # by their values.

# Here, we can notice: the ambiguity checker needs this list. Without it, the
# LLM can't know that "the bluechip fund" matches TWO schemes, or that
# "Sahyadri Gold Fund" doesn't exist at all.


@lru_cache
# Remember the result: load the 1 GB reranker only once.

def get_reranker():
    # Takes nothing. Gives back the cross-encoder reranker.
    """Return the cross-encoder reranker (imported here so ingestion does not need torch)."""
    # The function's one-line description.

    from sentence_transformers import CrossEncoder
    # "CrossEncoder" loads a model that reads TWO texts together (a question
    # and a chunk) and gives back one relevance score.
    #
    # Here, we can notice: this import is INSIDE the function, not at the top
    # of the file. sentence_transformers loads PyTorch, which is big and slow
    # to start. ingest.py never calls this function, so ingestion never has
    # to load PyTorch.

    return CrossEncoder(RERANKER_MODEL)
    # Create the reranker. The first time, it downloads the model from
    # Hugging Face. After that, it loads it from your computer.


# ── RUN IT ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run the code below ONLY when this file is run directly:
    #   python -m src.config
    # When another file imports this one, nothing below runs.

    pdf_count = len(list(FACTSHEET_DIR.glob("*.pdf")))
    # Count the PDFs in the factsheet folder.
    #   .glob("*.pdf")   find every file whose name ends in .pdf
    #   list(...)        collect them into a list
    #   len(...)         how many there are

    print(f"Project root     : {PROJECT_ROOT}")
    # Shows where the project folder was found.

    print(f"Factsheet folder : {FACTSHEET_DIR}  ({pdf_count} PDFs found)")
    # Should say 10 PDFs.

    print(f"Answer model     : {ANSWER_MODEL}")
    print(f"Judge model      : {JUDGE_MODEL}")
    print(f"Embedding model  : {EMBEDDING_MODEL}")
    # Show the three model names.

    print(f"OpenAI key found : {bool(os.getenv('OPENAI_API_KEY'))}")
    # True if the key was found in .env. It never prints the key itself.
    #   os.getenv(...)   the key's value, or None if it isn't set
    #   bool(...)        any non-empty text → True, None → False