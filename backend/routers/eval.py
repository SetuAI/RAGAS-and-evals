"""
EVAL.PY — EVALUATION RESULTS AND RUNS

    GET  /api/eval/sets                  → golden sets that have questions, e.g. ["v1"]
    GET  /api/eval/{set}/golden          → the golden-set questions (the UI uses them as examples)
    GET  /api/eval/{set}/summary         → naive vs pipeline averages for every metric found
    GET  /api/eval/{set}/questions       → one merged row per question (answers + all scores)
    POST /api/eval/run                   → start one eval script in the background
    GET  /api/eval/jobs/{job_id}         → status and live log of that script
"""

from fastapi import APIRouter, HTTPException

from backend.schemas import EvalRunRequest, JobOut
from backend.services import eval_service

router = APIRouter(prefix="/eval", tags=["eval"])


def check_set(set_name: str) -> str:
    if set_name not in eval_service.list_sets():
        raise HTTPException(status_code=404, detail=f"Golden set '{set_name}' not found or empty")
    return set_name


@router.get("/sets")
def sets() -> list[str]:
    return eval_service.list_sets()


@router.get("/jobs/{job_id}", response_model=JobOut)
def job(job_id: str) -> dict:
    found = eval_service.JOBS.get(job_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Unknown job (the server may have restarted)")
    return eval_service.job_view(found)


@router.post("/run", response_model=JobOut)
def run(body: EvalRunRequest) -> dict:
    check_set(body.set)
    busy = eval_service.running_job()
    if busy:                                   # One script at a time: they read and write the same files
        raise HTTPException(status_code=409, detail=f"'{busy['step']}' is still running")
    return eval_service.job_view(eval_service.start_job(body.step, body.set))


@router.get("/{set_name}/golden")
def golden(set_name: str) -> list[dict]:
    return eval_service.load_golden(check_set(set_name))


@router.get("/{set_name}/summary")
def summary(set_name: str) -> dict:
    return eval_service.summary(check_set(set_name))


@router.get("/{set_name}/questions")
def questions(set_name: str) -> list[dict]:
    return eval_service.questions(check_set(set_name))
