"""Swarm defense: operator grade detection of AI driven network floods.

The package provides a deterministic simulator of edge traffic, a multi signal
feature extractor combining intra-session, inter-session graph and transport
level evidence, a graduated response engine operating four tiers and an
evaluation harness that measures false positive rate, detection rate and
decision latency on reproducible synthetic traffic.
"""

from .config import (
    BenchmarkConfig,
    DEFAULT_SEED,
    DetectionConfig,
    TierConfig,
    TrafficConfig,
)
from .engine import (
    Decision,
    FamilyScores,
    FeatureNormalizer,
    ResponseEngine,
    Thresholds,
    Tier,
)
from .features import FeatureTable, extract_features
from .metrics import compute_metrics, roc_auc, roc_curve
from .splits import make_splits
from .traffic import Label, Subtype, TrafficDataset, generate_traffic

__version__ = "1.0.0"

__all__ = [
    "BenchmarkConfig",
    "DEFAULT_SEED",
    "Decision",
    "DetectionConfig",
    "FamilyScores",
    "FeatureNormalizer",
    "FeatureTable",
    "Label",
    "ResponseEngine",
    "Subtype",
    "Thresholds",
    "Tier",
    "TierConfig",
    "TrafficConfig",
    "TrafficDataset",
    "compute_metrics",
    "extract_features",
    "generate_traffic",
    "make_splits",
    "roc_auc",
    "roc_curve",
]
