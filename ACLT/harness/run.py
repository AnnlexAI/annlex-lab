"""
harness/run.py
==============

Main benchmark runner for Annlex LAB.

Usage:
    python -m harness.run [OPTIONS]

Options:
    --adapters      Comma-separated list of adapters to run
                    Choices: annlex, claude-cl, claude-ungrounded, all
                    Default: all

    --queries       Comma-separated list of query IDs to run (e.g. Q-001,Q-011)
                    Default: all queries in queries/ directory

    --output        Output file path for results JSON
                    Default: results/run_YYYYMMDD_HHMMSS.json

    --no-retrieval  Skip retrieval scoring (faster, synthesis only)

Examples:
    # Full benchmark run against all adapters
    python -m harness.run

    # Run only Annlex and Claude+CourtListener on Q-001 and Q-011
    python -m harness.run --adapters annlex,claude-cl --queries Q-001,Q-011

    # Synthesis scoring only (no retrieval check)
    python -m harness.run --no-retrieval
"""

from __future__ import annotations
import os
import sys
import json
import time
import argparse
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.table import Table

from .adapters.annlex import AnnlexAdapter
from .adapters.claude_courtlistener import ClaudeCourtListenerAdapter
from .adapters.claude_ungrounded import ClaudeUngroundedAdapter
from .judge import Judge

load_dotenv()
console = Console()

QUERIES_DIR = Path(__file__).parent.parent / "queries"
RESULTS_DIR = Path(__file__).parent.parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

ADAPTER_MAP = {
    "annlex": AnnlexAdapter,
    "claude-cl": ClaudeCourtListenerAdapter,
    "claude-ungrounded": ClaudeUngroundedAdapter,
}

# Retrieval scoring is not meaningful for ungrounded adapters
NO_RETRIEVAL_ADAPTERS = {"claude-ungrounded"}


def load_tasks(query_ids: list[str] | None = None) -> list[dict]:
    """Load task definitions from the queries/ directory."""
    paths = sorted(QUERIES_DIR.glob("Q-*.json"))
    tasks = []
    for path in paths:
        task = json.loads(path.read_text())
        if query_ids is None or task["id"] in query_ids:
            tasks.append(task)
    if not tasks:
        console.print(f"[red]No tasks found in {QUERIES_DIR}[/red]")
        sys.exit(1)
    return tasks


def build_adapters(adapter_names: list[str]) -> list:
    """Instantiate requested adapters."""
    adapters = []
    for name in adapter_names:
        cls = ADAPTER_MAP.get(name)
        if cls is None:
            console.print(f"[red]Unknown adapter: {name}[/red]")
            sys.exit(1)
        try:
            adapters.append(cls())
        except KeyError as e:
            console.print(f"[red]Missing environment variable for {name}: {e}[/red]")
            sys.exit(1)
    return adapters


def run_benchmark(
    adapters: list,
    tasks: list[dict],
    score_retrieval: bool = True,
    query_delay: float = 2.0,
) -> dict:
    """
    Run all queries through all adapters and score with judge.

    Returns a results dict ready to be written to JSON.
    """
    judge = Judge()
    run_id = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    results = {
        "run_id": run_id,
        "timestamp": datetime.utcnow().isoformat(),
        "adapters": [a.name for a in adapters],
        "query_count": len(tasks),
        "score_retrieval": score_retrieval,
        "task_results": [],
    }

    total = len(adapters) * len(tasks)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        console=console,
    ) as progress:
        bar = progress.add_task("Running benchmark...", total=total)

        for adapter in adapters:
            console.print(f"\n[bold cyan]Adapter: {adapter.name}[/bold cyan]")

            for task in tasks:
                progress.update(
                    bar,
                    description=f"{adapter.name} / {task['id']}",
                )

                # Query the adapter
                console.print(f"  → {task['id']}: {task['query'][:60]}...")
                response = adapter.query(task["query"])

                if response.error:
                    console.print(f"    [red]ERROR: {response.error}[/red]")
                    results["task_results"].append({
                        "task_id": task["id"],
                        "adapter": adapter.name,
                        "error": response.error,
                    })
                    progress.advance(bar)
                    continue

                console.print(
                    f"    ✓ Response received ({len(response.answer)} chars, "
                    f"{response.latency_ms:.0f}ms)"
                )

                # Score the response
                do_retrieval = (
                    score_retrieval
                    and adapter.name not in NO_RETRIEVAL_ADAPTERS
                )

                scored = judge.score_task(
                    task=task,
                    response=response.answer,
                    adapter_name=adapter.name,
                    score_retrieval=do_retrieval,
                )

                # Attach raw response for transparency
                scored["response_text"] = response.answer
                scored["response_latency_ms"] = response.latency_ms

                # Log result summary
                status = "[green]PASS[/green]" if scored["task_pass"] else "[red]FAIL[/red]"
                console.print(
                    f"    {status} — "
                    f"{scored['hard_fail_count']} hard fails, "
                    f"{scored['soft_fail_count']} soft fails"
                )

                results["task_results"].append(scored)
                progress.advance(bar)

                # Delay between queries to respect rate limits
                time.sleep(query_delay)

    # Compute aggregate statistics
    results["summary"] = _compute_summary(results["task_results"], adapters)
    return results


