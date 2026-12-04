"""Evaluation metrics: false positives, detection rates, friction and ROC.

Every number reported here is computed from the executed run.  The false
positive rate is measured on a human test partition that was never used to fit
the normaliser nor to calibrate the thresholds, and the attack detection rate
is measured on the attacker test partition.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from .config import DetectionConfig, TierConfig
from .engine import Decision, Tier, T3Reason, T3_REASON_NAMES
from .features import FeatureTable
from .splits import TEST
from .traffic import Label, Subtype, TrafficDataset

CLASS_NAMES = ("human", "ai_disguised", "ai_hardened")
TIER_NAMES = ("T0", "T1", "T2", "T3")


def roc_curve(labels: np.ndarray, scores: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Return the receiver operating characteristic curve of a binary task."""
    labels = labels.astype(np.int64)
    order = np.argsort(-scores, kind="mergesort")
    ordered_labels = labels[order]
    ordered_scores = scores[order]
    distinct = np.flatnonzero(np.diff(ordered_scores))
    thresholds = np.concatenate((distinct, np.array([ordered_labels.shape[0] - 1])))
    true_positives = np.cumsum(ordered_labels)[thresholds]
    false_positives = np.cumsum(1 - ordered_labels)[thresholds]
    positives = float(labels.sum())
    negatives = float(labels.shape[0] - positives)
    true_positive_rate = np.concatenate(([0.0], true_positives / max(positives, 1.0)))
    false_positive_rate = np.concatenate(([0.0], false_positives / max(negatives, 1.0)))
    return false_positive_rate, true_positive_rate


def roc_auc(false_positive_rate: np.ndarray, true_positive_rate: np.ndarray) -> float:
    """Return the area under the receiver operating characteristic curve."""
    increments = np.diff(false_positive_rate)
    heights = 0.5 * (true_positive_rate[1:] + true_positive_rate[:-1])
    return float(np.sum(increments * heights))


def _tier_counts(tier: np.ndarray) -> Dict[str, int]:
    """Return the number of sessions per response tier."""
    return {name: int(np.count_nonzero(tier == index)) for index, name in enumerate(TIER_NAMES)}


def _tier_pct(tier: np.ndarray) -> Dict[str, float]:
    """Return the share of sessions per response tier in percent."""
    total = max(int(tier.shape[0]), 1)
    return {name: 100.0 * value / total for name, value in _tier_counts(tier).items()}


def _class_mask(dataset: TrafficDataset, name: str) -> np.ndarray:
    """Return the boolean mask of a traffic class."""
    if name == "human":
        return dataset.session_label == Label.HUMAN
    if name == "ai_disguised":
        return dataset.session_label == Label.AI_DISGUISED
    return dataset.session_label == Label.AI_HARDENED


def _class_report(tier: np.ndarray) -> Dict[str, Any]:
    """Return the tier distribution and mitigation rate of a population."""
    counts = _tier_counts(tier)
    total = max(int(tier.shape[0]), 1)
    mitigated = total - counts["T0"]
    return {
        "sessions": total,
        "tier_counts": counts,
        "tier_pct": _tier_pct(tier),
        "t3_count": counts["T3"],
        "t3_pct": 100.0 * counts["T3"] / total,
        "mitigated_t1plus_count": mitigated,
        "mitigated_t1plus_pct": 100.0 * mitigated / total,
    }


