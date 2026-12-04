"""Shared fixtures for the swarm defense test suite."""

from __future__ import annotations

import time
from types import SimpleNamespace

import numpy as np
import pytest

from swarm_defense.config import (
    BenchmarkConfig,
    DEFAULT_SEED,
    DetectionConfig,
    TierConfig,
    TrafficConfig,
)
from swarm_defense.engine import ResponseEngine
from swarm_defense.features import extract_features
from swarm_defense.metrics import compute_metrics
from swarm_defense.splits import TEST, TRAIN, VALIDATION, make_splits
from swarm_defense.traffic import Label, Subtype, generate_traffic

SESSION_COUNT = 6000


@pytest.fixture(scope="session")
def setup() -> SimpleNamespace:
    """Build a small but complete run reused by the functional tests."""
    traffic = TrafficConfig()
    detection = DetectionConfig()
    tiers = TierConfig()
    dataset = generate_traffic(traffic, SESSION_COUNT, DEFAULT_SEED)
    splits = make_splits(dataset, detection, DEFAULT_SEED)
    table = extract_features(dataset, detection)
    engine = ResponseEngine(detection, tiers)
    engine.fit(table, splits == TRAIN)
    scores = engine.score(table)
    thresholds = engine.calibrate(scores, splits == VALIDATION)
    decision = engine.decide(scores, table)
    metrics = compute_metrics(dataset, table, decision, splits, detection, tiers)
    return SimpleNamespace(
        traffic=traffic,
        detection=detection,
        tiers=tiers,
        dataset=dataset,
        splits=splits,
        table=table,
        engine=engine,
        scores=scores,
        thresholds=thresholds,
        decision=decision,
        metrics=metrics,
    )


@pytest.fixture(scope="session")
def subtype_mask(setup: SimpleNamespace):
    """Return a helper that selects the sessions of one traffic subtype."""

    def _mask(subtype: Subtype) -> np.ndarray:
        return setup.dataset.session_subtype == subtype

    return _mask


@pytest.fixture(scope="session")
def measured_latency_ms():
    """Return the batched latency measurement helper."""
    return _measure_latency_ms


def _measure_latency_ms(engine: ResponseEngine, table, batch_size: int = 32) -> np.ndarray:
    """Measure the per session decision latency with the batched method."""
    n_sessions = len(table["n_requests"])
    per_session = np.zeros(n_sessions, dtype=np.float64)
    for start in range(0, n_sessions, batch_size):
        stop = min(start + batch_size, n_sessions)
        subset = {name: values[start:stop] for name, values in table.values.items()}
        begin = time.perf_counter()
        scores = engine.score(subset)
        engine.decide(scores, subset)
        elapsed_ms = (time.perf_counter() - begin) * 1000.0
        per_session[start:stop] = elapsed_ms / (stop - start)
    return per_session
