"""Graduated response engine: normalise, score, decide and mitigate.

The engine separates four operations.

1. The normaliser fits robust z-score statistics on a human training split.
2. The family scorer turns the raw features into five anomaly scores in the
   unit interval, combining several independent measurements per family.
3. The threshold calibrator derives the decision thresholds from a second,
   disjoint human validation split.
4. The decision function assigns a tier between 0 and 3 and computes the
   resulting friction.

A quarantine (tier 3) is never granted on a single indication: at least two
independent families must fire and one of them must be a group coordination
signal or a transport level impossibility signal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Dict, List, Sequence, Tuple

import numpy as np

from .config import (
    DetectionConfig,
    FAMILY_A_FEATURES,
    FAMILY_B_FEATURES,
    FAMILY_D_FEATURES,
    FAMILY_NAMES,
    FEATURE_SCALE_FLOORS,
    SUSPICIOUS_DIRECTION,
    TierConfig,
)
from .features import FeatureTable

NEUTRAL = 0.5


class Tier(IntEnum):
    """Graduated response levels."""

    T0 = 0
    T1 = 1
    T2 = 2
    T3 = 3


class T3Reason(IntEnum):
    """Diagnostic reason codes of a quarantine decision.

    ``GRAPH_COORDINATION`` means the quarantine was carried by the
    inter-session coordination layer, ``INTRA_SESSION`` means the quarantine
    was carried by intra-session and transport evidence only, and
    ``CONSENSUS`` means two independent proof families agreed.
    """

    NONE = 0
    GRAPH_COORDINATION = 1
    INTRA_SESSION = 2
    CONSENSUS = 3


T3_REASON_NAMES: Dict[T3Reason, str] = {
    T3Reason.NONE: "none",
    T3Reason.GRAPH_COORDINATION: "graph_coordination",
    T3Reason.INTRA_SESSION: "intra_session",
    T3Reason.CONSENSUS: "consensus",
}


@dataclass
class FeatureNormalizer:
    """Robust z-score normalisation fitted on human traffic only."""

    medians: Dict[str, float]
    scales: Dict[str, float]
    clip: float = 6.0

    @classmethod
    def fit(
        cls,
        table: FeatureTable,
        feature_names: Sequence[str],
        train_mask: np.ndarray,
        clip: float = 6.0,
    ) -> "FeatureNormalizer":
        """Fit the medians and robust scales on the masked training rows."""
        medians: Dict[str, float] = {}
        scales: Dict[str, float] = {}
        for name in feature_names:
            values = np.asarray(table[name], dtype=np.float64)[train_mask]
            finite = values[np.isfinite(values)]
            if finite.size == 0:
                medians[name] = 0.0
                scales[name] = 1.0
                continue
            median = float(np.median(finite))
            mad = float(np.median(np.abs(finite - median))) * 1.4826
            q25, q75 = np.percentile(finite, [25.0, 75.0])
            iqr = float(q75 - q25) / 1.349
            deviation = float(finite.std())
            if mad > 1e-9:
                scale = mad
            elif iqr > 1e-9:
                scale = iqr
            elif deviation > 1e-9:
                scale = deviation
            else:
                scale = 1.0
            medians[name] = median
            scales[name] = max(scale, FEATURE_SCALE_FLOORS.get(name, 0.0), 1e-6)
        return cls(medians=medians, scales=scales, clip=clip)

    def filled(self, name: str, values: np.ndarray) -> np.ndarray:
        """Replace undefined measurements by the human training median."""
        raw = np.asarray(values, dtype=np.float64)
        return np.where(np.isfinite(raw), raw, self.medians[name])

    def z(self, name: str, values: np.ndarray) -> np.ndarray:
        """Return the clipped robust z-score of a feature."""
        filled = self.filled(name, values)
        return np.clip((filled - self.medians[name]) / self.scales[name], -self.clip, self.clip)

    def anomaly(
        self,
        name: str,
        values: np.ndarray,
        slope: float,
        weight: np.ndarray | None = None,
    ) -> np.ndarray:
        """Return the anomaly score of a feature in the unit interval.

        The optional ``weight`` is a reliability factor in the unit interval.
        It shrinks the evidence of a session proportionally to the number of
        observations supporting the measurement, so a four request session can
        never accumulate the confidence of a four hundred request session.
        """
        z = self.z(name, values)
        if weight is not None:
            z = z * weight
        direction = float(SUSPICIOUS_DIRECTION[name])
        return 1.0 / (1.0 + np.exp(-slope * direction * z))


@dataclass
class FamilyScores:
    """The five anomaly family scores of every session."""

    A: np.ndarray
    B: np.ndarray
    C1: np.ndarray
    C2: np.ndarray
    D: np.ndarray

    def as_dict(self) -> Dict[str, np.ndarray]:
        """Return the family scores keyed by family name."""
        return {"A": self.A, "B": self.B, "C1": self.C1, "C2": self.C2, "D": self.D}

    def matrix(self) -> np.ndarray:
        """Return the family scores as a matrix ordered like ``FAMILY_NAMES``."""
        return np.column_stack([self.A, self.B, self.C1, self.C2, self.D])


@dataclass
class Thresholds:
    """Decision thresholds calibrated on the human validation split.

    ``signal`` holds the cut points of the two intra-session families.  The
    three remaining families are calibrated with their own proof cut, because
    they are the families that authorise a quarantine.
    """

    signal: Dict[str, float]
    tier1: float
    tier2: float
    proof_c1: float
    proof_c2: float
    proof_d: float

    def as_dict(self) -> Dict[str, object]:
        """Return the thresholds as a plain dictionary."""
        return {
            "signal": {name: float(value) for name, value in self.signal.items()},
            "tier1": float(self.tier1),
            "tier2": float(self.tier2),
            "proof_c1": float(self.proof_c1),
            "proof_c2": float(self.proof_c2),
            "proof_d": float(self.proof_d),
        }


@dataclass
class Decision:
    """Outcome of the graduated response engine for every session."""

    tier: np.ndarray
    scores: FamilyScores
    raised: np.ndarray
    raised_count: np.ndarray
    threat_score: np.ndarray
    injected_latency_ms: np.ndarray
    denied_requests: np.ndarray
    t3_reason: np.ndarray
    graph_decisive: np.ndarray

    @property
    def n_sessions(self) -> int:
        """Number of sessions scored."""
        return int(self.tier.shape[0])


def _sigmoid(values: np.ndarray) -> np.ndarray:
    """Numerically stable logistic function."""
    return 0.5 * (1.0 + np.tanh(0.5 * values))


def _physical_violation(table: FeatureTable, config: DetectionConfig) -> np.ndarray:
    """Return the sessions whose traffic breaks a browser impossibility rule.

    A browser always announces its language and carries cookies, and a human
    inter-arrival time is never quantised on a ten millisecond grid.  These
    rules are absolute: they do not rely on a statistical tail of the human
    population, because a statistical tail would flag the natural noise of the
    feature instead of a real impossibility.
    """
    requests = np.asarray(table["n_requests"], dtype=np.float64)
    enough = requests >= config.min_evidence_requests

    grid_share = np.asarray(table["timer_grid_share"], dtype=np.float64)
    grid_count = np.asarray(table["timer_grid_count"], dtype=np.float64)
    grid_violation = (
        np.isfinite(grid_share)
        & (grid_share >= config.grid_violation_share)
        & (grid_count >= config.min_grid_count)
    )

    language_rate = np.asarray(table["no_accept_language_rate"], dtype=np.float64)
    language_count = np.asarray(table["no_accept_language_count"], dtype=np.float64)
    language_violation = (
        np.isfinite(language_rate)
        & (language_rate >= config.header_violation_rate)
        & (language_count >= config.min_violation_count)
    )

    cookie_rate = np.asarray(table["no_cookie_rate"], dtype=np.float64)
    cookie_count = np.asarray(table["no_cookie_count"], dtype=np.float64)
    cookie_violation = (
        np.isfinite(cookie_rate)
        & (cookie_rate >= config.header_violation_rate)
        & (cookie_count >= config.min_violation_count)
    )

    return enough & (grid_violation | language_violation | cookie_violation)


class ResponseEngine:
    """Fit, calibrate and apply the graduated response."""

    def __init__(self, detection: DetectionConfig, tiers: TierConfig) -> None:
        """Create an engine with the given detection and tier configuration."""
        self.detection = detection
        self.tiers = tiers
        self.normalizer: FeatureNormalizer | None = None
        self.thresholds: Thresholds | None = None

    @property
    def normalised_features(self) -> Tuple[str, ...]:
        """Return the feature names used by the normaliser."""
        return tuple(SUSPICIOUS_DIRECTION)

    def fit(self, table: FeatureTable, train_mask: np.ndarray) -> FeatureNormalizer:
        """Fit the normaliser on the human training rows."""
        self.normalizer = FeatureNormalizer.fit(
            table,
            self.normalised_features,
            train_mask,
            clip=self.detection.z_clip,
        )
        return self.normalizer

    def score(self, table: FeatureTable) -> FamilyScores:
        """Compute the five family anomaly scores of every session."""
        if self.normalizer is None:
            raise RuntimeError("the normaliser must be fitted before scoring")
        normalizer = self.normalizer
        slope = self.detection.anomaly_slope
        requests = np.asarray(table["n_requests"], dtype=np.float64)
        reliability = requests / (requests + self.detection.evidence_prior)
        low_evidence = requests < self.detection.low_evidence_requests
        bulk = (np.asarray(table["max_response_bytes"]) >= self.detection.bulk_transfer_bytes) & (
            requests <= self.detection.bulk_transfer_max_requests
        )

        components_a = []
        for name in FAMILY_A_FEATURES:
            components_a.append(normalizer.anomaly(name, table[name], slope, reliability))
        stack_a = np.column_stack(components_a)
        asset_position = FAMILY_A_FEATURES.index("asset_ratio")
        fanout_position = FAMILY_A_FEATURES.index("page_fanout")
        stack_a[bulk, asset_position] = NEUTRAL
        stack_a[bulk, fanout_position] = NEUTRAL
        score_a = stack_a.mean(axis=1)
        score_a = np.where(low_evidence, NEUTRAL, score_a)

        components_b = [
            normalizer.anomaly(name, table[name], slope, reliability)
            for name in FAMILY_B_FEATURES
        ]
        score_b = np.column_stack(components_b).mean(axis=1)
        score_b = np.where(low_evidence, NEUTRAL, score_b)

        density_z = normalizer.z("coord_density", table["coord_density"])
        tight_z = normalizer.z("coord_tight_gap_ratio", table["coord_tight_gap_ratio"])
        variation_z = -normalizer.z("coord_rate_cv", table["coord_rate_cv"])
        weights = self.detection.c1_weights
        score_c1 = _sigmoid(
            self.detection.c1_intercept
            + weights[0] * density_z
            + weights[1] * tight_z
            + weights[2] * variation_z
        )

        correlation_z = normalizer.z("coord_profile_corr", table["coord_profile_corr"])
        score_c2 = _sigmoid(self.detection.c2_intercept + self.detection.c2_weight * correlation_z)

        score_d = np.where(
            _physical_violation(table, self.detection), 1.0, NEUTRAL
        )

        return FamilyScores(A=score_a, B=score_b, C1=score_c1, C2=score_c2, D=score_d)

    def calibrate(self, scores: FamilyScores, validation_mask: np.ndarray) -> Thresholds:
        """Derive the decision thresholds from the human validation rows.

        The cut point of a family is the 99.5th percentile of its score over
        the human validation population, bounded to the interval
        ``[signal_floor, signal_ceiling]`` so that no family becomes
        structurally unusable.  The proof families use the same quantile with
        their own floor, because a quarantine requires one of them.
        """
        signal: Dict[str, float] = {}
        for name in ("A", "B"):
            values = scores.as_dict()[name][validation_mask]
            finite = values[np.isfinite(values)]
            quantile = (
                float(np.percentile(finite, self.detection.signal_quantile * 100.0))
                if finite.size
                else self.detection.signal_floor
            )
            signal[name] = min(
                max(quantile, self.detection.signal_floor), self.detection.signal_ceiling
            )
        maximum = scores.matrix().max(axis=1)
        validation_max = maximum[validation_mask]
        tier1 = max(
            float(np.percentile(validation_max, self.detection.tier1_quantile * 100.0)),
            self.detection.tier1_floor,
        )
        tier2 = max(
            float(np.percentile(validation_max, self.detection.tier2_quantile * 100.0)),
            self.detection.tier2_floor,
        )
        proof_quantile = self.detection.proof_quantile * 100.0
        proof_c1 = max(
            self.detection.proof_c1,
            float(np.percentile(scores.C1[validation_mask], proof_quantile)),
        )
        proof_c2 = max(
            self.detection.proof_c2,
            float(np.percentile(scores.C2[validation_mask], proof_quantile)),
        )
        proof_d = max(
            self.detection.proof_d,
            float(np.percentile(scores.D[validation_mask], proof_quantile)),
        )
        self.thresholds = Thresholds(
            signal=signal,
            tier1=tier1,
            tier2=tier2,
            proof_c1=proof_c1,
            proof_c2=proof_c2,
            proof_d=proof_d,
        )
        return self.thresholds

    def decide(self, scores: FamilyScores, table: FeatureTable) -> Decision:
        """Assign a response tier to every session and quantify the friction."""
        if self.thresholds is None:
            raise RuntimeError("the thresholds must be calibrated before deciding")
        thresholds = self.thresholds
        matrix = scores.matrix()
        raised = np.column_stack(
            [
                scores.A >= thresholds.signal["A"],
                scores.B >= thresholds.signal["B"],
                scores.C1 >= thresholds.proof_c1,
                scores.C2 >= thresholds.proof_c2,
                scores.D >= thresholds.proof_d,
            ]
        )
        raised_count = raised.sum(axis=1)
        maximum = matrix.max(axis=1)
        proof = raised[:, 2] | raised[:, 3] | raised[:, 4]

        tier = np.zeros(matrix.shape[0], dtype=np.int8)
        tier[maximum >= thresholds.tier1] = Tier.T1
        tier[(maximum >= thresholds.tier2) | (raised_count >= 2)] = Tier.T2
        tier[(raised_count >= 2) & proof] = Tier.T3

        graph_raised = raised[:, 2] | raised[:, 3]
        proof_count = raised[:, 2:].sum(axis=1)
        count_without_graph = raised[:, 0].astype(np.int64) + raised[:, 1] + raised[:, 4]
        survives_without_graph = (count_without_graph >= 2) & raised[:, 4]
        graph_decisive = ~survives_without_graph
        reason = np.zeros(matrix.shape[0], dtype=np.int8)
        quarantined = tier == Tier.T3
        reason[quarantined & graph_decisive & (proof_count >= 2)] = T3Reason.CONSENSUS
        reason[quarantined & graph_decisive & (proof_count < 2)] = T3Reason.GRAPH_COORDINATION
        reason[quarantined & ~graph_decisive] = T3Reason.INTRA_SESSION

        ordered = np.sort(matrix, axis=1)
        threat = ordered[:, -2]

        requests = np.asarray(table["n_requests"], dtype=np.float64)
        duration = np.asarray(table["duration_s"], dtype=np.float64)
        injected = np.where(tier == Tier.T1, requests * self.tiers.tier1_latency_ms, 0.0)
        rate_per_second = self.tiers.tier2_rate_limit_rpm / 60.0
        served_seconds = requests / max(rate_per_second, 1e-9)
        extra_seconds = np.maximum(served_seconds - duration, 0.0)
        injected = injected + np.where(tier == Tier.T2, extra_seconds * 1000.0, 0.0)
        denied = np.where(tier == Tier.T3, requests, 0.0)

        return Decision(
            tier=tier,
            scores=scores,
            raised=raised,
            raised_count=raised_count,
            threat_score=threat,
            injected_latency_ms=injected,
            denied_requests=denied,
            t3_reason=reason,
            graph_decisive=graph_decisive,
        )


def t3_reason_counts(decision: Decision) -> Dict[str, int]:
    """Return the number of quarantined sessions per diagnostic reason code."""
    reason = np.asarray(decision.t3_reason)
    counts: Dict[str, int] = {}
    for code, name in T3_REASON_NAMES.items():
        if code == T3Reason.NONE:
            continue
        counts[name] = int(np.count_nonzero(reason == code))
    return counts