def compute_metrics(
    dataset: TrafficDataset,
    table: FeatureTable,
    decision: Decision,
    splits: np.ndarray,
    detection: DetectionConfig,
    tiers: TierConfig,
) -> Dict[str, Any]:
    """Compute the full evaluation report of a benchmark run."""
    tier = decision.tier
    label = dataset.session_label
    test_mask = splits == TEST
    human_test = (label == Label.HUMAN) & test_mask
    attacker_test = (label != Label.HUMAN) & test_mask

    human_tier = tier[human_test]
    attacker_tier = tier[attacker_test]

    false_positive_t3 = int(np.count_nonzero(human_tier == Tier.T3))
    false_positive_t2 = int(np.count_nonzero(human_tier == Tier.T2))
    human_test_sessions = int(human_test.sum())
    attacker_test_sessions = int(attacker_test.sum())

    class_reports: Dict[str, Any] = {}
    for name in CLASS_NAMES:
        mask = _class_mask(dataset, name) & test_mask
        class_reports[name] = _class_report(tier[mask])

    subtype_reports: Dict[str, Any] = {}
    for subtype in Subtype:
        mask = dataset.session_subtype == subtype
        if not mask.any():
            continue
        subtype_reports[subtype.name.lower()] = _class_report(tier[mask])

    confusion_rows: List[List[int]] = []
    for name in CLASS_NAMES:
        mask = _class_mask(dataset, name) & test_mask
        counts = _tier_counts(tier[mask])
        confusion_rows.append([counts[name] for name in TIER_NAMES])

    binary = {
        "true_positive": int(np.count_nonzero(attacker_tier == Tier.T3)),
        "false_positive": false_positive_t3,
        "true_negative": int(np.count_nonzero(human_tier != Tier.T3)),
        "false_negative": int(np.count_nonzero(attacker_tier != Tier.T3)),
    }

    roc_labels = (label[test_mask] != Label.HUMAN).astype(np.int64)
    roc_scores = decision.threat_score[test_mask]
    false_positive_rate, true_positive_rate = roc_curve(roc_labels, roc_scores)
    area = roc_auc(false_positive_rate, true_positive_rate)
    operating_false_positive = false_positive_t3 / max(human_test_sessions, 1)
    operating_true_positive = binary["true_positive"] / max(attacker_test_sessions, 1)

    human_all = label == Label.HUMAN
    human_all_tier = tier[human_all]
    requests = np.asarray(table["n_requests"], dtype=np.float64)
    human_all_requests = requests[human_all]
    human_test_requests = requests[human_test]
    injected_all = decision.injected_latency_ms[human_all]
    injected_test = decision.injected_latency_ms[human_test]
    denied_all = decision.denied_requests[human_all]
    denied_test = decision.denied_requests[human_test]
    affected_test = human_tier >= Tier.T1
    affected_all = human_all_tier >= Tier.T1

    family_scores = decision.scores.as_dict()
    family_by_class: Dict[str, Dict[str, float]] = {}
    for name in CLASS_NAMES:
        mask = _class_mask(dataset, name)
        family_by_class[name] = {
            family: float(np.mean(values[mask])) for family, values in family_scores.items()
        }

    return {
        "population": {
            "sessions": dataset.n_sessions,
            "requests": dataset.n_requests,
            "by_label": {
                "human": int(np.count_nonzero(label == Label.HUMAN)),
                "ai_disguised": int(np.count_nonzero(label == Label.AI_DISGUISED)),
                "ai_hardened": int(np.count_nonzero(label == Label.AI_HARDENED)),
            },
            "by_subtype": {
                subtype.name.lower(): int(np.count_nonzero(dataset.session_subtype == subtype))
                for subtype in Subtype
                if np.count_nonzero(dataset.session_subtype == subtype)
            },
            "splits": {
                "train": int(np.count_nonzero(splits == 0)),
                "validation": int(np.count_nonzero(splits == 1)),
                "test": int(np.count_nonzero(splits == 2)),
            },
        },
        "false_positives": {
            "t3_count": false_positive_t3,
            "t3_pct": 100.0 * false_positive_t3 / max(human_test_sessions, 1),
            "t2_count": false_positive_t2,
            "t2_pct": 100.0 * false_positive_t2 / max(human_test_sessions, 1),
            "human_test_sessions": human_test_sessions,
            "human_test_tier_counts": _tier_counts(human_tier),
        },
        "detection": {
            "tpr_t3_pct": 100.0 * operating_true_positive,
            "tpr_t3_count": binary["true_positive"],
            "attacker_test_sessions": attacker_test_sessions,
            "by_class": {
                name: {
                    "t3_pct": class_reports[name]["t3_pct"],
                    "t3_count": class_reports[name]["t3_count"],
                    "mitigated_t1plus_pct": class_reports[name]["mitigated_t1plus_pct"],
                }
                for name in CLASS_NAMES
            },
            "by_subtype": {
                name: {
                    "t3_pct": report["t3_pct"],
                    "t3_count": report["t3_count"],
                    "mitigated_t1plus_pct": report["mitigated_t1plus_pct"],
                }
                for name, report in subtype_reports.items()
            },
        },
        "confusion": {
            "rows": list(CLASS_NAMES),
            "columns": list(TIER_NAMES),
            "tier_matrix": confusion_rows,
            "binary_t3": binary,
        },
        "roc": {
            "auc": area,
            "operating_point": {
                "fpr": operating_false_positive,
                "tpr": operating_true_positive,
            },
            "curve": {
                "fpr": _subsample(false_positive_rate, 256),
                "tpr": _subsample(true_positive_rate, 256),
            },
        },
        "friction": {
            "human_test_sessions": human_test_sessions,
            "human_test_sessions_affected_t1plus": int(np.count_nonzero(affected_test)),
            "human_test_sessions_affected_pct": 100.0
            * float(np.count_nonzero(affected_test))
            / max(human_test_sessions, 1),
            "human_test_injected_latency_total_ms": float(injected_test.sum()),
            "human_test_injected_latency_mean_ms_per_session": float(injected_test.mean())
            if human_test_sessions
            else 0.0,
            "human_test_injected_latency_median_ms_per_session": float(
                np.median(injected_test)
            )
            if human_test_sessions
            else 0.0,
            "human_test_injected_latency_p95_ms_per_session": float(
                np.percentile(injected_test, 95.0)
            )
            if human_test_sessions
            else 0.0,
            "human_test_injected_latency_mean_ms_per_request": float(injected_test.sum())
            / max(float(human_test_requests.sum()), 1.0),
            "human_test_requests_denied_t3": float(denied_test.sum()),
            "human_all_sessions": int(human_all.sum()),
            "human_all_sessions_affected_t1plus": int(np.count_nonzero(affected_all)),
            "human_all_sessions_affected_pct": 100.0
            * float(np.count_nonzero(affected_all))
            / max(int(human_all.sum()), 1),
            "human_all_injected_latency_total_ms": float(injected_all.sum()),
            "human_all_injected_latency_mean_ms_per_session": float(injected_all.mean())
            if human_all.any()
            else 0.0,
            "human_all_injected_latency_mean_ms_per_request": float(injected_all.sum())
            / max(float(human_all_requests.sum()), 1.0),
            "human_all_requests_denied_t3": float(denied_all.sum()),
            "tier2_modelled_delay_total_ms": float(
                injected_all[human_all_tier == Tier.T2].sum()
            ),
        },
        "family_scores_mean": family_by_class,
        "subtype_reports": subtype_reports,
    }


