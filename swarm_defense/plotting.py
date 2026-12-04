"""Rendering of the benchmark artefacts.

The module uses the non interactive Agg backend so that the benchmark can run
headless on an edge node or inside a CI job.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

TIER_COLOURS = {
    "T0": "#2f6f4f",
    "T1": "#d8a657",
    "T2": "#d1662f",
    "T3": "#b3202c",
}

PHASE_BAND_COLOURS = ("#e8f1fb", "#fdeaea", "#fff3e0", "#e9f7ee")


def render_benchmark_figure(
    path: str,
    metrics: Dict[str, object],
    latency_samples: np.ndarray,
    latency_summary: Dict[str, float],
) -> None:
    """Render the two panel benchmark figure.

    The left panel shows the response tier distribution for human and AI
    populations.  The right panel shows the measured decision latency
    distribution with the mean, median, 95th and 99th percentiles.
    """
    figure, axes = plt.subplots(1, 2, figsize=(13.0, 5.4))
    confusion = metrics["confusion"]
    matrix = np.array(confusion["tier_matrix"], dtype=np.float64)
    rows = list(confusion["rows"])
    columns = list(confusion["columns"])

    left = axes[0]
    bottom = np.zeros(matrix.shape[0], dtype=np.float64)
    for column_index, column in enumerate(columns):
        values = matrix[:, column_index]
        left.bar(
            rows,
            values,
            bottom=bottom,
            color=TIER_COLOURS[column],
            label=column,
            edgecolor="white",
            linewidth=0.6,
        )
        for row_index in range(matrix.shape[0]):
            if values[row_index] > 0:
                left.text(
                    row_index,
                    bottom[row_index] + values[row_index] / 2.0,
                    f"{int(values[row_index])}",
                    ha="center",
                    va="center",
                    color="white",
                    fontsize=9,
                )
        bottom = bottom + values
    left.set_title("Response tier distribution (test split)")
    left.set_ylabel("sessions")
    left.legend(title="tier", loc="upper right")
    left.grid(axis="y", alpha=0.25)
    left.set_axisbelow(True)

    right = axes[1]
    if latency_samples.size:
        right.hist(latency_samples, bins=60, color="#3b6ea5", alpha=0.85, edgecolor="white")
    right.set_yscale("log")
    markers = (
        ("mean", latency_summary["mean"], "#b3202c", "-"),
        ("p50", latency_summary["p50"], "#2f6f4f", "--"),
        ("p95", latency_summary["p95"], "#d1662f", "--"),
        ("p99", latency_summary["p99"], "#6a3d9a", ":"),
    )
    for label, value, colour, style in markers:
        right.axvline(value, color=colour, linestyle=style, linewidth=1.4, label=f"{label} {value:.4f} ms")
    right.set_title("Measured decision latency per session")
    right.set_xlabel("milliseconds per session")
    right.set_ylabel("sessions (log scale)")
    right.legend(fontsize=8)
    right.grid(alpha=0.25)
    right.set_axisbelow(True)

    figure.suptitle("Swarm defense benchmark", fontsize=13)
    figure.tight_layout()
    figure.savefig(path, dpi=140)
    plt.close(figure)


def render_phase_figure(
    path: str,
    per_minute: Sequence[Dict[str, object]],
    per_phase: Sequence[Dict[str, object]],
) -> None:
    """Render the two panel multi-phase figure.

    The left panel shows the temporal behaviour of the defence: the fluidity
    of the human traffic, the mitigation rate and the quarantine rate of the
    attacker traffic, with the four phases drawn as coloured bands.  The right
    panel shows the distribution of the four response tiers for the human and
    the attacker populations of every phase.
    """
    figure, axes = plt.subplots(1, 2, figsize=(14.0, 5.8))

    minutes = [int(record["minute"]) for record in per_minute]
    human_fluid = [float(record["human_fluid_pct"]) for record in per_minute]
    ai_t1plus = [float(record["ai_t1plus_pct"]) for record in per_minute]
    ai_t3 = [float(record["ai_t3_pct"]) for record in per_minute]

    left = axes[0]
    for index, record in enumerate(per_phase):
        start = int(record["start_minute"])
        stop = int(record["end_minute"])
        colour = PHASE_BAND_COLOURS[index % len(PHASE_BAND_COLOURS)]
        left.axvspan(start, stop, color=colour, alpha=0.75, zorder=0)
        left.text(
            (start + stop) / 2.0,
            118.0,
            f"P{index + 1} {record['phase']}",
            ha="center",
            va="top",
            fontsize=8.5,
            color="#333333",
        )
    left.plot(
        minutes,
        human_fluid,
        color="#2f6f4f",
        linewidth=2.0,
        label="Human fluidity (T0/T1)",
    )
    left.plot(
        minutes,
        ai_t1plus,
        color="#d1662f",
        linewidth=1.8,
        linestyle="--",
        label="AI mitigated (T1+)",
    )
    left.plot(
        minutes,
        ai_t3,
        color="#b3202c",
        linewidth=2.0,
        label="AI quarantined (T3)",
    )
    left.set_ylim(-6.0, 126.0)
    left.set_xlim(min(minutes) if minutes else 0, max(minutes) if minutes else 1)
    left.set_xlabel("minute of the simulated hour")
    left.set_ylabel("share of the sessions (%)")
    left.set_title("Defence behaviour over the 60 minute stress test")
    legend = left.legend(loc="lower left", fontsize=9, framealpha=0.95)
    legend.set_zorder(5)
    left.grid(alpha=0.25)
    left.set_axisbelow(True)

    right = axes[1]
    positions = np.arange(len(per_phase), dtype=np.float64)
    width = 0.36
    for offset, population in ((-width / 2.0, "human_tier_pct"), (width / 2.0, "ai_tier_pct")):
        bottoms = np.zeros(len(per_phase), dtype=np.float64)
        for tier in ("T0", "T1", "T2", "T3"):
            values = np.array(
                [float(record[population][tier]) for record in per_phase], dtype=np.float64
            )
            right.bar(
                positions + offset,
                values,
                bottom=bottoms,
                width=width,
                color=TIER_COLOURS[tier],
                label=f"{tier}" if offset > 0 else None,
                edgecolor="white",
                linewidth=0.6,
            )
            bottoms = bottoms + values
    right.set_xticks(positions)
    right.set_xticklabels([f"P{index + 1}" for index in range(len(per_phase))])
    right.set_xlabel("phase")
    right.set_ylabel("share of the sessions (%)")
    right.set_title("Response tier distribution per phase (left: human, right: AI)")
    right.legend(title="tier", loc="upper right", fontsize=9)
    right.grid(axis="y", alpha=0.25)
    right.set_axisbelow(True)

    figure.suptitle("Multi-phase adversarial simulation", fontsize=13)
    figure.tight_layout()
    figure.savefig(path, dpi=140)
    plt.close(figure)


def render_roc_figure(
    path: str,
    false_positive_rate: np.ndarray,
    true_positive_rate: np.ndarray,
    area: float,
    operating_point: Dict[str, float],
) -> None:
    """Render the receiver operating characteristic curve."""
    figure, axis = plt.subplots(figsize=(6.6, 6.2))
    axis.plot(
        false_positive_rate,
        true_positive_rate,
        color="#b3202c",
        linewidth=2.0,
        label=f"quarantine score (AUC = {area:.4f})",
    )
    axis.plot([0.0, 1.0], [0.0, 1.0], linestyle="--", color="#888888", linewidth=1.0, label="random")
    axis.scatter(
        [operating_point["fpr"]],
        [operating_point["tpr"]],
        s=110,
        color="#3b6ea5",
        zorder=5,
        label="operating point (tier 3 policy)",
    )
    axis.set_xlim(-0.01, 1.01)
    axis.set_ylim(-0.01, 1.03)
    axis.set_xlabel("False positive rate on held out human traffic")
    axis.set_ylabel("True positive rate on held out AI traffic")
    axis.set_title(f"ROC of the quarantine score (AUC = {area:.4f})")
    axis.legend(loc="lower right", fontsize=9)
    axis.grid(alpha=0.25)
    axis.set_axisbelow(True)
    figure.tight_layout()
    figure.savefig(path, dpi=140)
    plt.close(figure)
