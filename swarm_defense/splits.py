"""Deterministic calibration splits.

The simulator never calibrates on attacker traffic.  Human sessions are split
into three disjoint partitions: a training partition used to fit the robust
normalisation statistics, a validation partition used to derive the decision
thresholds, and a test partition that is only read when the final metrics are
computed.  Attackers are assigned to the test partition exclusively.
"""

from __future__ import annotations

import numpy as np

from .config import DetectionConfig
from .traffic import Label, TrafficDataset

TRAIN = 0
VALIDATION = 1
TEST = 2


def make_splits(dataset: TrafficDataset, config: DetectionConfig, seed: int) -> np.ndarray:
    """Return the split identifier of every session."""
    rng = np.random.default_rng(np.random.SeedSequence(seed).spawn(3)[2])
    n_sessions = dataset.n_sessions
    splits = np.full(n_sessions, TEST, dtype=np.int8)
    human_index = np.flatnonzero(dataset.session_label == Label.HUMAN)
    shuffled = human_index[rng.permutation(human_index.shape[0])]
    n_train = int(round(config.train_ratio * shuffled.shape[0]))
    n_validation = int(round(config.validation_ratio * shuffled.shape[0]))
    splits[shuffled[:n_train]] = TRAIN
    splits[shuffled[n_train:n_train + n_validation]] = VALIDATION
    return splits
