"""Multi-phase adversarial simulation of one hour of edge traffic.

The module replays sixty minutes of traffic minute by minute in four
consecutive phases and measures what the graduated response engine does to
each population.

Phase one carries human traffic only.  Its window is the calibration window:
the robust normalisation statistics and the decision thresholds are fitted on
that window alone, exactly like an operator that learns the normal signature
of its own traffic before enabling any mitigation.

Phase two mounts a progressive assault of aggressive bots.  Their traffic is
distributed over many attribution cohorts, so the quarantine is carried by the
intra-session families and by the transport impossibility family.

Phase three replays the assault with chameleon bots.  They imitate an
individual human session (complete asset loading, few errors, browser
headers, natural pauses) but they keep the swarm coordination, therefore only
the inter-session graph layer can separate them from the background traffic.

Phase four carries human traffic only again.  No new mitigation may be
applied to that background traffic and the friction that was injected during
the assault has to dissipate.

The timestamps of the four phases belong to a single continuous hour, so the
coordination graph is computed by the sliding window of ``features.py`` over
the whole stream, exactly like on a real edge.

The response engine is stateless: it decides on a session without any
memory.  A real edge does keep a state, because the friction applied to an
attribution cell has to be lifted once the malicious evidence stops.  That
state is modelled here by the mitigation ledger, which is an operator side
component and not a detector.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import time
from dataclasses import replace
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from . import __version__
from .cli import json_ready, round_floats
from .config import DEFAULT_SEED, DetectionConfig, PhaseConfig, TierConfig, TrafficConfig
from .engine import Decision, ResponseEngine, Tier, T3Reason, T3_REASON_NAMES
from .features import extract_features
from .metrics import compute_phase_metrics
from .plotting import render_phase_figure
from .traffic import Subtype, TrafficDataset, fit_dataset_window, generate_traffic, merge_datasets

PHASE_NAMES: Tuple[str, ...] = (
    "baseline_humans",
    "aggressive_assault",
    "chameleon_swarm",
    "rehabilitation",
)

PHASE_LABELS: Tuple[str, ...] = (
    "P1 Baseline (human only)",
    "P2 Aggressive assault",
    "P3 Chameleon swarm",
    "P4 Rehabilitation",
)


def phase_windows(minutes: int) -> List[Tuple[int, int]]:
    """Return the four phase windows of the simulated hour."""
    quarter = max(minutes // 4, 1)
    windows: List[Tuple[int, int]] = []
    for index in range(4):
        start = index * quarter
        stop = start + quarter if index < 3 else minutes
        windows.append((start, stop))
    return windows


def _human_only(traffic: TrafficConfig, day_seconds: float) -> TrafficConfig:
    """Return a traffic configuration without any attacker population.

    The congestion rush of the NAT population is scaled to the length of the
    simulated window.  The daily model concentrates the NAT population in four
    bursts of fifteen minutes spread over a whole day; replaying the same
    absolute burst inside a one hour simulation would make the background
    traffic grow denser from one phase to the next, so the calibration window
    would no longer represent the traffic of the last phase.
    """
    return replace(
        traffic,
        ai_disguised_ratio=0.0,
        ai_hardened_swarm_ratio=0.0,
        ai_hardened_scatter_ratio=0.0,
        day_seconds=day_seconds,
        nat_rush_span_seconds=max(1.0, traffic.nat_rush_span_seconds * day_seconds / 86400.0),
        uniform_human_arrival=True,
    )


def _aggressive_only(traffic: TrafficConfig, day_seconds: float) -> TrafficConfig:
    """Return a traffic configuration of aggressive scrapers only."""
    return replace(
        traffic,
        human_normal_ratio=0.0,
        human_fast_ratio=0.0,
        human_slow_ratio=0.0,
        human_short_ratio=0.0,
        human_long_ratio=0.0,
        human_bulk_ratio=0.0,
        human_nat_ratio=0.0,
        ai_disguised_ratio=1.0,
        ai_hardened_swarm_ratio=0.0,
        ai_hardened_scatter_ratio=0.0,
        day_seconds=day_seconds,
        uniform_human_arrival=False,
    )


def _chameleon_only(traffic: TrafficConfig, day_seconds: float) -> TrafficConfig:
    """Return a traffic configuration of coordinated chameleon bots only."""
    return replace(
        traffic,
        human_normal_ratio=0.0,
        human_fast_ratio=0.0,
        human_slow_ratio=0.0,
        human_short_ratio=0.0,
        human_long_ratio=0.0,
        human_bulk_ratio=0.0,
        human_nat_ratio=0.0,
        ai_disguised_ratio=0.0,
        ai_hardened_swarm_ratio=1.0,
        ai_hardened_scatter_ratio=0.0,
        day_seconds=day_seconds,
        uniform_human_arrival=False,
    )


def build_population(
    config: PhaseConfig, traffic: TrafficConfig, windows: Sequence[Tuple[int, int]]
) -> TrafficDataset:
    """Build the continuous one hour timeline of the simulation.

    The background human traffic covers the whole hour, the aggressive assault
    covers the second phase with a progressive ramp and the chameleon swarm
    covers the third phase.  Every part is generated by the traffic generator
    and merged on a single timestamp axis, so the coordination graph is
    computed over one continuous stream and not over disconnected batches.
    """
    minutes = config.minutes
    parts: List[Tuple[TrafficDataset, float]] = []

    humans = generate_traffic(
        _human_only(traffic, float(minutes * 60)),
        config.humans_per_minute * minutes,
        config.seed,
    )
    parts.append((humans, 0.0))

    start_minute, stop_minute = windows[1]
    steps = max(config.ramp_steps, 1)
    sub_minutes = max((stop_minute - start_minute) // steps, 1)
    for step in range(steps):
        weight = config.ramp_weights[min(step, len(config.ramp_weights) - 1)]
        sessions = int(round(config.ai_aggressive_per_minute * sub_minutes * weight))
        if sessions <= 0:
            continue
        window_seconds = float(sub_minutes * 60)
        offset = float((start_minute + step * sub_minutes) * 60)
        anchors = max(1, int(round(window_seconds / 60.0)))
        part = generate_traffic(
            replace(
                _aggressive_only(traffic, window_seconds),
                attack_cohorts=config.attack_cohorts,
                swarm_anchors=anchors,
            ),
            sessions,
            config.seed + 1000 + step,
        )
        parts.append((fit_dataset_window(part, window_seconds), offset))

    start_minute, stop_minute = windows[2]
    chameleon_sessions = config.ai_chameleon_per_minute * (stop_minute - start_minute)
    if chameleon_sessions > 0:
        window_seconds = float((stop_minute - start_minute) * 60)
        part = generate_traffic(
            replace(
                _chameleon_only(traffic, window_seconds),
                attack_cohorts=config.swarm_cohorts,
                swarm_anchors=config.swarm_anchors,
            ),
            chameleon_sessions,
            config.seed + 2000,
        )
        parts.append((fit_dataset_window(part, window_seconds), float(start_minute * 60)))

    return merge_datasets(parts)


class MitigationLedger:
    """Operator side rehabilitation state of the attribution cells.

    The response engine has no memory: it decides on a session in isolation.
    A real edge keeps a state, because the friction applied to an attribution
    cell has to be lifted once the malicious evidence stops.  Every cell that
    receives a friction tier stores the injected latency and the minute of the
    last evidence.  The residual friction of the cell decays geometrically
    with the minutes and is released completely after the rehabilitation
    delay, which is what makes the automatic rehabilitation observable.
    """

    def __init__(self, decay_per_minute: float, rehabilitation_minutes: int) -> None:
        """Create an empty ledger."""
        self.decay_per_minute = float(decay_per_minute)
        self.rehabilitation_minutes = int(rehabilitation_minutes)
        self.cells: Dict[int, Tuple[float, int, bool]] = {}
        self.released_cells = 0
        self.released_attacker_cells = 0

    def observe(self, cohort: int, minute: int, friction_rate_ms: float, attacker: bool) -> None:
        """Record the friction rate applied to one attribution cell."""
        self.cells[int(cohort)] = (float(friction_rate_ms), int(minute), bool(attacker))

    def residual(self, cohort: int, minute: int) -> float:
        """Return the residual friction rate still applied to a cell."""
        state = self.cells.get(int(cohort))
        if state is None:
            return 0.0
        credit, last_minute, _ = state
        elapsed = int(minute) - last_minute
        if elapsed <= 0:
            return 0.0
        if elapsed > self.rehabilitation_minutes:
            return 0.0
        return credit * (self.decay_per_minute**elapsed)

    def sweep(self, minute: int) -> int:
        """Release the cells that did not receive any evidence for too long."""
        released = 0
        released_attacker = 0
        for cohort, (credit, last_minute, attacker) in list(self.cells.items()):
            if int(minute) - last_minute > self.rehabilitation_minutes:
                del self.cells[cohort]
                released += 1
                if attacker:
                    released_attacker += 1
        self.released_cells += released
        self.released_attacker_cells += released_attacker
        return released

    def held_residual(self, minute: int) -> float:
        """Return the total residual friction rate currently held by the ledger."""
        total = 0.0
        for cohort, (credit, last_minute, _) in self.cells.items():
            elapsed = int(minute) - last_minute
            if 0 < elapsed <= self.rehabilitation_minutes:
                total += credit * (self.decay_per_minute**elapsed)
        return total

    def active_cells(self, minute: int, attacker: bool | None = None) -> int:
        """Return the number of cells that still hold a residual friction."""
        count = 0
        for cohort, (credit, last_minute, is_attacker) in self.cells.items():
            elapsed = int(minute) - last_minute
            if elapsed > self.rehabilitation_minutes:
                continue
            if attacker is None or is_attacker == attacker:
                count += 1
        return count


def _calibration_masks(
    dataset: TrafficDataset, human_mask: np.ndarray, session_minute: np.ndarray, config: PhaseConfig,
    window_end: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the train, validation and held out masks of the calibration window."""
    window = human_mask & (session_minute < window_end)
    index = np.flatnonzero(window)
    rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(4)[3])
    shuffled = index[rng.permutation(index.shape[0])]
    n_train = int(round(config.train_ratio * shuffled.shape[0]))
    n_validation = int(round(config.validation_ratio * shuffled.shape[0]))
    train = np.zeros(dataset.n_sessions, dtype=bool)
    validation = np.zeros(dataset.n_sessions, dtype=bool)
    train[shuffled[:n_train]] = True
    validation[shuffled[n_train : n_train + n_validation]] = True
    held_out = window & ~train & ~validation
    return train, validation, held_out


