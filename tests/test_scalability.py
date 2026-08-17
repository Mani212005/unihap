import time
import tracemalloc
from pathlib import Path

import pytest

from unihap.core.batch_runner import ConcurrentBatchRunner
from unihap.core.models import ProductRecord
from unihap.layers.l0_ingest.ingest import CatalogIngestor
from unihap.pipeline import UniHAPPipeline

SAMPLE_INPUT = Path("data/raw/unihack_sample_input.csv")
WORKERS = 16


def load_base_records() -> list[ProductRecord]:
    """Load the repository's realistic 1K sample dataset."""
    ingestor = CatalogIngestor()
    return ingestor.parse_file(SAMPLE_INPUT)


def generate_scaled_records(
    base_records: list[ProductRecord],
    target_size: int,
) -> list[ProductRecord]:
    """
    Deterministically expand the realistic sample dataset.

    The original product data is preserved. Only row_id is made unique
    so the generated workload represents distinct processing records.
    """
    if not base_records:
        raise ValueError("Base dataset cannot be empty.")

    if target_size <= 0:
        raise ValueError("Target size must be greater than zero.")

    scaled_records: list[ProductRecord] = []

    for index in range(target_size):
        source = base_records[index % len(base_records)]

        scaled_records.append(
            source.model_copy(
                update={
                    "row_id": f"{source.row_id}_SCAL_{index + 1:06d}",
                }
            )
        )

    return scaled_records


def run_scalability_benchmark(
    records: list[ProductRecord],
) -> tuple[float, float, int, int]:
    """Run the concurrent batch runner and return scalability metrics."""
    pipeline = UniHAPPipeline()
    runner = ConcurrentBatchRunner(max_workers=WORKERS)

    progress_updates: list[tuple[int, int]] = []

    start = time.perf_counter()

    results = runner.run_batch_parallel(
        raw_records=records,
        process_fn=pipeline.process_record,
        progress_callback=lambda completed, total: progress_updates.append(
            (completed, total)
        ),
    )

    elapsed = time.perf_counter() - start

    successful = len(results)
    failed = len(records) - successful
    throughput = successful / max(elapsed, 0.0001)

    return elapsed, throughput, successful, len(progress_updates)


@pytest.mark.scalability
def test_scalability_baseline_1k():
    """Establish the baseline concurrent throughput using 1K realistic records."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    elapsed, throughput, successful, progress_count = run_scalability_benchmark(
        base_records
    )

    failed = len(base_records) - successful

    print("\n--- Scalability Baseline: 1K ---")
    print(f"Input records:       {len(base_records)}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")

    assert successful == len(base_records)
    assert failed == 0
    assert progress_count == len(base_records)


@pytest.mark.scalability
def test_scalability_10k():
    """Measure concurrent throughput on a deterministic 10K workload."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=10_000,
    )

    assert len(records) == 10_000
    assert len({record.row_id for record in records}) == 10_000

    elapsed, throughput, successful, progress_count = run_scalability_benchmark(
        records
    )

    failed = len(records) - successful

    print("\n--- Scalability Test: 10K ---")
    print(f"Input records:       {len(records)}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")

    assert successful == len(records)
    assert failed == 0
    assert progress_count == len(records)


@pytest.mark.scalability
def test_scalability_100k_memory():
    """Measure throughput and Python memory behavior on a 100K workload."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=100_000,
    )

    assert len(records) == 100_000
    assert len({record.row_id for record in records}) == 100_000

    tracemalloc.start()

    try:
        elapsed, throughput, successful, progress_count = (
            run_scalability_benchmark(records)
        )

        current_memory, peak_memory = tracemalloc.get_traced_memory()

    finally:
        tracemalloc.stop()

    failed = len(records) - successful

    peak_memory_mb = peak_memory / (1024 * 1024)
    current_memory_mb = current_memory / (1024 * 1024)

    print("\n--- Scalability Test: 100K + Memory ---")
    print(f"Input records:       {len(records)}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")
    print(f"Current memory:      {current_memory_mb:.2f} MB")
    print(f"Peak traced memory:  {peak_memory_mb:.2f} MB")

    assert successful == len(records)
    assert failed == 0
    assert progress_count == len(records)


@pytest.mark.scalability
def test_scalability_100k_throughput():
    """Measure 100K throughput without memory tracing overhead."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=100_000,
    )

    assert len(records) == 100_000
    assert len({record.row_id for record in records}) == 100_000

    elapsed, throughput, successful, progress_count = (
        run_scalability_benchmark(records)
    )

    failed = len(records) - successful

    print("\n--- Scalability Test: 100K Throughput ---")
    print(f"Input records:       {len(records)}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")

    assert successful == len(records)
    assert failed == 0
    assert progress_count == len(records)


