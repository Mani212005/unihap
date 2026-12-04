"""
==============================================================================
FILE: src/unihap/cli.py
MODULE: Command Line Interface (CLI)
PURPOSE:
    Provides user-friendly terminal commands using Typer and Rich.
    Supports running the 12-layer pipeline on catalog spreadsheets, launching
    the Streamlit Human-in-the-Loop review dashboard, viewing active system
    configurations, running ground-truth benchmarks, inspecting single MPNs,
    and listing active-learning curation history.

COMMANDS:
    - `unihap run <input_file> [--output <output.csv>]`:
        Executes the 12-layer enrichment pipeline and renders a summary table.
    - `unihap benchmark <input_file> --expected <expected.csv> [--report <report.md>]`:
        Evaluates precision, LOV conformance, and parity against ground truth.
    - `unihap inspect <input_file> --mpn <MPN>`:
        Deep-inspects the 12-layer audit trail and synthesized formats for a single SKU.
    - `unihap curations`:
        Lists persistent active-learning human overrides.
    - `unihap ui`:
        Launches the Streamlit Human-in-the-Loop review queue.
    - `unihap api [--catalog <file>] [--host <host>] [--port <port>]`:
        Launches the FastAPI REST backend (GET/POST /api/v1/products, /metrics) for
        the Next.js HITL review frontend.
    - `unihap mcp [--api-url <url>]`:
        Launches the Model Context Protocol STDIO server for Claude/ChatGPT QA
        auditing, proxying every tool call to a running `unihap api` server.
    - `unihap info`:
        Prints active system configuration, model tiers, and thresholds.
==============================================================================
"""

import json
import subprocess
from pathlib import Path
from typing import List, Optional

import typer
from rich.panel import Panel
from rich.table import Table

from unihap.config import settings
from unihap.core.logging import console
from unihap.layers.l9_validation.validator import QualityValidator
from unihap.pipeline import UniHAPPipeline

app = typer.Typer(
    name="unihap", help="UniHAP - Enterprise Product Intelligence & Attribute Enrichment Pipeline", add_completion=False
)
# Reuses the single stderr-bound Console already established in core/logging.py, rather
# than a second, unguarded stdout-bound instance. commit 6e5eae4 fixed exactly this bug
# class (Rich output leaking onto stdout and corrupting the MCP server's JSON-RPC
# stream) for logging output; this file had a second, separate Console() instance that
# was not covered by that fix - any future `console.print(...)` added inside the `mcp()`
# command, or any code that imported `cli.console` for user feedback, would have silently
# reintroduced it (report.md P2-D).


@app.command()
def run(
    input_file: Path = typer.Argument(..., help="Path to input XLSX or CSV catalog sheet"),
    output_file: Path = typer.Option(None, "--output", "-o", help="Optional output 252-column delivery CSV path"),
):
    """Run the 12-layer UniHAP enrichment pipeline on a product catalog."""
    console.print(
        Panel.fit(
            "[bold cyan]UniHAP 12-Layer Product Intelligence Pipeline[/bold cyan]\n[dim]Evidence-Grounded Catalog Enrichment[/dim]"
        )
    )

    if not input_file.exists():
        console.print(f"[red]Error: Input file '{input_file}' not found.[/red]")
        raise typer.Exit(code=1)

    pipeline = UniHAPPipeline()
    with console.status("[bold green]Executing 12-layer pipeline...[/bold green]"):
        result = pipeline.run(input_file, output_delivery_csv=output_file)

    def _pct(count: int) -> str:
        # A header-only/empty catalog (0 valid rows ingested) is a realistic input, not
        # an adversarial one - previously this crashed with an unhandled ZeroDivisionError
        # instead of reporting a clean result (report.md P1-G).
        if result.total_processed == 0:
            return "N/A"
        return f"{round(count / result.total_processed * 100, 1)}%"

    table = Table(title="Pipeline Execution Summary", show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="dim")
    table.add_column("Value", style="bold")

    table.add_row("Total Processed", str(result.total_processed))
    table.add_row(
        "Auto-Approved (>=85%)",
        f"[green]{result.auto_approved_count} ({_pct(result.auto_approved_count)})[/green]",
    )
    table.add_row(
        "Needs Review (55-84%)",
        f"[yellow]{result.needs_review_count} ({_pct(result.needs_review_count)})[/yellow]",
    )
    table.add_row(
        "Rejected (<55%)",
        f"[red]{result.rejected_count} ({_pct(result.rejected_count)})[/red]",
    )
    table.add_row("Execution Time", f"{result.execution_time_seconds}s")

    console.print(table)