def _decide_by_minute(
    engine: ResponseEngine,
    table: Dict[str, np.ndarray],
    session_minute: np.ndarray,
    minutes: int,
    batch_size: int,
) -> Tuple[np.ndarray, np.ndarray, List[float], np.ndarray]:
    """Decide minute by minute and measure the decision latency of every session.

    The sessions of a minute are scored and decided together, and the wall
    clock time of the call is amortised over the sessions of the minute.  The
    measured latency is therefore a real measurement and not an estimate.
    """
    n_sessions = len(table["n_requests"])
    tier = np.zeros(n_sessions, dtype=np.int8)
    injected = np.zeros(n_sessions, dtype=np.float64)
    denied = np.zeros(n_sessions, dtype=np.float64)
    latency = np.zeros(n_sessions, dtype=np.float64)
    batch_latencies: List[float] = []
    order = np.argsort(session_minute, kind="mergesort")
    sorted_minutes = session_minute[order]
    boundaries = np.flatnonzero(np.diff(sorted_minutes)) + 1
    groups = np.split(order, boundaries)
    for group in groups:
        if group.size == 0:
            continue
        for begin in range(0, group.size, batch_size):
            chunk = group[begin : begin + batch_size]
            subset = {name: values[chunk] for name, values in table.items()}
            started = time.perf_counter()
            scores = engine.score(subset)
            decision = engine.decide(scores, subset)
            elapsed = (time.perf_counter() - started) * 1000.0
            batch_latencies.append(elapsed)
            latency[chunk] = elapsed / chunk.size
            tier[chunk] = decision.tier
            injected[chunk] = decision.injected_latency_ms
            denied[chunk] = decision.denied_requests
    return tier, latency, batch_latencies, np.arange(minutes)