def _subsample(values: np.ndarray, maximum: int) -> List[float]:
    """Reduce a curve to at most ``maximum`` evenly spaced points."""
    if values.shape[0] <= maximum:
        return [float(value) for value in values]
    positions = np.linspace(0, values.shape[0] - 1, maximum).astype(int)
    return [float(value) for value in values[positions]]


def _tier_breakdown(tier: np.ndarray) -> Dict[str, Any]:
    """Return the tier counts and shares of a population."""
    counts = _tier_counts(tier)
    total = max(int(tier.shape[0]), 1)
    return {
        "sessions": int(tier.shape[0]),
        "tier_counts": counts,
        "tier_pct": {name: 100.0 * value / total for name, value in counts.items()},
    }


def _quarantine_diagnostics(
    tier: np.ndarray, raised: np.ndarray, reason: np.ndarray, graph_decisive: np.ndarray
) -> Dict[str, Any]:
    """Return the diagnostic breakdown of the quarantined sessions.

    ``graph_decisive`` sessions are the quarantines that would not have
    happened without the inter-session coordination families, therefore they
    are the proof that the graph layer carried the decision.
    """
    quarantined = tier == Tier.T3
    total = int(np.count_nonzero(quarantined))
    counts = {
        name: int(np.count_nonzero(reason[quarantined] == code))
        for code, name in T3_REASON_NAMES.items()
        if code != T3Reason.NONE
    }
    graph_decisive_count = int(np.count_nonzero(graph_decisive[quarantined]))
    graph_raised = raised[quarantined][:, 2] | raised[quarantined][:, 3]
    graph_participated = int(np.count_nonzero(graph_raised))
    denominator = max(total, 1)
    return {
        "t3_count": total,
        "t3_reason_counts": counts,
        "t3_reason_pct": {name: 100.0 * value / denominator for name, value in counts.items()},
        "t3_graph_decisive_count": graph_decisive_count,
        "t3_graph_decisive_pct": 100.0 * graph_decisive_count / denominator,
        "t3_graph_participated_count": graph_participated,
        "t3_graph_participated_pct": 100.0 * graph_participated / denominator,
    }