@app.command()
def benchmark(
    input_file: Path = typer.Argument(..., help="Path to input catalog sheet"),
    expected_file: Path = typer.Option(..., "--expected", "-e", help="Path to expected delivery ground-truth CSV"),
    report_file: Optional[Path] = typer.Option(
        None, "--report", "-r", help="Optional output markdown benchmark report path"
    ),
):
    """Evaluate pipeline precision and schema parity against ground-truth delivery data."""
    console.print(Panel.fit("[bold cyan]UniHAP Layer 12 - Ground-Truth Benchmark Evaluator[/bold cyan]"))

    if not input_file.exists():
        console.print(f"[red]Error: Input file '{input_file}' not found.[/red]")
        raise typer.Exit(code=1)
    if not expected_file.exists():
        console.print(f"[red]Error: Expected file '{expected_file}' not found.[/red]")
        raise typer.Exit(code=1)

    pipeline = UniHAPPipeline()
    with console.status("[bold green]Running pipeline & comparing against ground truth...[/bold green]"):
        result = pipeline.run(input_file)
        report = pipeline.evaluator.evaluate_against_ground_truth(result.records, expected_file)

    table = Table(title="Ground-Truth Delivery Benchmark Results", show_header=True, header_style="bold green")
    table.add_column("Evaluation Metric", style="cyan")
    table.add_column("Score / Parity", style="bold")

    table.add_row("Ground Truth Rows Evaluated", str(report["ground_truth_total_rows"]))
    table.add_row("Matched MPN Records", str(report["matched_evaluated_rows"]))
    table.add_row("Manufacturer Accuracy", f"{report['manufacturer_accuracy_pct']}%")
    table.add_row("Department Accuracy", f"{report['department_accuracy_pct']}%")
    table.add_row("Class Accuracy", f"{report['class_accuracy_pct']}%")
    table.add_row("Fine Category Accuracy", f"{report['fine_category_accuracy_pct']}%")
    table.add_row("Invoice Desc (<=40 CAPS) Compliance", f"{report['invoice_desc_compliance_pct']}%")
    table.add_row("Mobile Desc (60-80 chars) Compliance", f"{report['mobile_desc_compliance_pct']}%")
    table.add_row("Spec Source URL Coverage", f"{report['spec_url_coverage_pct']}%")

    console.print(table)

    if report_file:
        md_content = f"""# UniHAP Layer 12 Benchmark Report
Generated on Ground Truth: `{expected_file.name}`

| Evaluation Metric | Parity Score |
|---|---|
| Ground Truth Rows Evaluated | {report["ground_truth_total_rows"]} |
| Matched MPN Records | {report["matched_evaluated_rows"]} |
| Manufacturer Accuracy | {report["manufacturer_accuracy_pct"]}% |
| Department Accuracy | {report["department_accuracy_pct"]}% |
| Class Accuracy | {report["class_accuracy_pct"]}% |
| Fine Category Accuracy | {report["fine_category_accuracy_pct"]}% |
| Invoice Desc (<=40 CAPS) Compliance | {report["invoice_desc_compliance_pct"]}% |
| Mobile Desc Compliance | {report["mobile_desc_compliance_pct"]}% |
| Spec Source URL Coverage | {report["spec_url_coverage_pct"]}% |
"""
        report_file.parent.mkdir(parents=True, exist_ok=True)
        with open(report_file, "w", encoding="utf-8") as f:
            f.write(md_content)
        console.print(f"[green]Saved benchmark markdown report to: {report_file}[/green]")


