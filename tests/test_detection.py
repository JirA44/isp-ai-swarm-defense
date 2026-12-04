"""Detection quality tests: false positives, edge cases and attack detection."""

from __future__ import annotations

import numpy as np

from swarm_defense.engine import Tier
from swarm_defense.splits import TEST
from swarm_defense.traffic import Label, Subtype

HUMAN_EDGE_SUBTYPES = (
    Subtype.HUMAN_FAST,
    Subtype.HUMAN_SLOW,
    Subtype.HUMAN_SHORT,
    Subtype.HUMAN_LONG,
    Subtype.HUMAN_BULK,
    Subtype.HUMAN_NAT,
)


def test_false_positive_rate_at_tier3_stays_below_the_budget(setup, subtype_mask) -> None:
    """The quarantine policy must not block a meaningful share of humans."""
    false_positives = setup.metrics["false_positives"]
    assert false_positives["t3_pct"] <= 0.5
    assert false_positives["t3_count"] == 0
    assert false_positives["human_test_sessions"] > 1000


def test_human_edge_cases_are_never_quarantined(setup, subtype_mask) -> None:
    """Accessibility, short, long, bulk and NAT traffic must stay unblocked."""
    for subtype in HUMAN_EDGE_SUBTYPES:
        mask = subtype_mask(subtype)
        assert mask.any()
        tiers = setup.decision.tier[mask]
        assert int(np.count_nonzero(tiers == Tier.T3)) == 0
        assert float(np.max(tiers)) <= Tier.T2


def test_bulk_transfer_sessions_are_not_treated_as_scrapers(setup, subtype_mask) -> None:
    """A large transfer has few assets by nature and must not be penalised."""
    mask = subtype_mask(Subtype.HUMAN_BULK)
    bulk = setup.decision.tier[mask]
    assert int(np.count_nonzero(bulk >= Tier.T2)) == 0


def test_short_sessions_cannot_accumulate_evidence(setup, subtype_mask) -> None:
    """A session with too few requests cannot raise any signal."""
    mask = subtype_mask(Subtype.HUMAN_SHORT)
    assert int(np.count_nonzero(setup.decision.tier[mask] >= Tier.T1)) == 0


def test_disguised_attackers_are_quarantined(setup, subtype_mask) -> None:
    """A scraper with human timing must be detected and quarantined."""
    mask = subtype_mask(Subtype.AI_DISGUISED) & (setup.splits == TEST)
    tiers = setup.decision.tier[mask]
    rate = float(np.count_nonzero(tiers == Tier.T3)) / float(tiers.shape[0])
    assert rate >= 0.80


def test_swarm_coordination_is_detected_by_the_graph_layer(setup, subtype_mask) -> None:
    """The coordination families must separate synchronised swarms from humans."""
    swarm = subtype_mask(Subtype.AI_HARDENED_SWARM)
    human = setup.dataset.session_label == Label.HUMAN
    score_c2 = setup.scores.C2
    score_c1 = setup.scores.C1
    assert float(np.mean(score_c2[swarm])) > 0.80
    assert float(np.mean(score_c2[swarm])) > float(np.mean(score_c2[human])) + 0.5
    assert float(np.mean(score_c1[swarm])) > float(np.mean(score_c1[human])) + 0.3
    rate = float(np.count_nonzero(setup.decision.tier[swarm] == Tier.T3)) / float(np.count_nonzero(swarm))
    assert rate >= 0.80


def test_hardened_scatter_is_reported_as_a_known_limitation(setup, subtype_mask) -> None:
    """The decorator that breaks the group signature must stay a documented miss."""
    mask = subtype_mask(Subtype.AI_HARDENED_SCATTER)
    tiers = setup.decision.tier[mask]
    rate = float(np.count_nonzero(tiers == Tier.T3)) / float(tiers.shape[0])
    assert rate < 0.20


def test_mitigation_rate_at_tier1_plus_is_reported(setup, subtype_mask) -> None:
    """Every attacker class must have a measured mitigation rate."""
    for name, report in setup.metrics["detection"]["by_class"].items():
        assert 0.0 <= report["mitigated_t1plus_pct"] <= 100.0


def test_friction_cost_on_human_traffic_is_negligible(setup, subtype_mask) -> None:
    """The injected latency per human request must stay imperceptible."""
    friction = setup.metrics["friction"]
    assert friction["human_test_injected_latency_mean_ms_per_request"] < 5.0
    assert friction["human_test_sessions_affected_pct"] < 5.0
    assert friction["human_test_requests_denied_t3"] == 0
