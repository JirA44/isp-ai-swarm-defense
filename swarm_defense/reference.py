"""Reference implementation used to verify the vectorised scoring path.

Every quantity is recomputed with plain Python loops and scalar arithmetic.  The
test suite compares the reference output with the vectorised engine output, so a
mistake in the vectorised path cannot silently change the published metrics.
"""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np

from .config import (
    DetectionConfig,
    FAMILY_A_FEATURES,
    FAMILY_B_FEATURES,
    FAMILY_D_FEATURES,
    SUSPICIOUS_DIRECTION,
    TierConfig,
)
from .engine import FamilyScores, FeatureNormalizer, NEUTRAL, Thresholds, Tier


def _anomaly(
    normalizer: FeatureNormalizer,
    name: str,
    value: float,
    slope: float,
    direction: int,
    weight: float,
) -> float:
    """Return the anomaly score of a single measurement."""
    if not math.isfinite(value):
        value = normalizer.medians[name]
    z = (value - normalizer.medians[name]) / normalizer.scales[name]
    z = max(-normalizer.clip, min(normalizer.clip, z)) * weight
    return 1.0 / (1.0 + math.exp(-slope * direction * z))


def _z(normalizer: FeatureNormalizer, name: str, value: float) -> float:
    """Return the clipped z-score of a single measurement."""
    if not math.isfinite(value):
        value = normalizer.medians[name]
    z = (value - normalizer.medians[name]) / normalizer.scales[name]
    return max(-normalizer.clip, min(normalizer.clip, z))


def _violates_browser_rules(table, index: int, config: DetectionConfig) -> bool:
    """Return whether the session breaks an absolute browser rule."""
    if float(table["n_requests"][index]) < config.min_evidence_requests:
        return False
    grid_share = float(table["timer_grid_share"][index])
    grid_count = float(table["timer_grid_count"][index])
    if (
        math.isfinite(grid_share)
        and grid_share >= config.grid_violation_share
        and grid_count >= config.min_grid_count
    ):
        return True
    language_rate = float(table["no_accept_language_rate"][index])
    language_count = float(table["no_accept_language_count"][index])
    if (
        math.isfinite(language_rate)
        and language_rate >= config.header_violation_rate
        and language_count >= config.min_violation_count
    ):
        return True
    cookie_rate = float(table["no_cookie_rate"][index])
    cookie_count = float(table["no_cookie_count"][index])
    if (
        math.isfinite(cookie_rate)
        and cookie_rate >= config.header_violation_rate
        and cookie_count >= config.min_violation_count
    ):
        return True
    return False


def reference_family_scores(
    table, normalizer: FeatureNormalizer, config: DetectionConfig
) -> Dict[str, np.ndarray]:
    """Recompute the five family scores with scalar loops."""
    n_sessions = len(table["n_requests"])
    score_a = np.zeros(n_sessions, dtype=np.float64)
    score_b = np.zeros(n_sessions, dtype=np.float64)
    score_c1 = np.zeros(n_sessions, dtype=np.float64)
    score_c2 = np.zeros(n_sessions, dtype=np.float64)
    score_d = np.zeros(n_sessions, dtype=np.float64)
    directions = SUSPICIOUS_DIRECTION
    for index in range(n_sessions):
        requests = float(table["n_requests"][index])
        reliability = requests / (requests + config.evidence_prior)
        low_evidence = requests < config.low_evidence_requests
        bulk = (
            float(table["max_response_bytes"][index]) >= config.bulk_transfer_bytes
            and requests <= config.bulk_transfer_max_requests
        )
        components_a = []
        for name in FAMILY_A_FEATURES:
            value = _anomaly(
                normalizer,
                name,
                float(table[name][index]),
                config.anomaly_slope,
                directions[name],
                reliability,
            )
            if bulk and name in ("asset_ratio", "page_fanout"):
                value = NEUTRAL
            components_a.append(value)
        average_a = sum(components_a) / len(components_a)
        score_a[index] = NEUTRAL if low_evidence else average_a

        components_b = []
        for name in FAMILY_B_FEATURES:
            components_b.append(
                _anomaly(
                    normalizer,
                    name,
                    float(table[name][index]),
                    config.anomaly_slope,
                    directions[name],
                    reliability,
                )
            )
        score_b[index] = NEUTRAL if low_evidence else sum(components_b) / len(components_b)

        density = _z(normalizer, "coord_density", float(table["coord_density"][index]))
        tight = _z(normalizer, "coord_tight_gap_ratio", float(table["coord_tight_gap_ratio"][index]))
        variation = _z(normalizer, "coord_rate_cv", float(table["coord_rate_cv"][index]))
        weights = config.c1_weights
        linear = (
            config.c1_intercept
            + weights[0] * density
            + weights[1] * tight
            - weights[2] * variation
        )
        score_c1[index] = 0.5 * (1.0 + math.tanh(0.5 * linear))

        correlation = _z(
            normalizer, "coord_profile_corr", float(table["coord_profile_corr"][index])
        )
        linear_c2 = config.c2_intercept + config.c2_weight * correlation
        score_c2[index] = 0.5 * (1.0 + math.tanh(0.5 * linear_c2))

        if low_evidence:
            score_d[index] = NEUTRAL
        elif _violates_browser_rules(table, index, config):
            score_d[index] = 1.0
        else:
            score_d[index] = NEUTRAL
    return {"A": score_a, "B": score_b, "C1": score_c1, "C2": score_c2, "D": score_d}


def reference_tiers(
    scores: Dict[str, np.ndarray], thresholds: Thresholds, table
) -> np.ndarray:
    """Recompute the tier assignment with scalar loops."""
    n_sessions = len(table["n_requests"])
    tiers = np.zeros(n_sessions, dtype=np.int8)
    for index in range(n_sessions):
        values = {
            "A": float(scores["A"][index]),
            "B": float(scores["B"][index]),
            "C1": float(scores["C1"][index]),
            "C2": float(scores["C2"][index]),
            "D": float(scores["D"][index]),
        }
        raised = [
            values["A"] >= thresholds.signal["A"],
            values["B"] >= thresholds.signal["B"],
            values["C1"] >= thresholds.proof_c1,
            values["C2"] >= thresholds.proof_c2,
            values["D"] >= thresholds.proof_d,
        ]
        raised_count = sum(1 for flag in raised if flag)
        maximum = max(values.values())
        proof = raised[2] or raised[3] or raised[4]
        tier = Tier.T0
        if maximum >= thresholds.tier1:
            tier = Tier.T1
        if maximum >= thresholds.tier2 or raised_count >= 2:
            tier = Tier.T2
        if raised_count >= 2 and proof:
            tier = Tier.T3
        tiers[index] = tier
    return tiers
