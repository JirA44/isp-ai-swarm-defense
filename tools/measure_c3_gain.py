"""Mesure du gain potentiel de la famille C3, sans modifier le moteur canonique.

Ce script ne touche pas au `ResponseEngine` : il mesure la separation de la
famille C3 entre populations humaines et essaims disperses (`ai_hardened_scatter`)
sur le jeu simule, et simule le taux de quarantaine T3 qu'on obtiendrait si C3
devenait une famille de preuve avec un seuil calibre sur le split humain de
validation (regle de calibration du moteur : aucun seuil derive d'un attaquant).

Usage :
    python -m tools.measure_c3_gain --sessions 20000 --seed 20261203
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from swarm_defense import DetectionConfig, ResponseEngine, TierConfig, extract_features, generate_traffic, make_splits
from swarm_defense.family_c3 import compute_family_c3_scores
from swarm_defense.traffic import Label, Subtype


def _sequences_from_dataset(dataset, representation: str = "bytes") -> list[np.ndarray]:
    """Construit, pour chaque session, la sequence de parcours selon la representation."""

    sequences: list[np.ndarray] = []
    offsets = dataset.request_offsets
    if representation == "bytes":
        values = dataset.request_bytes.astype(np.float64)
    elif representation == "page":
        values = dataset.request_page.astype(np.float64)
    elif representation == "status":
        values = dataset.request_status.astype(np.float64)
    elif representation == "page_bytes":
        values = dataset.request_page.astype(np.float64) * 1000.0 + dataset.request_bytes.astype(np.float64)
    else:
        raise ValueError(f"representation inconnue: {representation}")
    for index in range(dataset.n_sessions):
        begin = offsets[index]
        end = offsets[index + 1]
        sequences.append(values[begin:end])
    return sequences


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gain potentiel de la famille C3")
    parser.add_argument("--sessions", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=20261203)
    parser.add_argument("--out", default="results/facteur_g/c3_gain.json")
    parser.add_argument(
        "--representation",
        default="bytes",
        choices=("bytes", "page", "status", "page_bytes"),
        help="grandeur utilisee comme sequence de parcours",
    )
    args = parser.parse_args(argv)

    detection = DetectionConfig()
    dataset = generate_traffic(TrafficConfigShim(), args.sessions, seed=args.seed)
    splits = make_splits(dataset, detection, seed=args.seed)
    table = extract_features(dataset, detection)

    engine = ResponseEngine(detection, TierConfig())
    engine.fit(table, splits == 0)
    scores = engine.score(table)
    engine.calibrate(scores, splits == 1)

    sequences = _sequences_from_dataset(dataset, args.representation)
    c3 = compute_family_c3_scores(sequences, dataset.session_cohort)
    human_mask = splits == 0
    validation_mask = splits == 1
    cut = float(np.percentile(c3[validation_mask], 99.5))

    labels = np.asarray(dataset.session_label)
    subtypes = np.asarray(dataset.session_subtype)

    def _rate(mask: np.ndarray) -> float:
        if not mask.any():
            return 0.0
        return float((c3[mask] >= cut).mean())

    scatter_mask = subtypes == int(Subtype.AI_HARDENED_SCATTER)
    swarm_mask = subtypes == int(Subtype.AI_HARDENED_SWARM)
    disguised_mask = subtypes == int(Subtype.AI_DISGUISED)

    report = {
        "seed": args.seed,
        "sessions": args.sessions,
        "c3_cut_validation_p995": cut,
        "human_rate_train": _rate(human_mask),
        "human_rate_validation": _rate(validation_mask),
        "ai_disguised_rate": _rate(disguised_mask),
        "ai_hardened_swarm_rate": _rate(swarm_mask),
        "ai_hardened_scatter_rate": _rate(scatter_mask),
        "c3_mean_human": float(c3[human_mask].mean()) if human_mask.any() else 0.0,
        "c3_mean_scatter": float(c3[scatter_mask].mean()) if scatter_mask.any() else 0.0,
        "engine_t3_scatter_baseline": float(
            (np.asarray(engine.decide(scores, table).tier) == 3)[scatter_mask].mean()
        )
        if scatter_mask.any()
        else 0.0,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


class TrafficConfigShim:
    """Config de trafic par defaut (meme instance que swarm_defense.traffic)."""

    def __new__(cls):
        from swarm_defense.traffic import TrafficConfig

        return TrafficConfig()


if __name__ == "__main__":
    raise SystemExit(main())
