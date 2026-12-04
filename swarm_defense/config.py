"""Central configuration for the swarm defense simulator.

Every experiment is fully described by the dataclasses defined here.  Frozen
dataclasses guarantee that a benchmark run cannot mutate its own configuration
halfway through, which keeps runs reproducible and auditable.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Tuple

DEFAULT_SEED = 20261203


@dataclass(frozen=True)
class TrafficConfig:
    """Population mix and arrival process of the synthetic traffic generator.

    The ratios below describe the composition of the generated population and are
    normalised internally, so only their relative proportions matter.  Every human
    edge case (fast accessibility browsing, slow connections, very short sessions,
    very long sessions, bulk transfers and NAT congregation) is part of the human
    population and is therefore measured inside the false positive rate.
    """

    human_normal_ratio: float = 0.470
    human_fast_ratio: float = 0.060
    human_slow_ratio: float = 0.030
    human_short_ratio: float = 0.020
    human_long_ratio: float = 0.008
    human_bulk_ratio: float = 0.010
    human_nat_ratio: float = 0.020
    ai_disguised_ratio: float = 0.180
    ai_hardened_swarm_ratio: float = 0.100
    ai_hardened_scatter_ratio: float = 0.062

    day_seconds: float = 86400.0
    uniform_human_arrival: bool = False
    human_cohorts: int = 4000
    nat_cohorts: int = 3
    attack_cohorts: int = 8
    swarm_anchors: int = 8
    swarm_spacing_seconds: float = 0.80
    swarm_jitter_seconds: float = 0.18
    scatter_spacing_seconds: float = 55.0
    scatter_jitter_seconds: float = 25.0
    nat_rush_count: int = 4
    nat_rush_span_seconds: float = 900.0
    human_rush_share: float = 0.70
    template_length: int = 64
    timestamp_resolution: float = 0.001

    def as_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary, used to make results files self describing."""
        return asdict(self)


@dataclass(frozen=True)
class DetectionConfig:
    """Feature extraction, calibration and tiering parameters.

    The normalisation statistics are fitted on a human training split only.  The
    decision thresholds are calibrated on a second, disjoint human validation
    split, so the measured false positive rate is reported on a third, untouched
    human test split.  Attacker traffic is never used for fitting or calibration.
    """

    coordination_window_seconds: float = 5.0
    profile_length: int = 32
    neighbour_count: int = 12
    candidate_multiplier: int = 2
    fingerprint_top: int = 3
    gap_window: int = 17
    cohort_window: int = 17
    entropy_bins: int = 13
    gap_entropy_bins: int = 10
    min_profile_samples: int = 16
    low_evidence_requests: int = 5
    bulk_transfer_bytes: int = 5_000_000
    bulk_transfer_max_requests: int = 40
    train_ratio: float = 0.40
    validation_ratio: float = 0.30
    test_ratio: float = 0.30
    signal_quantile: float = 0.995
    tier1_quantile: float = 0.990
    tier2_quantile: float = 0.999
    signal_floor: float = 0.70
    tier1_floor: float = 0.62
    tier2_floor: float = 0.75
    proof_c1: float = 0.90
    proof_c2: float = 0.90
    proof_d: float = 0.92
    proof_quantile: float = 0.995
    evidence_prior: float = 60.0
    min_rate_requests: int = 30
    min_missing_count: int = 5
    min_grid_count: int = 15
    min_violation_count: int = 10
    min_evidence_requests: int = 10
    grid_violation_share: float = 0.50
    header_violation_rate: float = 0.50
    min_entropy_requests: int = 8
    signal_ceiling: float = 0.95
    c1_intercept: float = -3.5
    c2_intercept: float = -2.0
    c1_weights: Tuple[float, float, float] = (0.35, 1.00, 0.80)
    c2_weight: float = 1.20
    anomaly_slope: float = 1.8
    z_clip: float = 6.0
    bulk_guard_requests: int = 40

    def as_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary, used to make results files self describing."""
        return asdict(self)


@dataclass(frozen=True)
class TierConfig:
    """Parameters of the graduated response applied to a suspicious session.

    Tier 0 is transparent, tier 1 injects a small verifiable delay (a simulated
    verifiable delay function), tier 2 applies a biological rate ceiling and tier
    3 diverts the session to a honeypot.
    """

    tier1_latency_ms: float = 3.0
    tier2_rate_limit_rpm: float = 60.0
    tier2_extra_latency_ms: float = 0.0
    honeypot_response_ms: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary, used to make results files self describing."""
        return asdict(self)


