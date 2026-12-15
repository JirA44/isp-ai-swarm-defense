"""Tests de la famille C3 (invariance structurelle, neutre en temps)."""

from __future__ import annotations

import numpy as np
import pytest

from swarm_defense.family_c3 import compute_family_c3_scores


def test_c3_short_session_neutrality():
    sequences = [
        np.array([1.0, 2.0, 3.0, 4.0]),
        np.array([1.0, 2.0, 3.0, 4.0]),
        np.array([10.0, 20.0]),
    ]
    scores = compute_family_c3_scores(sequences, np.array([1, 1, 1]), min_requests=5)
    assert np.all(scores == 0.0)


def test_c3_detects_structural_swarm_despite_jitter():
    rng = np.random.default_rng(20261203)
    swarm = [np.linspace(10, 500, 30) + rng.normal(0, 1.5, 30) for _ in range(5)]
    humans = [rng.uniform(10, 500, size=30) for _ in range(5)]
    scores = compute_family_c3_scores(swarm + humans, np.array([0] * 5 + [1] * 5))
    assert scores[:5].mean() > 0.25
    assert scores[5:].mean() < 0.10
    assert scores[:5].mean() > scores[5:].mean() * 3.0


def test_c3_reliability_weighting_monotonicity():
    short = [np.arange(10, dtype=np.float64) for _ in range(4)]
    long = [np.arange(120, dtype=np.float64) for _ in range(4)]
    scores_short = compute_family_c3_scores(short, np.zeros(4, dtype=int))
    scores_long = compute_family_c3_scores(long, np.zeros(4, dtype=int))
    assert np.all(scores_long > scores_short)
    expected_ratio = (120.0 / 180.0) / (10.0 / 70.0)
    np.testing.assert_allclose(scores_long / scores_short, expected_ratio, rtol=1e-6)


def test_c3_isolated_session_returns_zero():
    scores = compute_family_c3_scores([np.arange(25, dtype=np.float64)], np.array([42]))
    assert scores[0] == 0.0


def test_c3_deterministic_reproducibility():
    rng = np.random.default_rng(20261203)
    sequences = [rng.normal(100, 20, size=20) for _ in range(12)]
    cohorts = np.array([0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2])
    first = compute_family_c3_scores(sequences, cohorts)
    second = compute_family_c3_scores(sequences, cohorts)
    np.testing.assert_array_equal(first, second)


def test_c3_is_invariant_to_monotone_transform():
    """Spearman est invariant a toute transformation monotone des valeurs.

    C3 ne lit pas le temps : il compare des rangs de parcours. Deux sessions
    qui parcourent les memes ressources dans le meme ordre obtiennent le meme
    score, quelle que soit l'echelle des valeurs (tailles de reponse).
    """

    rng = np.random.default_rng(7)
    base = np.linspace(0, 100, 40)
    plain = [base + rng.normal(0, 0.01, 40) for _ in range(4)]
    transformed = [np.exp(sequence) for sequence in plain]
    scores_plain = compute_family_c3_scores(plain, np.zeros(4, dtype=int))
    scores_transformed = compute_family_c3_scores(transformed, np.zeros(4, dtype=int))
    np.testing.assert_allclose(scores_plain, scores_transformed, rtol=1e-6)


def test_c3_reacts_to_independent_value_noise():
    """Un bruit independant casse les rangs : le score doit baisser."""

    rng = np.random.default_rng(13)
    base = np.linspace(0, 100, 40)
    ordered = [base + rng.normal(0, 0.01, 40) for _ in range(4)]
    noisy = [rng.uniform(0, 100, 40) for _ in range(4)]
    scores_ordered = compute_family_c3_scores(ordered, np.zeros(4, dtype=int))
    scores_noisy = compute_family_c3_scores(noisy, np.zeros(4, dtype=int))
    assert scores_ordered.mean() > scores_noisy.mean()


def test_c3_matches_scipy_spearman():
    scipy_stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(11)
    matrix = rng.normal(size=(6, 12))
    from swarm_defense.family_c3 import _spearman_rows

    mine = _spearman_rows(matrix)
    theirs, _ = scipy_stats.spearmanr(matrix, axis=1)
    np.testing.assert_allclose(mine, theirs, atol=1e-9)