@app.command()
def inspect(
    input_file: Path = typer.Argument(..., help="Path to input catalog sheet"),
    mpn: str = typer.Option(..., "--mpn", "-m", help="MPN or Part Number to deep inspect"),
):
    """Deep inspect the 12-layer audit trail and extracted attributes for a specific SKU."""
    pipeline = UniHAPPipeline()
    result = pipeline.run(input_file)
    matching = [r for r in result.records if mpn.strip().upper() in r.mpn.upper()]

    if not matching:
        console.print(f"[red]No records found matching MPN '{mpn}'.[/red]")
        raise typer.Exit(code=1)

    rec = matching[0]
    console.print(Panel.fit(f"[bold cyan]Product Deep Inspector - MPN: {rec.mpn}[/bold cyan]"))
    console.print(f"[bold]Canonical Manufacturer:[/bold] {rec.canonical_manufacturer}")
    console.print(f"[bold]Classpath:[/bold] {rec.classification.full_path if rec.classification else 'N/A'}")
    console.print(f"[bold]Spec Source URL:[/bold] {rec.spec_source_url}")
    console.print(
        f"[bold]Overall Confidence:[/bold] {round(rec.overall_confidence * 100, 1)}% ({rec.overall_status.value})"
    )

    console.print("\n[bold magenta]Synthesized Descriptions:[/bold magenta]")
    console.print(f"  • INVOICE_DESC (<=40): {rec.descriptions.invoice_caps}")
    console.print(f"  • MOBILE_DESC: {rec.descriptions.mobile}")
    console.print(f"  • SHORT_DESC: {rec.descriptions.short_title}")

    if rec.attributes:
        table = Table(title="Extracted Attributes & Grounded Evidence Citations", show_header=True)
        table.add_column("Attribute", style="cyan")
        table.add_column("Normalized Value", style="bold")
        table.add_column("In LOV", style="green")
        table.add_column("Evidence Span Quote", style="dim")
        table.add_column("Source Citation URL", style="blue")
        for k, v in rec.attributes.items():
            if v.normalized_value:
                src = v.provenance.source_url if v.provenance else rec.spec_source_url
                table.add_row(
                    k,
                    v.normalized_value,
                    "✅" if v.in_lov else "❌",
                    v.provenance.exact_text_span if v.provenance else "N/A",
                    f"[link={src}]{src}[/link]" if src else "N/A",
                )
        console.print(table)


@app.command()
def graph(
    export_path: Path = typer.Option(
        Path("data/knowledge_graph.cypher"), "--output", "-o", help="Path to write Neo4j Cypher file"
    ),
    sync: bool = typer.Option(
        False, "--sync", help="Attempt direct sync to live Neo4j instance at bolt://localhost:7687"
    ),
    neo4j_uri: str = typer.Option("bolt://localhost:7687", "--uri", help="Neo4j bolt URI"),
    neo4j_user: str = typer.Option("neo4j", "--user", help="Neo4j username"),
    neo4j_password: str = typer.Option("password", "--password", help="Neo4j password"),
):
    """Export the catalog Knowledge Graph to Cypher or sync directly to Neo4j."""
    from unihap.layers.l3_knowledge_graph.neo4j_exporter import Neo4jExporter

    exporter = Neo4jExporter()
    console.print(Panel.fit("[bold cyan]UniHAP Layer 3 - Neo4j Knowledge Graph Exporter[/bold cyan]"))

    exporter.generate_cypher_script(export_path)
    console.print(f"[green]Successfully exported Cypher script to: {export_path}[/green]")

    if sync:
        console.print(f"[yellow]Connecting to live Neo4j instance at {neo4j_uri}...[/yellow]")
        success = exporter.sync_to_live_neo4j(uri=neo4j_uri, user=neo4j_user, password=neo4j_password)
        if success:
            console.print("[bold green]Knowledge Graph successfully synced to live Neo4j instance![/bold green]")
        else:
            console.print(
                "[red]Live Neo4j sync skipped or failed (ensure Neo4j is running and 'neo4j' Python driver is installed).[/red]"
            )


