"""
==============================================================================
FILE: tests/test_api_benchmark.py
MODULE: FastAPI REST Backend — Ground Truth Benchmark Tests
PURPOSE:
    Exercises GET /api/v1/benchmark/ground-truth against the real
    `BenchmarkEvaluator.evaluate_against_ground_truth`, mirroring Streamlit's Ground
    Truth Benchmark tab (`app.py:419-479`). `data/raw/unihack_expected_output.csv` is
    only 2 real rows (prior deep-audit finding) - the happy-path test asserts that
    smallness is reported honestly (`matched_evaluated_rows`), not hidden behind an
    inflated percentage.
==============================================================================
"""

from unihap.api.routers import benchmark as benchmark_router


def test_get_ground_truth_benchmark_happy_path(client):
    r = client.get("/api/v1/benchmark/ground-truth")
    assert r.status_code == 200
    body = r.json()
    assert body["ground_truth_total_rows"] == 2
    # Neither ground-truth MPN matches this test fixture's 4 faucet SKUs - the endpoint
    # must report that honestly (0 matched, 0% everywhere) rather than raising or
    # dividing by zero.
    assert body["matched_evaluated_rows"] == 0
    for key in (
        "manufacturer_accuracy_pct",
        "department_accuracy_pct",
        "class_accuracy_pct",
        "fine_category_accuracy_pct",
        "invoice_desc_compliance_pct",
        "mobile_desc_compliance_pct",
        "spec_url_coverage_pct",
    ):
        assert body[key] == 0.0


def test_get_ground_truth_benchmark_missing_dataset_returns_404(client, monkeypatch, tmp_path):
    monkeypatch.setattr(benchmark_router, "GROUND_TRUTH_PATH", tmp_path / "does_not_exist.csv")
    r = client.get("/api/v1/benchmark/ground-truth")
    assert r.status_code == 404
