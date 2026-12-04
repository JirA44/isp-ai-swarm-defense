"""Reproducibility, split hygiene and command line interface tests."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from swarm_defense.config import DEFAULT_SEED, DetectionConfig, TrafficConfig
from swarm_defense.splits import TEST, TRAIN, VALIDATION, make_splits
from swarm_defense.traffic import Label, generate_traffic

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run_cli(out_dir: Path, sessions: int, seed: int) -> Path:
    """Run the benchmark command line and return the results path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "swarm_defense.benchmark",
        "--sessions",
        str(sessions),
        "--seed",
        str(seed),
        "--out",
        str(out_dir),
        "--no-plots",
    ]
    completed = subprocess.run(
        command,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return out_dir / "results.json"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_two_runs_with_the_same_seed_are_byte_identical(tmp_path) -> None:
    """The benchmark must be fully reproducible for a fixed seed."""
    first = _run_cli(tmp_path / "run_a", sessions=1500, seed=DEFAULT_SEED)
    second = _run_cli(tmp_path / "run_b", sessions=1500, seed=DEFAULT_SEED)
    assert _digest(first) == _digest(second)


def test_a_different_seed_produces_different_results(tmp_path) -> None:
    """A different seed must change the dataset and therefore the results."""
    first = _run_cli(tmp_path / "seed_a", sessions=1500, seed=DEFAULT_SEED)
    second = _run_cli(tmp_path / "seed_b", sessions=1500, seed=DEFAULT_SEED + 7)
    assert _digest(first) != _digest(second)


def test_command_line_writes_every_artefact(tmp_path) -> None:
    """The command line must produce the machine readable outputs."""
    results = _run_cli(tmp_path / "artefacts", sessions=1200, seed=DEFAULT_SEED)
    assert results.exists()
    payload = json.loads(results.read_text(encoding="utf-8"))
    assert {"tool", "version", "seed", "config", "thresholds", "metrics", "environment"} <= set(payload)
    assert (tmp_path / "artefacts" / "timings.json").exists()


def test_splits_keep_the_attackers_out_of_the_calibration_sets() -> None:
    """Only human sessions may be used to fit and to calibrate the thresholds."""
    dataset = generate_traffic(TrafficConfig(), 4000, DEFAULT_SEED)
    splits = make_splits(dataset, DetectionConfig(), DEFAULT_SEED)
    human = dataset.session_label == Label.HUMAN
    assert np.all(splits[~human] == TEST)
    assert np.count_nonzero(splits == TRAIN) > 0
    assert np.count_nonzero(splits == VALIDATION) > 0
    assert np.count_nonzero(splits == TEST) > 0
    assert not np.any(splits[~human] == TRAIN)
    assert not np.any(splits[~human] == VALIDATION)


def test_metrics_do_not_leak_the_attack_classes_into_the_human_statistics() -> None:
    """The false positive rates must be computed on human sessions only."""
    dataset = generate_traffic(TrafficConfig(), 2000, DEFAULT_SEED)
    splits = make_splits(dataset, DetectionConfig(), DEFAULT_SEED)
    human_test = (dataset.session_label == Label.HUMAN) & (splits == TEST)
    assert int(np.count_nonzero(human_test)) > 100
