"""
Report Generator — reads all JSON result files from tests/results/ and
produces a comprehensive markdown report.

CLI:
    python -m tests.report --results-dir tests/results/
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RESULTS_DIR = Path(__file__).resolve().parent / "results"


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------

def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(cell))

    def _pad(cells: list[str]) -> str:
        return "| " + " | ".join(c.ljust(col_widths[i]) for i, c in enumerate(cells)) + " |"

    lines = [
        _pad(headers),
        "| " + " | ".join("-" * col_widths[i] for i in range(len(headers))) + " |",
    ]
    for row in rows:
        lines.append(_pad(row))
    return "\n".join(lines)


def _section_latency(data: dict) -> str | None:
    results = data.get("results")
    if not results or data.get("suite") != "latency":
        return None

    rows = []
    for r in results:
        rows.append([
            r.get("label", "—"),
            f"{r.get('avg_latency_ms', 0):.0f}",
            f"{r.get('p50_ms', 0):.0f}",
            f"{r.get('p95_ms', 0):.0f}",
            str(r.get("samples", "—")),
        ])

    md = "## Latency Profile\n\n"
    md += _md_table(["Stage", "Avg (ms)", "p50 (ms)", "p95 (ms)", "Samples"], rows)
    return md


def _section_baseline(data: dict) -> str | None:
    results = data.get("results")
    if not results or data.get("suite") != "baseline":
        return None

    rows = []
    for r in results:
        rows.append([
            r.get("question", "—")[:60],
            f"{r.get('baseline_score', 0):.2f}",
            f"{r.get('memory_score', 0):.2f}",
            f"{r.get('delta', 0):+.2f}",
        ])

    md = "## Baseline vs Memory Comparison\n\n"
    md += _md_table(["Question", "Baseline", "Memory", "Delta"], rows)

    avg_base = sum(r.get("baseline_score", 0) for r in results) / len(results)
    avg_mem = sum(r.get("memory_score", 0) for r in results) / len(results)
    md += f"\n\n**Average baseline:** {avg_base:.2%} · **Average memory:** {avg_mem:.2%} · **Lift:** {avg_mem - avg_base:+.2%}\n"
    return md


def _section_recall(data: dict) -> str | None:
    results = data.get("results")
    if not results or data.get("suite") != "recall":
        return None

    rows = []
    for r in results:
        rows.append([
            r.get("topic", "—"),
            f"{r.get('accuracy', 0):.2%}",
            f"{r.get('latency_ms', 0):.0f}",
            str(r.get("positions_used", "—")),
        ])

    md = "## Recall Quality Curve\n\n"
    md += _md_table(["Topic", "Accuracy", "Latency (ms)", "Positions"], rows)
    return md


def _section_lod_sweep(data: dict) -> str | None:
    results = data.get("results")
    if not results or data.get("suite") != "lod_sweep":
        return None

    rows = []
    for r in results:
        rows.append([
            str(r.get("decay_factor", "—")),
            f"{r.get('avg_accuracy', 0):.2%}",
            f"{r.get('avg_latency_ms', 0):.0f}",
            f"{r.get('avg_positions_used', 0):.0f}",
        ])

    md = "## LOD Parameter Sweep\n\n"
    md += _md_table(["Decay Factor", "Avg Accuracy", "Avg Latency (ms)", "Avg Positions"], rows)
    return md


def _section_compression(data: dict) -> str | None:
    results = data.get("results")
    if not results or data.get("suite") != "compression":
        return None

    rows = []
    for r in results:
        rows.append([
            r.get("topic", "—"),
            str(r.get("seed_tokens", "—")),
            f"{r.get('facts_retained', 0)}/{r.get('facts_total', 0)}",
            f"{r.get('retention_rate', 0):.0%}",
            r.get("seed_preview", "—")[:50],
        ])

    md = "## Compression Quality\n\n"
    md += _md_table(["Topic", "Seed Tokens", "Facts Kept", "Retention", "Seed Preview"], rows)
    md += f"\n\n**Avg retention:** {data.get('avg_retention_rate', 0):.0%}\n"
    return md


def _section_throughput(data: dict) -> str | None:
    results = data.get("results")
    if not results or data.get("suite") != "throughput":
        return None

    rows = []
    for r in results:
        rows.append([
            str(r.get("concurrency", "—")),
            f"{r.get('rps', 0):.2f}",
            f"{r.get('p50_ms', 0):.0f}",
            f"{r.get('p95_ms', 0):.0f}",
            f"{r.get('error_rate', 0):.1%}",
        ])

    md = "## Throughput\n\n"
    md += _md_table(["Concurrency", "RPS", "p50 (ms)", "p95 (ms)", "Error Rate"], rows)
    return md


def _section_tuner(data: dict) -> str | None:
    tuner = data.get("tuner")
    rec = data.get("recommendation")
    if not tuner or not rec:
        return None

    if tuner == "lod_decay_factor":
        md = "## Tuner: LOD Decay Factor\n\n"
        md += f"- **Recommended decay_factor:** {rec.get('decay_factor', '—')}\n"
        md += f"- **Avg accuracy:** {rec.get('avg_accuracy', 0):.2%}\n"
        md += f"- **Avg latency:** {rec.get('avg_latency_ms', 0):.0f} ms\n"
        return md

    if tuner == "position_budget":
        md = "## Tuner: Position Budget\n\n"
        if "min_position_budget" in rec:
            md += f"- **Min budget for target:** {rec['min_position_budget']}\n"
            md += f"- **Avg accuracy at min:** {rec.get('avg_accuracy', 0):.2%}\n"
        else:
            md += f"- {rec.get('message', 'No recommendation')}\n"
        return md

    return None


# ---------------------------------------------------------------------------
# Assembler
# ---------------------------------------------------------------------------

SECTION_RENDERERS = [
    _section_latency,
    _section_baseline,
    _section_recall,
    _section_lod_sweep,
    _section_compression,
    _section_throughput,
    _section_tuner,
]


def _context_is_king_summary(all_data: list[dict]) -> str | None:
    """Compare baseline vs memory scores across all result files."""
    baseline_data = [d for d in all_data if d.get("suite") == "baseline"]
    if not baseline_data:
        return None

    results = []
    for d in baseline_data:
        results.extend(d.get("results", []))

    if not results:
        return None

    base_scores = [r.get("baseline_score", 0) for r in results]
    mem_scores = [r.get("memory_score", 0) for r in results]
    avg_base = sum(base_scores) / len(base_scores)
    avg_mem = sum(mem_scores) / len(mem_scores)

    md = "## Context is King\n\n"
    md += "The KV-cache memory system provides the LLM with compressed contextual knowledge, "
    md += "dramatically improving factual recall.\n\n"
    md += f"| Metric | Score |\n"
    md += f"|--------|-------|\n"
    md += f"| Baseline (no memory) | {avg_base:.2%} |\n"
    md += f"| With memory context  | {avg_mem:.2%} |\n"
    md += f"| **Improvement**      | **{avg_mem - avg_base:+.2%}** |\n"
    return md


def generate_report(results_dir: str) -> str:
    """Read all JSON results and produce a comprehensive markdown report."""
    rdir = Path(results_dir)
    json_files = sorted(rdir.glob("*.json"))

    all_data: list[dict] = []
    for jf in json_files:
        try:
            all_data.append(json.loads(jf.read_text()))
        except (json.JSONDecodeError, OSError):
            continue

    if not all_data:
        return "# KV-Engine Test Report\n\nNo result files found.\n"

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    md_parts: list[str] = [
        f"# KV-Engine Test Report",
        f"",
        f"_Generated: {ts}_",
        f"",
        f"---",
    ]

    king = _context_is_king_summary(all_data)
    if king:
        md_parts.append("")
        md_parts.append(king)

    for data in all_data:
        for renderer in SECTION_RENDERERS:
            section = renderer(data)
            if section:
                md_parts.append("")
                md_parts.append(section)

    md_parts.append("")
    md_parts.append("---")
    md_parts.append(f"_Report covers {len(json_files)} result file(s) from `{rdir}`._\n")

    return "\n".join(md_parts)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="KV-Engine Report Generator")
    parser.add_argument(
        "--results-dir",
        default=str(RESULTS_DIR),
        help="Directory containing JSON result files",
    )
    args = parser.parse_args()

    report = generate_report(args.results_dir)

    out_path = Path(args.results_dir) / "REPORT.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report)
    print(f"Report written to {out_path}")
    print(f"\n{'=' * 60}")
    print(report)


if __name__ == "__main__":
    main()
