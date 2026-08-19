"""
==============================================================================
FILE: src/unihap/api/routers/benchmark.py
MODULE: REST API — Ground Truth Delivery Benchmark
PURPOSE:
    GET /api/v1/benchmark/ground-truth: wraps the same
    `BenchmarkEvaluator.evaluate_against_ground_truth` call Streamlit's Ground Truth
    Benchmark tab makes (`app.py:419-479`) against `data/raw/unihack_expected_output.csv`.
    That ground truth file is only 2 real rows despite docs claiming 200 (prior deep-audit
    finding) - this endpoint reports `matched_evaluated_rows` alongside every percentage
    rather than hiding it, the same honesty mechanism Streamlit's UI already relies on.
    Expanding that ground truth dataset is a separate, still-open captain decision
    (`unihap-audit-roadmap-decision-ground-truth-expansion`) and is not touched here.
==============================================================================
"""

from fastapi import APIRouter, HTTPException, Request

from unihap.api import schemas
from unihap.config import PROJECT_ROOT

GROUND_TRUTH_PATH = PROJECT_ROOT / "data" / "raw" / "unihack_expected_output.csv"

router = APIRouter(prefix="/api/v1/benchmark", tags=["benchmark"])


@router.get("/ground-truth", response_model=schemas.GroundTruthBenchmarkResponse)
def get_ground_truth_benchmark(request: Request) -> schemas.GroundTruthBenchmarkResponse:
    if not GROUND_TRUTH_PATH.exists():
        raise HTTPException(status_code=404, detail="Ground truth dataset is not available on this server.")
    store = request.app.state.store
    report = store.pipeline.evaluator.evaluate_against_ground_truth(store.all(), GROUND_TRUTH_PATH)
    return schemas.GroundTruthBenchmarkResponse(**report)