def _population_metrics(
    mask: np.ndarray,
    tier: np.ndarray,
    friction_ms: np.ndarray,
    requests: np.ndarray,
    denied: np.ndarray,
    raised: np.ndarray,
    reason: np.ndarray,
    graph_decisive: np.ndarray,
) -> Dict[str, Any]:
    """Return the response metrics of one population of a time window."""
    tiers = tier[mask]
    breakdown = _tier_breakdown(tiers)
    counts = breakdown["tier_counts"]
    total = max(breakdown["sessions"], 1)
    fluid = counts["T0"] + counts["T1"]
    population_requests = float(requests[mask].sum())
    population_friction = float(friction_ms[mask].sum())
    metrics: Dict[str, Any] = {
        "sessions": breakdown["sessions"],
        "tier_counts": counts,
        "tier_pct": breakdown["tier_pct"],
        "fluid_pct": 100.0 * fluid / total,
        "t1plus_pct": 100.0 * (total - counts["T0"]) / total,
        "t3_pct": 100.0 * counts["T3"] / total,
        "t2_pct": 100.0 * counts["T2"] / total,
        "t1_pct": 100.0 * counts["T1"] / total,
        "requests": population_requests,
        "friction_ms": population_friction,
        "friction_ms_per_request": population_friction / max(population_requests, 1.0),
        "requests_denied_t3": float(denied[mask].sum()),
    }
    metrics.update(_quarantine_diagnostics(tiers, raised[mask], reason[mask], graph_decisive[mask]))
    return metrics