@app.command()
def mcp(
    api_url: str = typer.Option(
        settings.unihap_api_url,
        "--api-url",
        envvar="UNIHAP_API_URL",
        help="Base URL of a running `unihap api` server to proxy MCP tool calls against.",
    ),
):
    """Launch the Model Context Protocol (MCP) STDIO server for Claude / ChatGPT QA auditing.

    Proxies every tool call to a real, already-running `unihap api` server (see
    `unihap api`) so an MCP client sees the exact same catalog data as the web app -
    it never runs its own separate pipeline. Start `unihap api` first.
    """
    from unihap.mcp.server import UniHAPMCPServer

    server = UniHAPMCPServer(api_base_url=api_url)
    server.run_stdio_server()


@app.command()
def api(
    catalog: Optional[Path] = typer.Option(
        None,
        "--catalog",
        "-c",
        help="Path to a catalog dataset to load into the API's product store at startup. "
        "Omit to start with no catalog loaded - evaluators upload their own dataset "
        "from the UI, or hit POST /api/v1/catalog/reset to load the bundled sample.",
    ),
    host: str = typer.Option("0.0.0.0", "--host", help="Bind host"),
    port: int = typer.Option(8000, "--port", "-p", help="Bind port"),
    cors_origin: Optional[List[str]] = typer.Option(
        None,
        "--cors-origin",
        help="Additional allowed CORS origin (repeatable). Defaults to http://localhost:3000.",
    ),
):
    """Launch the FastAPI REST backend for the Next.js HITL review frontend."""
    import uvicorn

    from unihap.api.app import create_app

    if catalog is not None and not catalog.exists():
        console.print(f"[red]Error: Catalog file '{catalog}' not found.[/red]")
        raise typer.Exit(code=1)

    console.print(
        Panel.fit(
            f"[bold cyan]UniHAP REST API - HITL Review Backend[/bold cyan]\n"
            f"[dim]Catalog: {catalog if catalog else 'none loaded - upload a dataset from the UI'}[/dim]\n"
            f"[dim]Listening on http://{host}:{port}[/dim]"
        )
    )

    application = create_app(catalog_file=catalog, cors_origins=cors_origin)
    uvicorn.run(application, host=host, port=port)


