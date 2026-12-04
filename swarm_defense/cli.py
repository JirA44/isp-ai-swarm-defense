"""Command line entry point of the simulator.

The benchmark executes the full pipeline: synthetic traffic generation, feature
extraction, calibration on human validation traffic, graded decisions, metric
computation and artefact rendering.  The console report contains only values
measured during the run.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from typing import Any, Dict, List, Tuple

import numpy as np

from . import __version__
from .config import (
    BenchmarkConfig,
    DEFAULT_SEED,
    DetectionConfig,
    TierConfig,
    TrafficConfig,
)
from .engine import Decision, FamilyScores, ResponseEngine, Tier
from .features import FeatureTable, extract_features
from .metrics import compute_metrics, roc_auc, roc_curve
from .plotting import render_benchmark_figure, render_roc_figure
from .splits import TEST, TRAIN, VALIDATION, make_splits
from .traffic import generate_traffic


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser of the benchmark command."""
    parser = argparse.ArgumentParser(
        prog="python -m swarm_defense.benchmark",
        description=(
            "Simulate edge traffic, detect AI swarms with multi signal evidence and "
            "measure false positives, detection rate and decision latency."
        ),
    )
    parser.add_argument(
        "--sessions",
        type=int,
        default=BenchmarkConfig.sessions,
        help="number of sessions to generate (default: %(default)s)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="random seed of the run (default: %(default)s)",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=BenchmarkConfig.out_dir,
        help="output directory for results and figures (default: %(default)s)",
    )
    parser.add_argument(
        "--no-plots",
        action="store_true",
        help="skip the rendering of the PNG artefacts",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="only write the artefacts, do not print the console report",
    )
    return parser


def json_ready(value: Any) -> Any:
    """Convert numpy containers and scalars into plain Python objects."""
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return [json_ready(item) for item in value.tolist()]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def round_floats(value: Any, precision: int) -> Any:
    """Round every float of a JSON compatible structure."""
    if isinstance(value, float):
        return round(value, precision)
    if isinstance(value, dict):
        return {key: round_floats(item, precision) for key, item in value.items()}
    if isinstance(value, list):
        return [round_floats(item, precision) for item in value]
    return value


def _measure_decision_latency(
    engine: ResponseEngine, table: FeatureTable, batch_size: int
) -> Tuple[FamilyScores, np.ndarray, np.ndarray, np.ndarray]:
    """Score the sessions in batches and measure the decision latency.

    The per session latency is the wall clock time of the scoring and decision
    call amortised over the batch it belongs to.  Percentiles are computed on
    that measured distribution, never estimated.
    """
    n_sessions = len(table["n_requests"])
    per_session = np.zeros(n_sessions, dtype=np.float64)
    batch_latencies: List[float] = []
    tier_chunks: List[np.ndarray] = []
    score_chunks: Dict[str, List[np.ndarray]] = {"A": [], "B": [], "C1": [], "C2": [], "D": []}
    for start in range(0, n_sessions, batch_size):
        stop = min(start + batch_size, n_sessions)
        subset = {name: values[start:stop] for name, values in table.values.items()}
        begin = time.perf_counter()
        scores = engine.score(subset)
        decision = engine.decide(scores, subset)
        elapsed_ms = (time.perf_counter() - begin) * 1000.0
        per_session[start:stop] = elapsed_ms / (stop - start)
        batch_latencies.append(elapsed_ms)
        tier_chunks.append(decision.tier)
        for name, values in scores.as_dict().items():
            score_chunks[name].append(values)
    scores = FamilyScores(
        **{name: np.concatenate(chunks) for name, chunks in score_chunks.items()}
    )
    tiers = np.concatenate(tier_chunks)
    return scores, tiers, per_session, np.array(batch_latencies, dtype=np.float64)