def compute_phase_metrics(
    dataset: TrafficDataset,
    table: FeatureTable,
    decision: Decision,
    session_minute: np.ndarray,
    human_mask: np.ndarray,
    aggressive_mask: np.ndarray,
    chameleon_mask: np.ndarray,
    phase_windows: Sequence[Tuple[int, int]],
    phase_names: Sequence[str],
    friction_ms: np.ndarray,
) -> Dict[str, Any]:
    """Return the per minute, per phase and global metrics of a phased run.

    ``session_minute`` gives the minute index of every session, the three
    masks split the populations and ``friction_ms`` is the effective latency
    injected on every session, engine friction plus rehabilitation residual.
    """
    tier = np.asarray(decision.tier)
    raised = np.asarray(decision.raised)
    reason = np.asarray(decision.t3_reason)
    graph_decisive = np.asarray(decision.graph_decisive)
    requests = np.asarray(table["n_requests"], dtype=np.float64)
    denied = np.asarray(decision.denied_requests, dtype=np.float64)
    attacker_mask = aggressive_mask | chameleon_mask

    minutes = int(session_minute.max()) + 1 if session_minute.size else 0
    per_minute: List[Dict[str, Any]] = []
    cumulative_friction = 0.0
    cumulative_human_friction = 0.0
    for minute in range(minutes):
        in_minute = session_minute == minute
        phase_index = 0
        for index, (start, stop) in enumerate(phase_windows):
            if start <= minute < stop:
                phase_index = index
                break
        human = in_minute & human_mask
        aggressive = in_minute & aggressive_mask
        chameleon = in_minute & chameleon_mask
        attacker = in_minute & attacker_mask
        minute_friction = float(friction_ms[in_minute].sum())
        human_friction = float(friction_ms[human].sum())
        cumulative_friction += minute_friction
        cumulative_human_friction += human_friction
        human_metrics = _population_metrics(
            human, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        aggressive_metrics = _population_metrics(
            aggressive, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        chameleon_metrics = _population_metrics(
            chameleon, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        attacker_metrics = _population_metrics(
            attacker, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        per_minute.append(
            {
                "minute": minute,
                "phase": phase_names[phase_index],
                "human_sessions": human_metrics["sessions"],
                "ai_aggressive_sessions": aggressive_metrics["sessions"],
                "ai_chameleon_sessions": chameleon_metrics["sessions"],
                "human_fluid_pct": human_metrics["fluid_pct"],
                "human_t3_count": human_metrics["t3_count"],
                "human_t3_pct": human_metrics["t3_pct"],
                "human_t2_count": human_metrics["tier_counts"]["T2"],
                "human_t1plus_pct": human_metrics["t1plus_pct"],
                "ai_t3_pct": attacker_metrics["t3_pct"],
                "ai_t3_pct_aggressive": aggressive_metrics["t3_pct"],
                "ai_t3_pct_chameleon": chameleon_metrics["t3_pct"],
                "ai_t1plus_pct": attacker_metrics["t1plus_pct"],
                "ai_t3_reason_counts": attacker_metrics["t3_reason_counts"],
                "ai_t3_graph_decisive_pct": attacker_metrics["t3_graph_decisive_pct"],
                "friction_ms": minute_friction,
                "human_friction_ms": human_friction,
                "cumulative_friction_ms": cumulative_friction,
                "cumulative_human_friction_ms": cumulative_human_friction,
            }
        )

    per_phase: List[Dict[str, Any]] = []
    for index, (start, stop) in enumerate(phase_windows):
        in_phase = (session_minute >= start) & (session_minute < stop)
        human = in_phase & human_mask
        aggressive = in_phase & aggressive_mask
        chameleon = in_phase & chameleon_mask
        attacker = in_phase & attacker_mask
        human_metrics = _population_metrics(
            human, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        aggressive_metrics = _population_metrics(
            aggressive, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        chameleon_metrics = _population_metrics(
            chameleon, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        attacker_metrics = _population_metrics(
            attacker, tier, friction_ms, requests, denied, raised, reason, graph_decisive
        )
        per_phase.append(
            {
                "phase": phase_names[index],
                "start_minute": start,
                "end_minute": stop,
                "sessions": int(in_phase.sum()),
                "human_sessions": human_metrics["sessions"],
                "ai_aggressive_sessions": aggressive_metrics["sessions"],
                "ai_chameleon_sessions": chameleon_metrics["sessions"],
                "human_tier_counts": human_metrics["tier_counts"],
                "human_tier_pct": human_metrics["tier_pct"],
                "human_fluid_pct": human_metrics["fluid_pct"],
                "human_t1plus_pct": human_metrics["t1plus_pct"],
                "human_t3_count": human_metrics["t3_count"],
                "human_t3_pct": human_metrics["t3_pct"],
                "human_t2_count": human_metrics["tier_counts"]["T2"],
                "human_t2_pct": human_metrics["t2_pct"],
                "human_friction_ms": human_metrics["friction_ms"],
                "human_friction_ms_per_request": human_metrics["friction_ms_per_request"],
                "human_requests_denied_t3": human_metrics["requests_denied_t3"],
                "ai_tier_pct": attacker_metrics["tier_pct"],
                "ai_t3_count": attacker_metrics["t3_count"],
                "ai_t3_pct": attacker_metrics["t3_pct"],
                "ai_t3_pct_aggressive": aggressive_metrics["t3_pct"],
                "ai_t3_pct_chameleon": chameleon_metrics["t3_pct"],
                "ai_t1plus_pct": attacker_metrics["t1plus_pct"],
                "ai_friction_ms": attacker_metrics["friction_ms"],
                "ai_t3_reason_counts": attacker_metrics["t3_reason_counts"],
                "ai_t3_graph_decisive_pct": attacker_metrics["t3_graph_decisive_pct"],
                "ai_t3_graph_participated_pct": attacker_metrics["t3_graph_participated_pct"],
            }
        )

    overall_human = _population_metrics(
        human_mask, tier, friction_ms, requests, denied, raised, reason, graph_decisive
    )
    overall_aggressive = _population_metrics(
        aggressive_mask, tier, friction_ms, requests, denied, raised, reason, graph_decisive
    )
    overall_chameleon = _population_metrics(
        chameleon_mask, tier, friction_ms, requests, denied, raised, reason, graph_decisive
    )
    overall_attacker = _population_metrics(
        attacker_mask, tier, friction_ms, requests, denied, raised, reason, graph_decisive
    )
    overall = {
        "sessions": int(session_minute.shape[0]),
        "human_sessions": overall_human["sessions"],
        "ai_aggressive_sessions": overall_aggressive["sessions"],
        "ai_chameleon_sessions": overall_chameleon["sessions"],
        "human_tier_counts": overall_human["tier_counts"],
        "human_tier_pct": overall_human["tier_pct"],
        "human_fluid_pct": overall_human["fluid_pct"],
        "human_t1plus_pct": overall_human["t1plus_pct"],
        "human_t3_count": overall_human["t3_count"],
        "human_t3_pct": overall_human["t3_pct"],
        "human_t2_count": overall_human["tier_counts"]["T2"],
        "human_t2_pct": overall_human["t2_pct"],
        "human_friction_ms": overall_human["friction_ms"],
        "human_friction_ms_per_request": overall_human["friction_ms_per_request"],
        "human_requests_denied_t3": overall_human["requests_denied_t3"],
        "ai_tier_pct": overall_attacker["tier_pct"],
        "ai_t3_count": overall_attacker["t3_count"],
        "ai_t3_pct": overall_attacker["t3_pct"],
        "ai_t3_pct_aggressive": overall_aggressive["t3_pct"],
        "ai_t3_pct_chameleon": overall_chameleon["t3_pct"],
        "ai_t1plus_pct": overall_attacker["t1plus_pct"],
        "ai_friction_ms": overall_attacker["friction_ms"],
        "ai_t3_reason_counts": overall_attacker["t3_reason_counts"],
        "ai_t3_graph_decisive_pct": overall_attacker["t3_graph_decisive_pct"],
        "ai_t3_graph_participated_pct": overall_attacker["t3_graph_participated_pct"],
    }
    return {"per_minute": per_minute, "per_phase": per_phase, "overall": overall}