@app.command()
def scale_benchmark(
    input_file: Path = typer.Argument(
        Path("data/raw/unihack_sample_input.csv"),
        help="Input catalog file for capacity benchmark",
    ),
    workers: int = typer.Option(16, "--workers", "-w", help="Number of concurrent worker threads"),
):
    """Run 10x scale throughput capacity benchmark (targeting 1.5M SKUs/month)."""
    from unihap.core.scale_engine import ScaleEngine

    engine = ScaleEngine(max_workers=workers)
    console.print(Panel.fit("[bold cyan]UniHAP 10x Scale Throughput & Monthly Capacity Benchmark[/bold cyan]"))

    report = engine.benchmark_scale_capacity(input_file)

    table = Table(title="Throughput & Capacity Metrics", show_header=True)
    table.add_column("Metric", style="cyan")
    table.add_column("Measurement / Extrapolation", style="bold green")
    table.add_column("Target Comparison", style="yellow")

    table.add_row("Sample Size", f"{report['sample_size_skus']:,} SKUs", "Benchmark Test Batch")
    table.add_row("Average Batch Latency", f"{report['avg_latency_seconds']} s", "Multi-Threaded")
    table.add_row(
        "Processing Throughput", f"{report['throughput_skus_per_sec']:,} SKUs / sec", "Required: 0.58 SKUs/sec"
    )
    table.add_row(
        "Extrapolated Hourly Capacity",
        f"{report['throughput_skus_per_hour']:,.0f} SKUs / hour",
        "Required: 2,083 SKUs/hr",
    )
    table.add_row(
        "Extrapolated 30-Day Capacity",
        f"{report['extrapolated_monthly_capacity']:,.0f} SKUs / mo",
        "Target: 1,500,000 SKUs/mo",
    )
    table.add_row("Multiple vs Unilog Baseline (150k)", report["scale_multiple_vs_unilog_baseline"], "Baseline: 1.0x")
    table.add_row("Multiple vs Unilog Target (750k)", report["scale_multiple_vs_unilog_target"], "Target: 1.0x")
    table.add_row(
        "Meets 10x Scale Goal (1.5M/mo)", "✅ YES (PASSED)" if report["meets_10x_goal"] else "❌ NO", "Target: 10.0x"
    )

    console.print(table)


@app.command()
def schema_org(
    mpn: str = typer.Option(..., "--mpn", "-m", help="Product MPN to export as Schema.org JSON-LD"),
    catalog: Path = typer.Option(
        Path("data/raw/unihack_sample_input.csv"),
        "--catalog",
        "-c",
        help="Path to catalog input dataset",
    ),
):
    """Export W3C-compliant Schema.org Product JSON-LD for a given SKU."""
    from unihap.core.schema_org import SchemaOrgExporter

    pipeline = UniHAPPipeline()
    result = pipeline.run(catalog)
    matching = [r for r in result.records if r.mpn.lower() == mpn.lower()]
    if not matching:
        console.print(f"[red]MPN '{mpn}' not found in catalog.[/red]")
        raise typer.Exit(code=1)

    rec = matching[0]
    jsonld_str = SchemaOrgExporter.to_jsonld_string(rec)
    console.print(Panel.fit(f"[bold cyan]Schema.org Product JSON-LD - MPN: {rec.mpn}[/bold cyan]"))
    console.print(jsonld_str)


@app.command()
def curations():
    """List persistent active-learning human overrides."""
    pipeline = UniHAPPipeline()
    corrections = pipeline.curation_store.list_all_corrections()
    console.print(Panel.fit(f"[bold cyan]Persistent Human Curation Log ({len(corrections)} entries)[/bold cyan]"))
    if not corrections:
        console.print("[dim]No human overrides recorded yet. Use the Streamlit UI to apply corrections.[/dim]")
        return

    table = Table(show_header=True, header_style="bold green")
    table.add_column("Timestamp", style="dim")
    table.add_column("MPN", style="cyan")
    table.add_column("Manufacturer", style="bold")
    table.add_column("Corrections", style="yellow")
    table.add_column("Reviewer", style="green")

    for c in corrections:
        table.add_row(
            c.get("timestamp", "")[:19],
            c.get("mpn", ""),
            c.get("manufacturer", ""),
            json.dumps(c.get("corrections", {})),
            c.get("reviewer", ""),
        )

    console.print(table)


@app.command()
def download_real_dataset(
    source: str = typer.Option(
        "huggingface_pricerunner", "--source", "-s", help="Open dataset source key (e.g. huggingface_pricerunner)"
    ),
    output: Path = typer.Option(
        Path("data/raw/real_world_products.csv"), "--output", "-o", help="Output file path for standardized CSV"
    ),
    max_rows: Optional[int] = typer.Option(
        None, "--max-rows", "-n", help="Maximum number of rows to download and standardize"
    ),
):
    """Download and standardize a genuine real-world e-commerce product dataset."""
    from unihap.core.dataset_loader import RealWorldDatasetLoader

    console.print(Panel.fit(f"[bold cyan]Downloading Real-World Dataset: {source}[/bold cyan]"))
    out_file = RealWorldDatasetLoader.download_open_dataset(source_key=source, target_path=output, max_rows=max_rows)
    console.print(f"[bold green]Successfully saved standardized real dataset to: {out_file}[/bold green]")


