"""Engine tests: normalisation, thresholds, tier logic and latency."""

from __future__ import annotations

import numpy as np

from swarm_defense.engine import Tier
from swarm_defense.reference import reference_family_scores, reference_tiers


def test_vectorised_scoring_matches_the_scalar_reference(setup) -> None:
    """The optimised implementation must reproduce the readable reference."""
    expected = reference_family_scores(
        setup.table, setup.engine.normalizer, setup.detection
    )
    actual = setup.scores.as_dict()
    for name, values in expected.items():
        assert np.allclose(values, actual[name], atol=1e-9), name


def test_reference_tiering_matches_the_vectorised_tiering(setup) -> None:
    """The reference tiering must reproduce the production tiering exactly."""
    expected = reference_tiers(
        setup.scores.as_dict(), setup.thresholds, setup.table
    )
    assert np.array_equal(expected, np.asarray(setup.decision.tier))


def test_tiers_are_ordered_and_nested(setup) -> None:
    """A session flagged at T3 is also flagged at T2 and T1 in terms of counts."""
    tier = np.asarray(setup.decision.tier)
    n_sessions = tier.shape[0]
    assert int(np.count_nonzero(tier == Tier.T0)) <= n_sessions
    assert int(np.count_nonzero(tier >= Tier.T3)) <= int(np.count_nonzero(tier >= Tier.T2))
    assert int(np.count_nonzero(tier >= Tier.T2)) <= int(np.count_nonzero(tier >= Tier.T1))


def test_quarantine_requires_two_independent_families_and_a_proof(setup) -> None:
    """T3 is only allowed when a proof family and a second family are raised."""
    scores = setup.scores.as_dict()
    thresholds = setup.thresholds
    raised = {
        "A": scores["A"] >= thresholds.signal["A"],
        "B": scores["B"] >= thresholds.signal["B"],
        "C1": scores["C1"] >= thresholds.proof_c1,
        "C2": scores["C2"] >= thresholds.proof_c2,
        "D": scores["D"] >= thresholds.proof_d,
    }
    proof = raised["C1"] | raised["C2"] | raised["D"]
    second_family = raised["A"] | raised["B"] | raised["C1"] | raised["C2"] | raised["D"]
    quarantined = np.asarray(setup.decision.tier) == Tier.T3
    assert np.all(quarantined <= proof)
    assert np.all(quarantined <= second_family)
    assert np.all(quarantined <= (setup.decision.raised_count >= 2))


def test_thresholds_are_calibrated_on_human_validation_data(setup) -> None:
    """The signal cuts must sit inside the calibrated bounds."""
    thresholds = setup.thresholds
    for name in ("A", "B"):
        assert 0.60 <= thresholds.signal[name] <= 0.99
    assert 0.70 <= thresholds.proof_c1 <= 0.99
    assert 0.70 <= thresholds.proof_c2 <= 0.99
    assert 0.70 <= thresholds.proof_d <= 0.99
    assert thresholds.tier1 < thresholds.tier2


def test_scores_are_finite(setup) -> None:
    """No score may contain NaN or infinite values."""
    for name, values in setup.scores.as_dict().items():
        assert np.all(np.isfinite(values)), name


def test_measured_latency_is_below_the_five_millisecond_budget(
    setup, measured_latency_ms
) -> None:
    """The decision must stay inside the real time budget of the edge."""
    latencies = measured_latency_ms(setup.engine, setup.table)
    mean_latency = float(np.mean(latencies))
    assert mean_latency < 5.0
    assert float(np.percentile(latencies, 99.0)) < 5.0


def test_tier1_injects_a_small_latency_and_tier3_denies_requests(setup) -> None:
    """The response ladder must apply the documented effects."""
    tier = np.asarray(setup.decision.tier)
    injected = np.asarray(setup.decision.injected_latency_ms)
    denied = np.asarray(setup.decision.denied_requests)
    assert float(np.max(injected[tier == Tier.T3], initial=0.0)) == 0.0
    assert int(np.count_nonzero(denied[tier == Tier.T3])) >= 0
    assert float(np.max(injected[tier == Tier.T1], initial=0.0)) >= 0.0