def run_phases(
    config: PhaseConfig,
    traffic: TrafficConfig,
    detection: DetectionConfig,
    tiers: TierConfig,
    write_plots: bool = True,
) -> Dict[str, Any]:
    """Execute the multi-phase simulation and return the measured artefacts."""
    started = time.perf_counter()
    os.makedirs(config.out_dir, exist_ok=True)
    windows = phase_windows(config.minutes)

    mark = time.perf_counter()
    dataset = build_population(config, traffic, windows)
    generation_seconds = time.perf_counter() - mark

    session_minute = np.clip(
        (dataset.session_start // 60.0).astype(np.int64), 0, config.minutes - 1
    )
    human_mask = dataset.session_subtype <= Subtype.HUMAN_NAT
    aggressive_mask = dataset.session_subtype == Subtype.AI_DISGUISED
    chameleon_mask = dataset.session_subtype == Subtype.AI_HARDENED_SWARM
    attacker_mask = aggressive_mask | chameleon_mask

    mark = time.perf_counter()
    table = extract_features(dataset, detection)
    feature_seconds = time.perf_counter() - mark

    train, validation, held_out = _calibration_masks(
        dataset, human_mask, session_minute, config, windows[0][1]
    )
    engine = ResponseEngine(detection, tiers)
    engine.fit(table, train)
    calibration_scores = engine.score(table)
    thresholds = engine.calibrate(calibration_scores, validation)

    mark = time.perf_counter()
    tier, latency, batch_latencies, _ = _decide_by_minute(
        engine, table.values, session_minute, config.minutes, config.latency_batch_size
    )
    scoring_seconds = time.perf_counter() - mark

    full_scores = engine.score(table)
    full_decision = engine.decide(full_scores, table)
    if not np.array_equal(tier, np.asarray(full_decision.tier)):
        raise RuntimeError("the minute by minute and the full decision paths disagree")

    ledger = MitigationLedger(
        config.friction_decay_per_minute, config.rehabilitation_minutes
    )
    friction = np.asarray(full_decision.injected_latency_ms, dtype=np.float64).copy()
    requests = np.asarray(table["n_requests"], dtype=np.float64)
    rehabilitation: List[Dict[str, Any]] = []
    for minute in range(config.minutes):
        index = np.flatnonzero(session_minute == minute)
        frictioned = index[np.isin(tier[index], (Tier.T1, Tier.T2))]
        for position in frictioned:
            rate = float(friction[position]) / max(float(requests[position]), 1.0)
            attacker = bool(attacker_mask[position])
            ledger.observe(int(dataset.session_cohort[position]), minute, rate, attacker)
        for position in index:
            if tier[position] in (Tier.T1, Tier.T2):
                continue
            residual = ledger.residual(int(dataset.session_cohort[position]), minute)
            friction[position] += residual * float(requests[position])
        released = ledger.sweep(minute)
        rehabilitation.append(
            {
                "minute": minute,
                "phase": PHASE_NAMES[
                    next(
                        index_phase
                        for index_phase, (start, stop) in enumerate(windows)
                        if start <= minute < stop
                    )
                ],
                "mitigation_cells_active": ledger.active_cells(minute),
                "attacker_cells_active": ledger.active_cells(minute, attacker=True),
                "human_cells_active": ledger.active_cells(minute, attacker=False),
                "residual_friction_ms": ledger.held_residual(minute),
                "cells_released_cumulative": ledger.released_cells,
                "attacker_cells_released_cumulative": ledger.released_attacker_cells,
                "cells_released_this_minute": released,
            }
        )

    metrics = compute_phase_metrics(
        dataset,
        table,
        full_decision,
        session_minute,
        human_mask,
        aggressive_mask,
        chameleon_mask,
        windows,
        PHASE_NAMES,
        friction,
    )

    minute_latency: List[Dict[str, Any]] = []
    for minute in range(config.minutes):
        index = np.flatnonzero(session_minute == minute)
        minute_latency.append(
            {
                "minute": minute,
                "phase": PHASE_NAMES[
                    next(
                        index_phase
                        for index_phase, (start, stop) in enumerate(windows)
                        if start <= minute < stop
                    )
                ],
                "sessions": int(index.size),
                "decision_latency_mean_ms": float(latency[index].mean()) if index.size else 0.0,
                "decision_latency_p95_ms": (
                    float(np.percentile(latency[index], 95.0)) if index.size else 0.0
                ),
                "decision_latency_max_ms": float(latency[index].max()) if index.size else 0.0,
            }
        )

    total_seconds = time.perf_counter() - started
    overall_latency = float(latency.mean()) if latency.size else 0.0
    latency_payload = {
        "tool": "swarm-defense",
        "version": __version__,
        "seed": config.seed,
        "note": (
            "wall clock measurements are never byte reproducible, they are stored "
            "in this companion file instead of phases.json"
        ),
        "decision_latency_ms": {
            "mean": overall_latency,
            "p50": float(np.percentile(latency, 50.0)) if latency.size else 0.0,
            "p95": float(np.percentile(latency, 95.0)) if latency.size else 0.0,
            "p99": float(np.percentile(latency, 99.0)) if latency.size else 0.0,
            "max": float(latency.max()) if latency.size else 0.0,
            "batches": len(batch_latencies),
            "batch_size": config.latency_batch_size,
        },
        "per_minute": minute_latency,
        "runtime_seconds": {
            "total": total_seconds,
            "generation": generation_seconds,
            "features": feature_seconds,
            "scoring": scoring_seconds,
        },
    }

    report = {
        "tool": "swarm-defense",
        "version": __version__,
        "seed": config.seed,
        "config": {
            "phases": {
                key: value
                for key, value in config.as_dict().items()
                if key != "out_dir"
            },
            "traffic": traffic.as_dict(),
            "detection": detection.as_dict(),
            "tiers": tiers.as_dict(),
        },
        "phase_windows": [
            {
                "phase": PHASE_NAMES[index],
                "label": PHASE_LABELS[index],
                "start_minute": start,
                "end_minute": stop,
            }
            for index, (start, stop) in enumerate(windows)
        ],
        "population": {
            "sessions": dataset.n_sessions,
            "requests": dataset.n_requests,
            "human_sessions": int(human_mask.sum()),
            "ai_aggressive_sessions": int(aggressive_mask.sum()),
            "ai_chameleon_sessions": int(chameleon_mask.sum()),
            "first_session_second": float(dataset.session_start.min()),
            "last_session_second": float(dataset.session_start.max()),
        },
        "calibration": {
            "window": PHASE_NAMES[0],
            "window_minutes": [windows[0][0], windows[0][1]],
            "train_sessions": int(train.sum()),
            "validation_sessions": int(validation.sum()),
            "held_out_sessions": int(held_out.sum()),
            "thresholds": thresholds.as_dict(),
        },
        "phases": metrics["per_phase"],
        "minutes": metrics["per_minute"],
        "overall": metrics["overall"],
        "rehabilitation": rehabilitation,
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "platform": platform.platform(),
        },
    }

    results_path = os.path.join(config.out_dir, "phases.json")
    latency_path = os.path.join(config.out_dir, "phases_latency.json")
    with open(results_path, "w", encoding="utf-8") as handle:
        json.dump(
            round_floats(json_ready(report), config.float_precision),
            handle,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")
    with open(latency_path, "w", encoding="utf-8") as handle:
        json.dump(
            round_floats(json_ready(latency_payload), config.float_precision),
            handle,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")

    artefacts = [results_path, latency_path]
    if write_plots:
        figure_path = os.path.join(config.out_dir, "benchmark_phases.png")
        render_phase_figure(figure_path, metrics["per_minute"], metrics["per_phase"])
        artefacts.append(figure_path)

    return {
        "report": report,
        "latency": latency_payload,
        "metrics": metrics,
        "dataset": dataset,
        "decision": full_decision,
        "table": table,
        "session_minute": session_minute,
        "artefacts": artefacts,
    }


def _format_table(headers: List[str], rows: List[List[str]], widths: List[int]) -> List[str]:
    """Format a fixed width text table."""
    lines = ["  ".join(header.ljust(width) for header, width in zip(headers, widths))]
    lines.append("  ".join("-" * width for width in widths))
    for row in rows:
        lines.append("  ".join(cell.ljust(width) for cell, width in zip(row, widths)))
    return lines


def format_phase_report(report: Dict[str, Any], latency: Dict[str, Any]) -> str:
    """Build the console report of a multi-phase run."""
    lines: List[str] = []
    population = report["population"]
    overall = report["overall"]
    calibration = report["calibration"]
    latency_summary = latency["decision_latency_ms"]
    lines.append("=" * 108)
    lines.append("SWARM DEFENSE - MULTI-PHASE ADVERSARIAL SIMULATION")
    lines.append("=" * 108)
    lines.append(
        f"sessions {population['sessions']} | requests {population['requests']} | "
        f"seed {report['seed']} | python {report['environment']['python']}"
    )
    lines.append(
        f"calibration window {calibration['window']} (minutes {calibration['window_minutes'][0]}"
        f"-{calibration['window_minutes'][1] - 1}) | train {calibration['train_sessions']} | "
        f"validation {calibration['validation_sessions']} | "
        f"held out {calibration['held_out_sessions']} human sessions"
    )
    lines.append("")
    lines.append("PHASE RESULTS")
    rows: List[List[str]] = []
    for index, phase in enumerate(report["phases"]):
        rows.append(
            [
                f"P{index + 1} {phase['phase']}",
                str(phase["human_sessions"]),
                str(phase["ai_aggressive_sessions"]),
                str(phase["ai_chameleon_sessions"]),
                f"{phase['human_fluid_pct']:.2f}",
                str(phase["human_t3_count"]),
                f"{phase['ai_t3_pct_aggressive']:.2f}",
                f"{phase['ai_t3_pct_chameleon']:.2f}",
                f"{phase['ai_t1plus_pct']:.2f}",
                f"{phase['ai_t3_graph_decisive_pct']:.2f}",
                f"{phase['human_friction_ms']:.2f}",
            ]
        )
    lines.extend(
        _format_table(
            [
                "phase",
                "humans",
                "ai_aggr",
                "ai_cam",
                "fluid%",
                "FP_T3",
                "T3_aggr%",
                "T3_cam%",
                "AI_T1+%",
                "graph%",
                "hum_frict_ms",
            ],
            rows,
            [26, 9, 9, 8, 8, 7, 10, 9, 9, 8, 13],
        )
    )
    lines.append("")
    lines.append("T3 REASON BREAKDOWN PER PHASE")
    reason_rows: List[List[str]] = []
    for index, phase in enumerate(report["phases"]):
        counts = phase["ai_t3_reason_counts"]
        reason_rows.append(
            [
                f"P{index + 1} {phase['phase']}",
                str(counts.get("graph_coordination", 0)),
                str(counts.get("intra_session", 0)),
                str(counts.get("consensus", 0)),
                f"{phase['ai_t3_graph_decisive_pct']:.2f}",
                f"{phase['ai_t3_graph_participated_pct']:.2f}",
            ]
        )
    lines.extend(
        _format_table(
            ["phase", "graph_coordination", "intra_session", "consensus", "graph_decisive%", "graph_involved%"],
            reason_rows,
            [26, 18, 14, 11, 16, 16],
        )
    )
    lines.append("")
    lines.append("OVERALL")
    overall_rows = [
        ["human sessions", str(overall["human_sessions"]), "background traffic"],
        ["human fluidity (T0/T1)", f"{overall['human_fluid_pct']:.4f}%", "no blocking"],
        ["human false positives at T3", str(overall["human_t3_count"]), "quarantined humans"],
        [
            "human friction, injected latency",
            f"{overall['human_friction_ms']:.4f} ms",
            f"{overall['human_friction_ms_per_request']:.7f} ms per request",
        ],
        ["human requests denied at T3", f"{overall['human_requests_denied_t3']:.0f}", "diverted to honeypot"],
        [
            "AI quarantined at T3, aggressive",
            f"{overall['ai_t3_pct_aggressive']:.2f}%",
            "intra-session and transport evidence",
        ],
        [
            "AI quarantined at T3, chameleon",
            f"{overall['ai_t3_pct_chameleon']:.2f}%",
            "inter-session graph evidence",
        ],
        [
            "AI quarantined carried by the graph",
            f"{overall['ai_t3_graph_decisive_pct']:.2f}%",
            "quarantine impossible without C1/C2",
        ],
        [
            "decision latency, mean per session",
            f"{latency_summary['mean']:.4f} ms",
            f"p95 {latency_summary['p95']:.4f} ms, batches of {latency_summary['batch_size']}",
        ],
    ]
    lines.extend(_format_table(["metric", "value", "detail"], overall_rows, [40, 22, 42]))
    lines.append("")
    lines.append("MINUTE DETAIL")
    minute_rows: List[List[str]] = []
    latency_by_minute = {record["minute"]: record for record in latency["per_minute"]}
    for record in report["minutes"]:
        minute_rows.append(
            [
                str(record["minute"]),
                record["phase"],
                str(record["human_sessions"]),
                str(record["ai_aggressive_sessions"]),
                str(record["ai_chameleon_sessions"]),
                f"{record['human_fluid_pct']:.2f}",
                str(record["human_t3_count"]),
                f"{record['ai_t3_pct']:.2f}",
                f"{record['ai_t1plus_pct']:.2f}",
                f"{latency_by_minute[record['minute']]['decision_latency_mean_ms']:.4f}",
                f"{record['cumulative_friction_ms']:.2f}",
                f"{record['cumulative_human_friction_ms']:.4f}",
            ]
        )
    lines.extend(
        _format_table(
            [
                "min",
                "phase",
                "hum",
                "ai_aggr",
                "ai_cam",
                "fluid%",
                "FP_T3",
                "AI_T3%",
                "AI_T1+%",
                "lat_ms",
                "cum_frict_ms",
                "cum_hum_ms",
            ],
            minute_rows,
            [5, 20, 6, 8, 7, 8, 6, 8, 8, 8, 13, 12],
        )
    )
    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser of the multi-phase command."""
    parser = argparse.ArgumentParser(
        prog="python -m swarm_defense.phases",
        description=(
            "Replay one hour of edge traffic in four adversarial phases, calibrate "
            "the normal signature on the human baseline and measure the response "
            "of the graduated defence."
        ),
    )
    parser.add_argument(
        "--minutes",
        type=int,
        default=PhaseConfig.minutes,
        help="length of the simulated hour (default: %(default)s)",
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
        default=PhaseConfig.out_dir,
        help="output directory for results and figures (default: %(default)s)",
    )
    parser.add_argument(
        "--humans-per-minute",
        type=int,
        default=PhaseConfig.humans_per_minute,
        help="background human sessions per minute (default: %(default)s)",
    )
    parser.add_argument(
        "--ai-aggressive-per-minute",
        type=int,
        default=PhaseConfig.ai_aggressive_per_minute,
        help="aggressive bots per minute at the peak of the ramp (default: %(default)s)",
    )
    parser.add_argument(
        "--ai-chameleon-per-minute",
        type=int,
        default=PhaseConfig.ai_chameleon_per_minute,
        help="chameleon bots per minute during the third phase (default: %(default)s)",
    )
    parser.add_argument(
        "--no-plots",
        action="store_true",
        help="skip the rendering of the PNG artefact",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="only write the artefacts, do not print the console report",
    )
    return parser


def main(argv: List[str] | None = None) -> int:
    """Run the multi-phase simulation from the command line."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    config = PhaseConfig(
        minutes=arguments.minutes,
        seed=arguments.seed,
        out_dir=arguments.out,
        humans_per_minute=arguments.humans_per_minute,
        ai_aggressive_per_minute=arguments.ai_aggressive_per_minute,
        ai_chameleon_per_minute=arguments.ai_chameleon_per_minute,
    )
    outcome = run_phases(
        config,
        TrafficConfig(),
        DetectionConfig(),
        TierConfig(),
        write_plots=not arguments.no_plots,
    )
    if not arguments.quiet:
        print(format_phase_report(outcome["report"], outcome["latency"]))
        print("ARTEFACTS")
        for artefact in outcome["artefacts"]:
            size = os.path.getsize(artefact) if os.path.exists(artefact) else 0
            print(f"  {artefact} ({size / 1024.0:.1f} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