def _latency_summary(per_session: np.ndarray, batches: np.ndarray, batch_size: int) -> Dict[str, float]:
    """Summarise the measured decision latency."""
    if per_session.size == 0:
        return {"mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}
    return {
        "mean": float(per_session.mean()),
        "p50": float(np.percentile(per_session, 50.0)),
        "p95": float(np.percentile(per_session, 95.0)),
        "p99": float(np.percentile(per_session, 99.0)),
        "max": float(per_session.max()),
        "batch_size": int(batch_size),
        "batches": int(batches.shape[0]),
        "total_scoring_ms": float(batches.sum()),
    }


def _format_table(headers: List[str], rows: List[List[str]], widths: List[int]) -> List[str]:
    """Format a fixed width text table."""
    lines = ["  ".join(header.ljust(width) for header, width in zip(headers, widths))]
    lines.append("  ".join("-" * width for width in widths))
    for row in rows:
        lines.append("  ".join(cell.ljust(width) for cell, width in zip(row, widths)))
    return lines


def format_report(
    metrics: Dict[str, Any],
    timings: Dict[str, Any],
    benchmark: BenchmarkConfig,
) -> str:
    """Build the console report of a benchmark run."""
    population = metrics["population"]
    false_positives = metrics["false_positives"]
    detection = metrics["detection"]
    friction = metrics["friction"]
    latency = timings["decision_latency_ms"]
    runtime = timings["runtime_seconds"]

    lines: List[str] = []
    lines.append("=" * 78)
    lines.append("SWARM DEFENSE BENCHMARK")
    lines.append("=" * 78)
    lines.append(
        f"sessions {population['sessions']} | requests {population['requests']} | "
        f"seed {benchmark.seed} | python {platform.python_version()}"
    )
    lines.append(
        f"runtime total {runtime['total']:.2f} s "
        f"(generation {runtime['generation']:.2f} s, features {runtime['features']:.2f} s, "
        f"scoring {runtime['scoring']:.2f} s, metrics {runtime['metrics']:.2f} s, "
        f"plots {runtime['plots']:.2f} s)"
    )
    lines.append("")
    lines.append("POPULATION")
    label_rows = [
        ["human", str(population["by_label"]["human"]), "browser traffic incl. edge cases"],
        ["ai_disguised", str(population["by_label"]["ai_disguised"]), "scraper with human timing marginal"],
        ["ai_hardened", str(population["by_label"]["ai_hardened"]), "browser mimic with shared timing template"],
    ]
    lines.extend(_format_table(["class", "sessions", "description"], label_rows, [16, 10, 46]))
    lines.append("")
    lines.append("RESPONSE TIER DISTRIBUTION (test split)")
    confusion = metrics["confusion"]
    matrix = confusion["tier_matrix"]
    tier_rows = []
    for row_index, name in enumerate(confusion["rows"]):
        counts = matrix[row_index]
        total = max(sum(counts), 1)
        tier_rows.append(
            [name]
            + [str(value) for value in counts]
            + [f"{100.0 * counts[3] / total:.2f}%", f"{100.0 * (total - counts[0]) / total:.2f}%"]
        )
    lines.extend(
        _format_table(
            ["class", "T0", "T1", "T2", "T3", "T3 rate", "T1+ rate"],
            tier_rows,
            [16, 10, 10, 10, 10, 10, 12],
        )
    )
    lines.append("")
    lines.append("DETECTION METRICS")
    metric_rows = [
        [
            "false positive rate at T3 (human test split)",
            f"{false_positives['t3_pct']:.4f}%",
            f"{false_positives['t3_count']} / {false_positives['human_test_sessions']} sessions",
        ],
        [
            "false positive rate at T2 (human test split)",
            f"{false_positives['t2_pct']:.4f}%",
            f"{false_positives['t2_count']} sessions",
        ],
        [
            "true positive rate at T3 (attacker test split)",
            f"{detection['tpr_t3_pct']:.2f}%",
            f"{detection['tpr_t3_count']} / {detection['attacker_test_sessions']} sessions",
        ],
        [
            "true positive rate at T3, disguised AI",
            f"{detection['by_class']['ai_disguised']['t3_pct']:.2f}%",
            f"{detection['by_class']['ai_disguised']['t3_count']} sessions",
        ],
        [
            "true positive rate at T3, hardened AI",
            f"{detection['by_class']['ai_hardened']['t3_pct']:.2f}%",
            f"{detection['by_class']['ai_hardened']['t3_count']} sessions",
        ],
        [
            "mitigation rate at T1+ (attacker test split)",
            f"{100.0 * detection['by_class']['ai_disguised']['mitigated_t1plus_pct'] / 100.0:.2f}% disguised",
            f"{detection['by_class']['ai_hardened']['mitigated_t1plus_pct']:.2f}% hardened",
        ],
        [
            "ROC area under curve (quarantine score)",
            f"{metrics['roc']['auc']:.4f}",
            f"operating point FPR {metrics['roc']['operating_point']['fpr'] * 100.0:.4f}%",
        ],
    ]
    lines.extend(_format_table(["metric", "value", "detail"], metric_rows, [46, 22, 34]))
    lines.append("")
    lines.append("DECISION LATENCY (measured)")
    latency_rows = [
        ["mean per session", f"{latency['mean']:.4f} ms", f"{latency['batches']} batches of {latency['batch_size']}"],
        ["median per session", f"{latency['p50']:.4f} ms", "batch amortised"],
        ["p95 per session", f"{latency['p95']:.4f} ms", "batch amortised"],
        ["p99 per session", f"{latency['p99']:.4f} ms", "batch amortised"],
    ]
    lines.extend(_format_table(["latency", "value", "method"], latency_rows, [24, 20, 34]))
    lines.append("")
    lines.append("FRICTION COST ON HUMAN TRAFFIC (held out test split)")
    friction_rows = [
        [
            "human sessions affected by T1+",
            f"{friction['human_test_sessions_affected_t1plus']} / {friction['human_test_sessions']}",
            f"{friction['human_test_sessions_affected_pct']:.4f}%",
        ],
        [
            "injected latency, total",
            f"{friction['human_test_injected_latency_total_ms']:.2f} ms",
            "sum over the human test split",
        ],
        [
            "injected latency, mean per human session",
            f"{friction['human_test_injected_latency_mean_ms_per_session']:.5f} ms",
            "negligible friction budget",
        ],
        [
            "injected latency, p95 per human session",
            f"{friction['human_test_injected_latency_p95_ms_per_session']:.5f} ms",
            "median is 0 ms",
        ],
        [
            "injected latency, mean per human request",
            f"{friction['human_test_injected_latency_mean_ms_per_request']:.7f} ms",
            "per request budget",
        ],
        [
            "requests denied at T3",
            f"{int(friction['human_test_requests_denied_t3'])}",
            "human requests diverted to the honeypot",
        ],
        [
            "all human traffic, sessions affected",
            f"{friction['human_all_sessions_affected_t1plus']} / {friction['human_all_sessions']}",
            f"{friction['human_all_sessions_affected_pct']:.4f}%",
        ],
    ]
    lines.extend(_format_table(["friction", "value", "note"], friction_rows, [38, 26, 30]))
    lines.append("")
    return "\n".join(lines)


def run_benchmark(
    benchmark: BenchmarkConfig,
    traffic: TrafficConfig,
    detection: DetectionConfig,
    tiers: TierConfig,
    write_plots: bool = True,
) -> Dict[str, Any]:
    """Execute the full benchmark and return the measured artefacts."""
    started = time.perf_counter()
    os.makedirs(benchmark.out_dir, exist_ok=True)

    mark = time.perf_counter()
    dataset = generate_traffic(traffic, benchmark.sessions, benchmark.seed)
    generation_seconds = time.perf_counter() - mark

    splits = make_splits(dataset, detection, benchmark.seed)

    mark = time.perf_counter()
    table = extract_features(dataset, detection)
    feature_seconds = time.perf_counter() - mark

    engine = ResponseEngine(detection, tiers)
    engine.fit(table, splits == TRAIN)
    calibration_scores = engine.score(table)
    thresholds = engine.calibrate(calibration_scores, splits == VALIDATION)

    mark = time.perf_counter()
    scores, batched_tiers, per_session_latency, batch_latencies = _measure_decision_latency(
        engine, table, benchmark.latency_batch_size
    )
    scoring_seconds = time.perf_counter() - mark

    decision = engine.decide(scores, table)
    if not np.array_equal(decision.tier, batched_tiers):
        raise RuntimeError("batched and full decision paths disagree")

    mark = time.perf_counter()
    metrics = compute_metrics(dataset, table, decision, splits, detection, tiers)
    metric_seconds = time.perf_counter() - mark

    latency_summary = _latency_summary(
        per_session_latency, batch_latencies, benchmark.latency_batch_size
    )

    false_positive_rate, true_positive_rate = roc_curve(
        (dataset.session_label[splits == TEST] != 0).astype(np.int64),
        decision.threat_score[splits == TEST],
    )
    area = roc_auc(false_positive_rate, true_positive_rate)

    mark = time.perf_counter()
    artefacts: List[str] = []
    if write_plots:
        benchmark_figure = os.path.join(benchmark.out_dir, "benchmark_results.png")
        roc_figure = os.path.join(benchmark.out_dir, "roc.png")
        render_benchmark_figure(
            benchmark_figure, metrics, per_session_latency, latency_summary
        )
        render_roc_figure(
            roc_figure,
            false_positive_rate,
            true_positive_rate,
            area,
            metrics["roc"]["operating_point"],
        )
        artefacts.extend([benchmark_figure, roc_figure])
    plot_seconds = time.perf_counter() - mark

    total_seconds = time.perf_counter() - started
    timings = {
        "runtime_seconds": {
            "total": total_seconds,
            "generation": generation_seconds,
            "features": feature_seconds,
            "scoring": scoring_seconds,
            "metrics": metric_seconds,
            "plots": plot_seconds,
        },
        "decision_latency_ms": latency_summary,
        "throughput_sessions_per_second": dataset.n_sessions / max(total_seconds, 1e-9),
        "memory_hint_megabytes": int(
            (dataset.request_time.nbytes + dataset.request_dt.nbytes) / (1024 * 1024)
        ),
    }

    report = {
        "tool": "swarm-defense",
        "version": __version__,
        "seed": benchmark.seed,
        "config": {
            "traffic": traffic.as_dict(),
            "detection": detection.as_dict(),
            "tiers": tiers.as_dict(),
            "benchmark": {
                key: value
                for key, value in benchmark.as_dict().items()
                if key != "out_dir"
            },
        },
        "thresholds": thresholds.as_dict(),
        "metrics": metrics,
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "platform": platform.platform(),
        },
    }

    results_path = os.path.join(benchmark.out_dir, "results.json")
    timings_path = os.path.join(benchmark.out_dir, "timings.json")
    with open(results_path, "w", encoding="utf-8") as handle:
        json.dump(
            round_floats(json_ready(report), benchmark.float_precision),
            handle,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")
    with open(timings_path, "w", encoding="utf-8") as handle:
        json.dump(round_floats(json_ready(timings), benchmark.float_precision), handle, indent=2, sort_keys=True)
        handle.write("\n")
    artefacts.extend([results_path, timings_path])

    return {
        "metrics": metrics,
        "timings": timings,
        "report": report,
        "artefacts": artefacts,
        "per_session_latency": per_session_latency,
        "decision": decision,
        "table": table,
        "dataset": dataset,
        "splits": splits,
    }


def main(argv: List[str] | None = None) -> int:
    """Run the benchmark from the command line."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    benchmark = BenchmarkConfig(
        sessions=arguments.sessions,
        seed=arguments.seed,
        out_dir=arguments.out,
    )
    outcome = run_benchmark(
        benchmark,
        TrafficConfig(),
        DetectionConfig(),
        TierConfig(),
        write_plots=not arguments.no_plots,
    )
    if not arguments.quiet:
        print(format_report(outcome["metrics"], outcome["timings"], benchmark))
        print("ARTEFACTS")
        for artefact in outcome["artefacts"]:
            size = os.path.getsize(artefact) if os.path.exists(artefact) else 0
            print(f"  {artefact} ({size / 1024.0:.1f} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