@app.command()
def syndicate(
    channel: str = typer.Option(
        "amazon", "--channel", "-c", help="Target marketplace channel: amazon, quick_commerce, b2b, d2c, all"
    ),
    mpn: str = typer.Option(..., "--mpn", "-m", help="Product MPN to syndicate"),
    catalog: Path = typer.Option(Path("data/raw/unihack_sample_input.csv"), "--catalog", help="Input catalog file"),
):
    """Generate channel-tailored e-commerce syndication payloads (Amazon, Quick-Com, B2B, D2C)."""
    from unihap.core.syndication import ChannelSyndicator

    pipeline = UniHAPPipeline()
    result = pipeline.run(catalog)
    matching = [r for r in result.records if mpn.lower() in r.mpn.lower()]
    if not matching:
        console.print(f"[red]MPN '{mpn}' not found in catalog.[/red]")
        raise typer.Exit(code=1)

    rec = matching[0]
    ch = channel.lower().strip()
    console.print(
        Panel.fit(f"[bold cyan]Omnichannel Content Syndication - Channel: {ch.upper()} | MPN: {rec.mpn}[/bold cyan]")
    )

    if ch in ("amazon", "amz"):
        payload = ChannelSyndicator.to_amazon_payload(rec)
    elif ch in ("quick_commerce", "quick", "blinkit", "instamart"):
        payload = ChannelSyndicator.to_quick_commerce_payload(rec)
    elif ch in ("b2b", "industrial", "grainger"):
        payload = ChannelSyndicator.to_b2b_industrial_payload(rec)
    elif ch in ("d2c", "shopify", "store"):
        payload = ChannelSyndicator.to_d2c_shopify_payload(rec)
    elif ch == "all":
        payload = ChannelSyndicator.to_all_channels(rec)
    else:
        console.print(f"[red]Unknown channel '{channel}'. Choose from: amazon, quick_commerce, b2b, d2c, all[/red]")
        raise typer.Exit(code=1)

    console.print(json.dumps(payload, indent=2))


@app.command()
def ui():
    """Launch the Streamlit Human-in-the-Loop Review Dashboard."""
    ui_path = Path(__file__).parent / "ui" / "app.py"
    console.print(f"[bold cyan]Launching UniHAP Streamlit Dashboard from: {ui_path}[/bold cyan]")
    subprocess.run(["streamlit", "run", str(ui_path)])


@app.command()
def info():
    """Display active pipeline architecture, LLM cascade, and configurations."""
    validator = QualityValidator()
    console.print(
        Panel(
            f"[bold]UniHAP Pipeline Configuration[/bold]\n\n"
            f"• [cyan]Environment:[/cyan] {settings.unihap_env}\n"
            f"• [cyan]Python Runtime:[/cyan] uv (Python 3.11+)\n"
            f"• [cyan]Groq LLM Primary:[/cyan] {settings.groq_model}\n"
            f"• [cyan]Groq Fallbacks:[/cyan] {', '.join(settings.groq_fallback_models)}\n"
            f"• [cyan]Local LLM Tier:[/cyan] {settings.ollama_model} ({settings.ollama_base_url})\n"
            f"• [cyan]Embeddings:[/cyan] {settings.embedding_model_name}\n"
            f"• [cyan]Auto-Approve Threshold:[/cyan] {validator.auto_thresh * 100:.0f}%\n"
            f"• [cyan]Review Threshold:[/cyan] {validator.review_thresh * 100:.0f}%",
            title="UniHAP System Info",
            border_style="blue",
        )
    )


if __name__ == "__main__":
    app()