@pytest.mark.scalability
def test_scalability_100k_repeated_runs():
    """Verify throughput and reliability remain stable across repeated 100K workloads."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=100_000,
    )

    assert len(records) == 100_000
    assert len({record.row_id for record in records}) == 100_000

    run_results = []

    for run_number in range(1, 4):
        elapsed, throughput, successful, progress_count = (
            run_scalability_benchmark(records)
        )

        failed = len(records) - successful

        run_results.append(
            {
                "run": run_number,
                "elapsed": elapsed,
                "throughput": throughput,
                "successful": successful,
                "failed": failed,
                "progress": progress_count,
            }
        )

        print(f"\n--- 100K Stability Run {run_number} ---")
        print(f"Input records:       {len(records)}")
        print(f"Successful records:  {successful}")
        print(f"Failed records:      {failed}")
        print(f"Wall time:           {elapsed:.3f}s")
        print(f"Throughput:          {throughput:.2f} records/sec")
        print(f"Progress callbacks:  {progress_count}")

        assert successful == len(records)
        assert failed == 0
        assert progress_count == len(records)

    throughputs = [result["throughput"] for result in run_results]

    min_throughput = min(throughputs)
    max_throughput = max(throughputs)
    average_throughput = sum(throughputs) / len(throughputs)

    variation_pct = (
        (max_throughput - min_throughput)
        / average_throughput
        * 100
    )

    print("\n--- 100K Stability Summary ---")
    print(f"Average throughput:  {average_throughput:.2f} records/sec")
    print(f"Minimum throughput:  {min_throughput:.2f} records/sec")
    print(f"Maximum throughput:  {max_throughput:.2f} records/sec")
    print(f"Throughput variation:{variation_pct:.2f}%")

    # We only require a basic stability bound.
    # The goal is to detect major degradation, not enforce an artificial benchmark.
    assert variation_pct < 20.0


@pytest.mark.scalability
def test_scalability_250k():
    """Measure clean concurrent throughput on a 250K workload."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=250_000,
    )

    assert len(records) == 250_000
    assert len({record.row_id for record in records}) == 250_000

    elapsed, throughput, successful, progress_count = (
        run_scalability_benchmark(records)
    )

    failed = len(records) - successful

    print("\n--- Scalability Test: 250K ---")
    print(f"Input records:       {len(records)}")
    print(f"Unique row IDs:      {len({record.row_id for record in records})}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")

    assert successful == len(records)
    assert failed == 0
    assert progress_count == len(records)

@pytest.mark.scalability
def test_scalability_500k():
    """Measure clean concurrent throughput on a 500K workload."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=500_000,
    )

    assert len(records) == 500_000
    assert len({record.row_id for record in records}) == 500_000

    elapsed, throughput, successful, progress_count = (
        run_scalability_benchmark(records)
    )

    failed = len(records) - successful

    print("\n--- Scalability Test: 500K ---")
    print(f"Input records:       {len(records)}")
    print(f"Unique row IDs:      {len({record.row_id for record in records})}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")

    assert successful == len(records)
    assert failed == 0
    assert progress_count == len(records)


@pytest.mark.scalability
def test_scalability_1m():
    """Measure clean concurrent throughput on a 1M workload."""
    base_records = load_base_records()

    assert len(base_records) == 1000

    records = generate_scaled_records(
        base_records=base_records,
        target_size=1_000_000,
    )

    assert len(records) == 1_000_000
    assert len({record.row_id for record in records}) == 1_000_000

    elapsed, throughput, successful, progress_count = (
        run_scalability_benchmark(records)
    )

    failed = len(records) - successful

    print("\n--- Scalability Test: 1M ---")
    print(f"Input records:       {len(records)}")
    print(f"Unique row IDs:      {len({record.row_id for record in records})}")
    print(f"Successful records:  {successful}")
    print(f"Failed records:      {failed}")
    print(f"Wall time:           {elapsed:.3f}s")
    print(f"Throughput:          {throughput:.2f} records/sec")
    print(f"Progress callbacks:  {progress_count}")

    assert successful == len(records)
    assert failed == 0
    assert progress_count == len(records)