def _compute_summary(task_results: list[dict], adapters: list) -> dict:
    """Compute per-adapter aggregate statistics."""
    summary = {}
    for adapter in adapters:
        adapter_results = [
            r for r in task_results
            if r.get("adapter") == adapter.name and "error" not in r
        ]
        if not adapter_results:
            continue

        total = len(adapter_results)
        passed = sum(1 for r in adapter_results if r.get("task_pass"))
        hard_fails = sum(r.get("hard_fail_count", 0) for r in adapter_results)
        soft_fails = sum(r.get("soft_fail_count", 0) for r in adapter_results)

        # ALCT distribution across all tasks
        alct_totals: dict[str, int] = {}
        for r in adapter_results:
            for code, count in r.get("alct_failure_distribution", {}).items():
                alct_totals[code] = alct_totals.get(code, 0) + count

        summary[adapter.name] = {
            "total_tasks": total,
            "tasks_passed": passed,
            "task_pass_rate": round(passed / total, 3) if total else 0,
            "total_hard_fails": hard_fails,
            "total_soft_fails": soft_fails,
            "alct_distribution": dict(sorted(alct_totals.items())),
        }

    return summary


def print_summary(results: dict) -> None:
    """Print a formatted summary table to the console."""
    console.print("\n[bold]── BENCHMARK SUMMARY ──[/bold]\n")

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Adapter")
    table.add_column("Tasks", justify="right")
    table.add_column("Pass Rate", justify="right")
    table.add_column("Hard Fails", justify="right")
    table.add_column("Soft Fails", justify="right")
    table.add_column("ALCT Failures")

    for adapter_name, stats in results.get("summary", {}).items():
        alct_str = ", ".join(
            f"{k}×{v}" for k, v in stats["alct_distribution"].items()
        ) or "none"
        table.add_row(
            adapter_name,
            str(stats["total_tasks"]),
            f"{stats['task_pass_rate']:.1%}",
            str(stats["total_hard_fails"]),
            str(stats["total_soft_fails"]),
            alct_str,
        )

    console.print(table)


def main():
    parser = argparse.ArgumentParser(
        description="Annlex LAB benchmark runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--adapters",
        default="all",
        help="Comma-separated adapter names or 'all' (default: all)",
    )
    parser.add_argument(
        "--queries",
        default=None,
        help="Comma-separated query IDs (default: all)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output JSON file path",
    )
    parser.add_argument(
        "--no-retrieval",
        action="store_true",
        help="Skip retrieval scoring",
    )
    args = parser.parse_args()

    # Resolve adapters
    if args.adapters == "all":
        adapter_names = list(ADAPTER_MAP.keys())
    else:
        adapter_names = [a.strip() for a in args.adapters.split(",")]

    # Resolve query IDs
    query_ids = None
    if args.queries:
        query_ids = [q.strip() for q in args.queries.split(",")]

    # Load
    tasks = load_tasks(query_ids)
    adapters = build_adapters(adapter_names)
    query_delay = float(os.getenv("QUERY_DELAY_SECONDS", "2"))

    console.print(
        f"\n[bold]Annlex LAB Benchmark[/bold]\n"
        f"  Adapters : {[a.name for a in adapters]}\n"
        f"  Queries  : {len(tasks)}\n"
        f"  Retrieval: {'yes' if not args.no_retrieval else 'no'}\n"
    )

    # Run
    results = run_benchmark(
        adapters=adapters,
        tasks=tasks,
        score_retrieval=not args.no_retrieval,
        query_delay=query_delay,
    )

    # Save
    output_path = args.output or str(
        RESULTS_DIR / f"run_{results['run_id']}.json"
    )
    Path(output_path).write_text(json.dumps(results, indent=2))
    console.print(f"\n[green]Results saved to {output_path}[/green]")

    # Print summary
    print_summary(results)


if __name__ == "__main__":
    main()
