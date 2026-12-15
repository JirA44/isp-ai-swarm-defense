"""Famille C3 : invariance structurelle de parcours (insensible au jitter temporel).

Les familles C1 (densite de coordination) et C2 (accord d'empreinte temporelle)
perdent leur signal lorsque l'attaquant randomise ses pauses. Un essaim
programatique conserve en revanche un *ordre de parcours* et un *profil de
tailles de reponse* correles : C3 mesure cette invariance par correlation de
rang de Spearman intra-cohorte, sans jamais dependre du temps.

Discipline de calibration alignee sur le reste du moteur :
- neutralite sous `min_requests` requetes ;
- ponderation de fiabilite `n / (n + reliability_k)` ;
- aucune dependance externe (numpy uniquement).
"""

from __future__ import annotations

import numpy as np

DEFAULT_GRID_SIZE = 32


def _rankdata(values: np.ndarray) -> np.ndarray:
    """Rangs denses (moyenne des ex aequo) comme `scipy.stats.rankdata`."""

    values = np.asarray(values, dtype=np.float64)
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(values.shape[0], dtype=np.float64)
    sorted_values = values[order]
    index = 0
    total = values.shape[0]
    while index < total:
        stop = index
        while stop + 1 < total and sorted_values[stop + 1] == sorted_values[index]:
            stop += 1
        average = (index + stop) / 2.0 + 1.0
        for position in range(index, stop + 1):
            ranks[order[position]] = average
        index = stop + 1
    return ranks


def _spearman_rows(matrix: np.ndarray) -> np.ndarray:
    """Matrice de correlation de Spearman entre les lignes d'une matrice."""

    ranks = np.apply_along_axis(_rankdata, 1, matrix)
    centered = ranks - ranks.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(centered, axis=1, keepdims=True)
    norms[norms == 0.0] = 1.0
    normalized = centered / norms
    return normalized @ normalized.T


def compute_family_c3_scores(
    resource_sequences,
    cohort_ids,
    *,
    top_k: int = 3,
    min_requests: int = 5,
    reliability_k: float = 60.0,
    grid_size: int = DEFAULT_GRID_SIZE,
) -> np.ndarray:
    """Score C3 (0..1) d'invariance structurelle par session.

    Parameters
    ----------
    resource_sequences:
        Sequence de valeurs par session (identifiants de page normalises,
        tailles de reponse, ou tout scalaire decrivant le parcours).
    cohort_ids:
        Identifiant de cohorte par session (les sessions sans cohorte ne sont
        pas comparees entre elles).
    top_k:
        Nombre de meilleurs correspondants averages pour robuste au bruit.
    min_requests:
        En dessous de ce nombre de requetes, le score est strictement nul.
    reliability_k:
        Constante de la ponderation de fiabilite `n / (n + reliability_k)`.
    grid_size:
        Nombre de points de la grille de remontee (normalise les longueurs).
    """

    sequences = [np.asarray(sequence, dtype=np.float64).ravel() for sequence in resource_sequences]
    cohort_ids = np.asarray(cohort_ids)
    n_sessions = len(sequences)
    scores = np.zeros(n_sessions, dtype=np.float64)
    if n_sessions == 0:
        return scores

    lengths = np.array([sequence.size for sequence in sequences], dtype=np.int64)
    eligible = lengths >= min_requests
    if not eligible.any():
        return scores

    grid = np.linspace(0.0, 1.0, grid_size)
    resampled = np.zeros((n_sessions, grid_size), dtype=np.float64)
    for index, sequence in enumerate(sequences):
        if not eligible[index]:
            continue
        source = np.linspace(0.0, 1.0, sequence.size)
        resampled[index] = np.interp(grid, source, sequence)

    for cohort in np.unique(cohort_ids):
        mask = (cohort_ids == cohort) & eligible
        indices = np.flatnonzero(mask)
        if indices.size < 2:
            continue
        correlations = _spearman_rows(resampled[indices])
        np.fill_diagonal(correlations, -1.0)
        k = int(min(top_k, indices.size - 1))
        if k < 1:
            continue
        top_matches = np.partition(correlations, -k, axis=1)[:, -k:]
        raw = np.clip(top_matches.mean(axis=1), 0.0, 1.0)
        weights = lengths[indices] / (lengths[indices] + reliability_k)
        scores[indices] = raw * weights
    return scores
