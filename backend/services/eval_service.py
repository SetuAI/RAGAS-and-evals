"""
================================================================================
EVAL_SERVICE.PY — READ EVAL RESULTS AND RUN EVAL SCRIPTS FROM THE UI
================================================================================

PURPOSE
-------
Part 1 — read what the eval scripts already saved in eval/results/:

    answers_<set>.json        ← eval/collect_answers.py   (both systems' answers)
    retrieval_<set>.csv       ← eval/retrieval_metrics.py (P@K, R@K, F1@K)
    custom_judges_<set>.json  ← eval/custom_judges.py     (averages)
    custom_judges_<set>.csv   ← eval/custom_judges.py     (one row per answer)
    ragas_<set>.csv           ← eval/run_ragas.py         (one row per answer)

and turn them into (a) one summary of naive vs pipeline and (b) one merged row
per golden-set question.

Part 2 — start one of those scripts as a background process, exactly as if it
were typed in a terminal (`python3 -m eval.custom_judges --set v1`), and keep
its printed lines so the UI can show a live log.

Nothing here re-implements a metric. The numbers always come from the scripts.
================================================================================
"""

# ==============================================================================
# SECTION 1 - IMPORTS AND PATHS
# ==============================================================================

import csv
import json
import os
import subprocess                              # Starts the eval scripts as separate processes
import sys                                     # sys.executable = the Python running this server
import threading                               # Reads a script's output without blocking the API
import uuid
from collections import deque                  # A list that keeps only the last N items (the log tail)
from datetime import datetime
from pathlib import Path

from src.config import PROJECT_ROOT

DATASET_DIR = PROJECT_ROOT / "eval" / "datasets"
RESULTS_DIR = PROJECT_ROOT / "eval" / "results"
SYSTEMS = ("naive", "pipeline")
REFUSAL_TEXT = "not found in the documents"    # Same text the eval scripts look for

RAGAS_METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
JUDGE_METRICS = ("groundedness", "completeness", "answer_relevance")
RETRIEVAL_METRICS = ("precision", "recall", "f1")


# ==============================================================================
# SECTION 2 - FILE HELPERS
# ==============================================================================

def to_number(value):
    """CSV cells are text. '0.83' → 0.83, 'True' → True, '' → None, other text unchanged."""
    if value in ("", None):
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        return float(value)
    except ValueError:
        return value


def read_csv(path: Path) -> list[dict]:
    """Read a results CSV into a list of dicts with numbers converted. Missing file → []."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [{k: to_number(v) for k, v in row.items()} for row in csv.DictReader(f)]


def read_json(path: Path):
    """Read a JSON file, or return None if it does not exist yet."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def mean(values: list) -> float | None:
    """Average of the numbers, skipping None. No numbers → None (the UI shows '—')."""
    numbers = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return round(sum(numbers) / len(numbers), 3) if numbers else None


def result_files(set_name: str) -> dict:
    """Which result files exist for this set, and when each was last written."""
    names = {
        "answers": f"answers_{set_name}.json",
        "retrieval": f"retrieval_{set_name}.csv",
        "custom_judges": f"custom_judges_{set_name}.csv",
        "ragas": f"ragas_{set_name}.csv",
    }
    files = {}
    for key, name in names.items():
        path = RESULTS_DIR / name
        files[key] = {
            "file": f"eval/results/{name}",
            "exists": path.exists(),
            "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
            if path.exists() else None,
        }
    return files


# ==============================================================================
# SECTION 3 - GOLDEN SETS, SUMMARY AND PER-QUESTION ROWS
# ==============================================================================

def list_sets() -> list[str]:
    """Golden sets that exist AND are not empty, e.g. ['v1']."""
    sets = []
    for path in sorted(DATASET_DIR.glob("golden_set_*.json")):
        if path.read_text(encoding="utf-8").strip():           # golden_set_v2.json is empty until 5.3
            sets.append(path.stem.removeprefix("golden_set_"))
    return sets