@dataclass(frozen=True)
class PhaseConfig:
    """Runtime parameters of the multi-phase adversarial simulation.

    The simulation replays one hour of edge traffic in four consecutive
    phases.  The first phase carries human traffic only and calibrates the
    normal signature, the second phase mounts a progressive assault of
    aggressive bots, the third phase replays the assault with chameleon bots
    that imitate human behaviour but keep their swarm coordination, and the
    fourth phase carries human traffic only again so that the automatic
    rehabilitation can be observed.
    """

    minutes: int = 60
    seed: int = DEFAULT_SEED
    out_dir: str = "results"
    humans_per_minute: int = 54
    ai_aggressive_per_minute: int = 120
    ai_chameleon_per_minute: int = 40
    phase_minutes: int = 15
    ramp_steps: int = 3
    ramp_weights: Tuple[float, ...] = (0.25, 0.60, 1.00)
    attack_cohorts: int = 64
    swarm_cohorts: int = 4
    swarm_anchors: int = 20
    train_ratio: float = 0.60
    validation_ratio: float = 0.30
    rehabilitation_minutes: int = 3
    friction_decay_per_minute: float = 0.50
    latency_batch_size: int = 32
    float_precision: int = 6

    def as_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary, used to make results files self describing."""
        return asdict(self)


@dataclass(frozen=True)
class BenchmarkConfig:
    """Runtime parameters of the benchmark command line entry point."""

    sessions: int = 120000
    seed: int = DEFAULT_SEED
    out_dir: str = "results"
    latency_batch_size: int = 32
    float_precision: int = 6

    def as_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary, used to make results files self describing."""
        return asdict(self)


FAMILY_A_FEATURES: Tuple[str, ...] = (
    "asset_ratio",
    "error_rate",
    "requests_per_page",
    "page_fanout",
    "back_nav_rate",
)

FAMILY_B_FEATURES: Tuple[str, ...] = (
    "dt_log_entropy",
    "dt_cv",
    "dt_lag1_autocorr",
)

FAMILY_D_FEATURES: Tuple[str, ...] = (
    "no_accept_language_rate",
    "no_cookie_rate",
    "timer_grid_share",
)

SUSPICIOUS_DIRECTION: Dict[str, int] = {
    "asset_ratio": -1,
    "error_rate": 1,
    "requests_per_page": -1,
    "page_fanout": 1,
    "back_nav_rate": -1,
    "dt_log_entropy": -1,
    "dt_cv": -1,
    "dt_lag1_autocorr": 1,
    "no_accept_language_rate": 1,
    "no_cookie_rate": 1,
    "timer_grid_share": 1,
    "coord_density": 1,
    "coord_profile_corr": 1,
    "coord_gap_entropy": -1,
    "coord_tight_gap_ratio": 1,
    "coord_rate_cv": -1,
}

FAMILY_NAMES: Tuple[str, ...] = ("A", "B", "C1", "C2", "D")

FEATURE_SCALE_FLOORS: Dict[str, float] = {
    "coord_profile_corr": 0.10,
    "coord_density": 0.50,
    "coord_gap_entropy": 0.25,
    "coord_tight_gap_ratio": 0.05,
    "coord_rate_cv": 0.10,
}
