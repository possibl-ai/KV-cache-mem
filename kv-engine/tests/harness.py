"""
KV-Engine test harness — CLI entry point.

Usage:
    python -m tests.harness --api-url http://localhost:9090 --suite all
    python -m tests.harness --api-url http://localhost:9090 --suite latency
    python -m tests.harness --api-url http://localhost:9090 --suite baseline
    python -m tests.harness --api-url http://localhost:9090 --suite recall
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from tests.suites import baseline, latency, recall

RESULTS_DIR = Path(__file__).resolve().parent / "results"
SUITE_RUNNERS = {
    "latency": latency.run,
    "baseline": baseline.run,
    "recall": recall.run,
}
VALID_SUITES = list(SUITE_RUNNERS.keys()) + ["all"]


def _run_suite(name: str, api_url: str) -> dict:
    print(f"\n{'=' * 60}")
    print(f"  Running suite: {name}")
    print(f"{'=' * 60}")
    t0 = time.monotonic()
    result = SUITE_RUNNERS[name](api_url)
    elapsed = time.monotonic() - t0
    result["elapsed_seconds"] = round(elapsed, 2)
    print(f"  Completed {name} in {elapsed:.1f}s")
    return result


def _save_results(results: dict, tag: str) -> tuple[Path, Path]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    stem = f"{ts}_{tag}"

    json_path = RESULTS_DIR / f"{stem}.json"
    md_path = RESULTS_DIR / f"{stem}.md"

    json_path.write_text(json.dumps(results, indent=2, default=str))
    md_path.write_text(_render_markdown(results))

    return json_path, md_path


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------

def _render_markdown(results: dict) -> str:
    lines: list[str] = [
        f"# KV-Engine Test Results",
        f"",
        f"**Timestamp:** {results.get('timestamp', 'N/A')}  ",
        f"**API URL:** {results.get('api_url', 'N/A')}  ",
        f"**Suites run:** {', '.join(results.get('suites_run', []))}",
        "",
    ]

    for name, data in results.get("suite_results", {}).items():
        lines.append(f"---")
        lines.append(f"## {name.title()} Suite")
        lines.append(f"")
        lines.append(f"*Elapsed: {data.get('elapsed_seconds', '?')}s*")
        lines.append("")

        if name == "latency":
            _render_latency(lines, data)
        elif name == "baseline":
            _render_baseline(lines, data)
        elif name == "recall":
            _render_recall(lines, data)

    return "\n".join(lines) + "\n"


def _render_latency(lines: list[str], data: dict) -> None:
    lines.append(f"Requests: {data.get('num_requests', '?')} | "
                 f"Memories written: {data.get('memories_written', '?')}")
    lines.append("")

    total = data.get("total_elapsed", {})
    lines.append(f"**End-to-end:** p50={total.get('p50')}ms  "
                 f"p95={total.get('p95')}ms  max={total.get('max')}ms")
    lines.append("")

    lines.append("| Stage | p50 (ms) | p95 (ms) | max (ms) | mean (ms) |")
    lines.append("|-------|----------|----------|----------|-----------|")
    for stage, stats in data.get("stage_stats", {}).items():
        lines.append(
            f"| {stage} | {stats['p50']} | {stats['p95']} "
            f"| {stats['max']} | {stats['mean']} |"
        )
    lines.append("")


def _render_baseline(lines: list[str], data: dict) -> None:
    lines.append(f"Questions: {data.get('total_questions', '?')}")
    lines.append(f"Baseline avg score: **{data.get('baseline_avg_score', '?')}**  ")
    lines.append(f"Memory avg score: **{data.get('memory_avg_score', '?')}**  ")
    lines.append(f"Improvement: **{data.get('improvement_avg', '?')}**")
    lines.append("")

    lines.append("| Question | Baseline | Memory | Delta |")
    lines.append("|----------|----------|--------|-------|")
    for c in data.get("comparisons", []):
        q_short = c["question"][:60] + ("..." if len(c["question"]) > 60 else "")
        lines.append(
            f"| {q_short} | {c['baseline_score']} | {c['memory_score']} "
            f"| {c['improvement']:+.3f} |"
        )
    lines.append("")


def _render_recall(lines: list[str], data: dict) -> None:
    lines.append(f"Questions: {data.get('total_questions', '?')}  ")
    lines.append(f"Position budgets tested: {data.get('position_budgets', [])}")
    lines.append("")

    lines.append("| Budget | Avg Score | Perfect Recall | Hallucinations |")
    lines.append("|--------|-----------|----------------|----------------|")
    for budget, stats in data.get("accuracy_curve", {}).items():
        lines.append(
            f"| {budget} | {stats['avg_score']} "
            f"| {stats['perfect_recall']}/{stats['total_questions']} "
            f"| {stats['hallucination_count']} |"
        )
    lines.append("")


# ---------------------------------------------------------------------------
# Terminal summary
# ---------------------------------------------------------------------------

def _print_summary(results: dict) -> None:
    print(f"\n{'=' * 60}")
    print("  SUMMARY")
    print(f"{'=' * 60}")

    for name, data in results.get("suite_results", {}).items():
        print(f"\n  [{name.upper()}]  ({data.get('elapsed_seconds', '?')}s)")

        if name == "latency":
            total = data.get("total_elapsed", {})
            print(f"    End-to-end p50={total.get('p50')}ms  "
                  f"p95={total.get('p95')}ms  max={total.get('max')}ms")
            for stage, stats in data.get("stage_stats", {}).items():
                print(f"    {stage:20s}  p50={stats['p50']:>8.1f}ms  "
                      f"p95={stats['p95']:>8.1f}ms")

        elif name == "baseline":
            print(f"    Baseline avg: {data.get('baseline_avg_score')}")
            print(f"    Memory avg:   {data.get('memory_avg_score')}")
            print(f"    Improvement:  {data.get('improvement_avg'):+.3f}")

        elif name == "recall":
            curve = data.get("accuracy_curve", {})
            for budget, stats in curve.items():
                perfect = stats["perfect_recall"]
                total = stats["total_questions"]
                print(f"    budget={budget:>5}  score={stats['avg_score']:.3f}  "
                      f"perfect={perfect}/{total}  "
                      f"hallucinations={stats['hallucination_count']}")

    print()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="KV-Engine integration test harness",
    )
    parser.add_argument(
        "--api-url",
        required=True,
        help="Base URL of the KV-Engine API (e.g. http://localhost:9090)",
    )
    parser.add_argument(
        "--suite",
        default="all",
        choices=VALID_SUITES,
        help="Which test suite to run (default: all)",
    )
    args = parser.parse_args()

    suites_to_run = list(SUITE_RUNNERS.keys()) if args.suite == "all" else [args.suite]

    results: dict = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "api_url": args.api_url,
        "suites_run": suites_to_run,
        "suite_results": {},
    }

    failed = False
    for name in suites_to_run:
        try:
            results["suite_results"][name] = _run_suite(name, args.api_url)
        except Exception as exc:
            print(f"\n  ERROR in {name}: {exc}", file=sys.stderr)
            results["suite_results"][name] = {
                "suite": name,
                "error": str(exc),
                "elapsed_seconds": 0,
            }
            failed = True

    tag = args.suite
    json_path, md_path = _save_results(results, tag)

    _print_summary(results)

    print(f"  Results saved:")
    print(f"    JSON: {json_path}")
    print(f"    MD:   {md_path}")
    print()

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