def load_golden(set_name: str) -> list[dict]:
    """The golden-set questions for one set. Missing or empty file → []."""
    path = DATASET_DIR / f"golden_set_{set_name}.json"
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def summary(set_name: str) -> dict:
    """Naive vs pipeline averages for every metric the scripts have produced so far."""
    retrieval_rows = read_csv(RESULTS_DIR / f"retrieval_{set_name}.csv")
    ragas_rows = read_csv(RESULTS_DIR / f"ragas_{set_name}.csv")
    judges = read_json(RESULTS_DIR / f"custom_judges_{set_name}.json")
    answers = read_json(RESULTS_DIR / f"answers_{set_name}.json")

    out = {"set": set_name, "files": result_files(set_name), "retrieval": None,
           "custom_judges": None, "ragas": None, "refusals": None,
           "answers_created": answers.get("created") if answers else None}

    if retrieval_rows:                         # retrieval CSV columns: naive_precision, pipeline_recall, ...
        out["retrieval"] = {s: {m: mean([r.get(f"{s}_{m}") for r in retrieval_rows]) for m in RETRIEVAL_METRICS}
                            for s in SYSTEMS}

    if judges:                                 # custom_judges JSON is already averaged per system
        out["custom_judges"] = {s: {m: judges[s].get(m) for m in JUDGE_METRICS} for s in SYSTEMS}

    if ragas_rows:                             # ragas CSV has one row per (question, system)
        out["ragas"] = {s: {m: mean([r.get(m) for r in ragas_rows if r["system"] == s]) for m in RAGAS_METRICS}
                        for s in SYSTEMS}

    if answers:                                # Refusal accuracy: did each system say "Not found" when it should?
        unanswerable = [r for r in answers["records"] if r["type"] == "unanswerable"]
        out["refusals"] = {
            "total": len(unanswerable),
            **{s: sum(REFUSAL_TEXT in r[s]["answer"].lower() for r in unanswerable) for s in SYSTEMS},
        }
    return out


def questions(set_name: str) -> list[dict]:
    """One row per golden question: the question, both answers, and every score found for it."""
    answers = read_json(RESULTS_DIR / f"answers_{set_name}.json")
    records = {r["id"]: r for r in answers["records"]} if answers else {}
    retrieval = {r["id"]: r for r in read_csv(RESULTS_DIR / f"retrieval_{set_name}.csv")}
    judges = read_csv(RESULTS_DIR / f"custom_judges_{set_name}.csv")
    ragas = read_csv(RESULTS_DIR / f"ragas_{set_name}.csv")

    rows = []
    for item in load_golden(set_name):         # The golden set decides the order and the question list
        qid = item["id"]
        rec = records.get(qid, {})
        row = {**item, "answers": {}, "scores": {}}
        for system in SYSTEMS:
            out = rec.get(system)
            row["answers"][system] = None if out is None else {
                "answer": out["answer"], "labels": out["labels"],
                "citations": out.get("citations", []), "is_ambiguous": out.get("is_ambiguous"),
                "queries": out.get("queries", []),
            }
            scores = {}
            if qid in retrieval:
                for m in RETRIEVAL_METRICS:
                    scores[m] = retrieval[qid].get(f"{system}_{m}")
            for r in judges:
                if r["id"] == qid and r["system"] == system:
                    scores.update({m: r.get(m) for m in (*JUDGE_METRICS, "refused")})
                    scores["unsupported_claims"] = r.get("unsupported_claims")
                    scores["missing_facts"] = r.get("missing_facts")
            for r in ragas:
                if r["id"] == qid and r["system"] == system:
                    scores.update({m: r.get(m) for m in RAGAS_METRICS})
            row["scores"][system] = scores
        rows.append(row)
    return rows


# ==============================================================================
# SECTION 4 - RUN AN EVAL SCRIPT IN THE BACKGROUND
# ==============================================================================

JOBS: dict[str, dict] = {}                     # job id → job info. Lives in memory; cleared when the server restarts.
LOG_LINES = 400                                # Keep only the last 400 printed lines per job


def running_job() -> dict | None:
    """The job that is still running, if any (only one runs at a time)."""
    return next((j for j in JOBS.values() if j["status"] == "running"), None)


def start_job(step: str, set_name: str) -> dict:
    """Start `python3 -m eval.<step> --set <set>` and return its job record right away."""
    job = {"id": uuid.uuid4().hex[:8], "step": step, "set": set_name, "status": "running",
           "returncode": None, "started": datetime.now().isoformat(timespec="seconds"),
           "log": deque(maxlen=LOG_LINES)}
    JOBS[job["id"]] = job

    process = subprocess.Popen(
        [sys.executable, "-m", f"eval.{step}", "--set", set_name],   # step is limited to 4 names by schemas.EvalStep
        cwd=PROJECT_ROOT,                                            # So "eval.<step>" and "src" can be imported
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,            # Errors go into the same log
        text=True, bufsize=1,                                        # Read line by line
        env={**os.environ, "PYTHONUNBUFFERED": "1"},                 # Print each line immediately, not in blocks
    )

    def follow():                              # Runs in a thread: copy each printed line into the job log
        for line in process.stdout:
            job["log"].append(line.rstrip())
        job["returncode"] = process.wait()
        job["status"] = "finished" if job["returncode"] == 0 else "failed"

    threading.Thread(target=follow, daemon=True).start()
    return job


def job_view(job: dict) -> dict:
    """The job as JSON-friendly data (deque → list)."""
    return {**job, "log": list(job["log"])}
