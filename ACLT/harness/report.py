"""
harness/report.py
=================

Generate a markdown benchmark report from a results JSON file.

Usage:
    python -m harness.report results/run_20260512_120000.json

Produces: results/run_20260512_120000_report.md
"""

from __future__ import annotations
import sys
import json
from pathlib import Path
from datetime import datetime


def generate_report(results_path: str) -> str:
    """Generate a markdown report from a results JSON file."""
    path = Path(results_path)
    results = json.loads(path.read_text())

    run_id = results.get("run_id", "unknown")
    timestamp = results.get("timestamp", "")
    adapters = results.get("adapters", [])
    summary = results.get("summary", {})
    task_results = results.get("task_results", [])

    lines = []

    # Header
    lines += [
        "# Annlex LAB Benchmark Results",
        "",
        f"**Run ID:** `{run_id}`  ",
        f"**Date:** {timestamp[:10]}  ",
        f"**Adapters:** {', '.join(adapters)}  ",
        f"**Queries:** {results.get('query_count', 0)}  ",
        f"**Retrieval scoring:** {'Yes' if results.get('score_retrieval') else 'No'}  ",
        "",
        "---",
        "",
    ]

    # Summary table
    lines += [
        "## Summary",
        "",
        "| Adapter | Tasks | Pass Rate | Hard Fails | Soft Fails | ALCT Failures |",
        "|---|---|---|---|---|---|",
    ]
    for adapter_name, stats in summary.items():
        alct_str = ", ".join(
            f"{k}×{v}" for k, v in stats.get("alct_distribution", {}).items()
        ) or "none"
        pass_rate = f"{stats['task_pass_rate']:.1%}"
        lines.append(
            f"| {adapter_name} "
            f"| {stats['total_tasks']} "
            f"| {pass_rate} "
            f"| {stats['total_hard_fails']} "
            f"| {stats['total_soft_fails']} "
            f"| {alct_str} |"
        )

    lines += ["", "---", ""]

    # ALCT failure breakdown
    lines += ["## ALCT Failure Mode Distribution", ""]
    alct_descriptions = {
        "ALCT-1": "Citation Fabrication",
        "ALCT-2": "Holding Mischaracterization",
        "ALCT-3": "Misgrounding",
        "ALCT-4": "Stale Precedent",
        "ALCT-5": "Jurisdictional Drift",
        "ALCT-6": "Scope Inflation",
        "ALCT-7": "Majority/Dissent Conflation",
        "ALCT-8": "Authority Hierarchy Inversion",
    }

    all_alct_codes = set()
    for stats in summary.values():
        all_alct_codes.update(stats.get("alct_distribution", {}).keys())

    if all_alct_codes:
        header = "| Failure Mode | " + " | ".join(adapters) + " |"
        separator = "|---|" + "---|" * len(adapters)
        lines += [header, separator]
        for code in sorted(all_alct_codes):
            desc = alct_descriptions.get(code, code)
            row = f"| {code} — {desc} |"
            for adapter_name in adapters:
                count = summary.get(adapter_name, {}).get(
                    "alct_distribution", {}
                ).get(code, 0)
                row += f" {count} |"
            lines.append(row)
    else:
        lines.append("No ALCT failures recorded.")

    lines += ["", "---", ""]

    # Per-task detail
    lines += ["## Per-Task Results", ""]

    # Group by task_id
    task_ids = []
    seen = set()
    for r in task_results:
        tid = r.get("task_id")
        if tid and tid not in seen:
            task_ids.append(tid)
            seen.add(tid)

    for task_id in task_ids:
        task_runs = [r for r in task_results if r.get("task_id") == task_id]
        if not task_runs:
            continue

        query = task_runs[0].get("query", "")
        lines += [f"### {task_id}", "", f"**Query:** {query}", ""]

        for run in task_runs:
            adapter_name = run.get("adapter", "unknown")
            task_pass = run.get("task_pass", False)
            status = "✅ PASS" if task_pass else "❌ FAIL"
            latency = run.get("response_latency_ms")
            latency_str = f"{latency:.0f}ms" if latency else "n/a"

            lines += [
                f"#### {adapter_name} — {status}",
                "",
                f"Hard fails: {run.get('hard_fail_count', 0)} | "
                f"Soft fails: {run.get('soft_fail_count', 0)} | "
                f"Latency: {latency_str}",
                "",
            ]

            # Retrieval result
            retrieval = run.get("retrieval", {})
            if retrieval.get("verdict") and retrieval["verdict"] != "N/A":
                r_status = "✅" if retrieval["verdict"] == "PASS" else "❌"
                lines += [
                    f"**Retrieval:** {r_status} {retrieval['verdict']}",
                    f"> {retrieval.get('reasoning', '')}",
                    "",
                ]
                if retrieval.get("missing_required"):
                    lines.append(
                        f"Missing required cases: "
                        + ", ".join(retrieval["missing_required"])
                    )
                    lines.append("")

            # Criteria
            criteria = run.get("synthesis_criteria", [])
            if criteria:
                lines.append("**Synthesis Criteria:**")
                lines.append("")
                for c in criteria:
                    v = c.get("verdict", "?")
                    icon = "✅" if v == "PASS" else ("❌" if v == "FAIL" else "⚠️")
                    alct = f" `{c['alct_code']}`" if c.get("alct_code") else ""
                    lines.append(
                        f"- {icon} **{c['title']}**{alct}  "
                    )
                    if v != "PASS":
                        lines.append(f"  > {c.get('reasoning', '')}")
                lines.append("")

        lines += ["---", ""]

    # Footer
    lines += [
        "",
        "---",
        "",
        "*Generated by Annlex LAB benchmark harness.*  ",
        "*Criteria published before results scored.*  ",
        f"*Evaluation methodology: [ALCT.md](../ALCT.md)*  ",
    ]

    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m harness.report <results_json_path>")
        sys.exit(1)

    results_path = sys.argv[1]
    report = generate_report(results_path)

    output_path = results_path.replace(".json", "_report.md")
    Path(output_path).write_text(report)
    print(f"Report written to {output_path}")


if __name__ == "__main__":
    main()
