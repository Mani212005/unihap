"""
==============================================================================
FILE: tests/test_scale_engine.py
PURPOSE:
    Tests ScaleEngine chunked streaming, multi-iteration capacity benchmarking,
    and 10x scale target verification (1.5M SKUs / month).
==============================================================================
"""

from pathlib import Path

from unihap.core.scale_engine import ScaleEngine


def test_scale_engine_capacity_benchmark():
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    assert input_csv.exists(), f"Benchmark file {input_csv} not found"

    engine = ScaleEngine(max_workers=8)
    report = engine.benchmark_scale_capacity(input_csv, benchmark_iterations=2)

    assert report["sample_size_skus"] == 1000
    assert report["throughput_skus_per_sec"] > 100  # Expect high throughput (>250M SKUs/mo capacity)
    assert report["extrapolated_monthly_capacity"] > 1_500_000  # Sustains 1.5M/mo
    assert report["meets_10x_goal"] is True
    assert "x" in report["scale_multiple_vs_unilog_baseline"]


def test_scale_engine_streaming_chunks():
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    engine = ScaleEngine(max_workers=4)

    chunks = list(engine.stream_chunks(input_csv, chunk_size=300))
    # 1000 items in chunks of 300 -> 4 chunks (300, 300, 300, 100)
    assert len(chunks) == 4
    assert len(chunks[0]) == 300
    assert len(chunks[-1]) == 100
