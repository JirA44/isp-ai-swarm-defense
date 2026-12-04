"""Multi-phase simulation tests.

The tests cover the composition of the four phases, the continuity of the
simulated hour, the calibration discipline, the absence of collateral damage
on the human population, the rehabilitation of the mitigated cells, the
coherence of the quarantine reason codes and the reproducibility of the run.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from swarm_defense.config import (
    DEFAULT_SEED,
    DetectionConfig,
    PhaseConfig,
    TierConfig,
    TrafficConfig,
)
from swarm_defense.phases import PHASE_NAMES, phase_windows, run_phases

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def phased_run(tmp_path_factory):
    """Run the default sixty minute simulation once and share it."""
    out_dir = tmp_path_factory.mktemp("phases_run")
    config = PhaseConfig(seed=DEFAULT_SEED, out_dir=str(out_dir))
    return run_phases(
        config,
        TrafficConfig(),
        DetectionConfig(),
        TierConfig(),
        write_plots=False,
    )


def _run_cli(out_dir: Path, seed: int) -> Path:
    """Run the multi-phase command line and return the results path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "swarm_defense.phases",
        "--minutes",
        "60",
        "--seed",
        str(seed),
        "--out",
        str(out_dir),
        "--no-plots",
        "--quiet",
    ]
    completed = subprocess.run(
        command,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return out_dir / "phases.json"


def _digest(path: Path) -> str:
    """Return the hexadecimal SHA256 digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_each_phase_carries_the_expected_population(phased_run) -> None:
    """The baseline and the rehabilitation carry humans only."""
    phases = phased_run["report"]["phases"]
    assert len(phases) == 4
    assert [phase["phase"] for phase in phases] == list(PHASE_NAMES)
    baseline, assault, chameleon, rehabilitation = phases
    assert baseline["human_sessions"] > 0
    assert baseline["ai_aggressive_sessions"] == 0
    assert baseline["ai_chameleon_sessions"] == 0
    assert assault["ai_aggressive_sessions"] > 0
    assert assault["ai_chameleon_sessions"] == 0
    assert chameleon["ai_chameleon_sessions"] > 0
    assert chameleon["ai_aggressive_sessions"] == 0
    assert rehabilitation["ai_aggressive_sessions"] == 0
    assert rehabilitation["ai_chameleon_sessions"] == 0
    assert all(phase["human_sessions"] > 0 for phase in phases)


def test_the_hour_is_covered_by_one_continuous_timestamp_stream(phased_run) -> None:
    """The sixty minutes must be a single stream and not sixty disjoint batches."""
    report = phased_run["report"]
    minutes = report["minutes"]
    assert len(minutes) == 60
    assert [record["minute"] for record in minutes] == list(range(60))
    assert phase_windows(60) == [(0, 15), (15, 30), (30, 45), (45, 60)]
    assert (
        sum(record["human_sessions"] for record in minutes)
        == report["population"]["human_sessions"]
    )
    assert (
        sum(record["ai_aggressive_sessions"] for record in minutes)
        == report["population"]["ai_aggressive_sessions"]
    )
    assert (
        sum(record["ai_chameleon_sessions"] for record in minutes)
        == report["population"]["ai_chameleon_sessions"]
    )
    dataset = phased_run["dataset"]
    starts = np.sort(dataset.session_start)
    assert float(starts.min()) >= 0.0
    assert float(starts.max()) <= 3600.0
    assert float(np.diff(starts).max()) < 60.0


def test_the_calibration_window_is_the_first_human_phase(phased_run) -> None:
    """The thresholds must be fitted on the human baseline and on nothing else."""
    report = phased_run["report"]
    calibration = report["calibration"]
    assert calibration["window"] == PHASE_NAMES[0]
    assert calibration["window_minutes"] == [0, 15]
    assert calibration["train_sessions"] > 0
    assert calibration["validation_sessions"] > 0
    assert calibration["held_out_sessions"] > 0
    assert (
        calibration["train_sessions"]
        + calibration["validation_sessions"]
        + calibration["held_out_sessions"]
        == report["phases"][0]["human_sessions"]
    )
    assert "proof_c1" in calibration["thresholds"]
    assert "proof_c2" in calibration["thresholds"]


def test_the_baseline_phase_never_quarantines_a_human(phased_run) -> None:
    """A false block during the human baseline would invalidate every metric."""
    baseline = phased_run["report"]["phases"][0]
    assert baseline["human_t3_count"] == 0
    assert baseline["human_requests_denied_t3"] == 0
    assert baseline["human_tier_counts"]["T3"] == 0
    assert baseline["human_fluid_pct"] >= 99.0


def test_the_rehabilitation_phase_leaves_no_human_above_tier_one(phased_run) -> None:
    """When the assault stops, the background traffic must be fluid again."""
    report = phased_run["report"]
    rehabilitation = report["phases"][3]
    assert rehabilitation["human_tier_counts"]["T2"] == 0
    assert rehabilitation["human_tier_counts"]["T3"] == 0
    assert rehabilitation["human_t3_count"] == 0
    assert rehabilitation["human_requests_denied_t3"] == 0
    assert rehabilitation["human_fluid_pct"] == 100.0
    records = report["rehabilitation"]
    assert all(record["attacker_cells_active"] == 0 for record in records[48:])
    assert records[-1]["attacker_cells_active"] == 0
    assert records[-1]["attacker_cells_released_cumulative"] >= 1
    assert records[-1]["residual_friction_ms"] == 0.0


def test_the_injected_friction_dissipates_after_the_assault(phased_run) -> None:
    """The friction must fall back once the malicious evidence stops."""
    report = phased_run["report"]
    minutes = report["minutes"]
    assault_friction = sum(record["friction_ms"] for record in minutes[15:45])
    rehabilitation_friction = sum(record["friction_ms"] for record in minutes[45:60])
    assert assault_friction > 0.0
    assert rehabilitation_friction < assault_friction
    overall = report["overall"]
    assert overall["human_friction_ms_per_request"] < 1.0
    assert overall["human_requests_denied_t3"] == 0


def test_the_quarantine_reason_codes_are_coherent(phased_run) -> None:
    """The diagnostic breakdown must add up and must separate the two attacks."""
    report = phased_run["report"]
    for phase in report["phases"]:
        counts = phase["ai_t3_reason_counts"]
        assert set(counts) == {"graph_coordination", "intra_session", "consensus"}
        assert sum(counts.values()) == phase["ai_t3_count"]
        assert 0.0 <= phase["ai_t3_graph_decisive_pct"] <= 100.0
    assault = report["phases"][1]
    assert assault["ai_t3_count"] > 0
    assert assault["ai_t3_reason_counts"]["intra_session"] == assault["ai_t3_count"]
    assert assault["ai_t3_graph_decisive_pct"] == 0.0


def test_the_chameleon_swarm_is_carried_by_the_coordination_graph(phased_run) -> None:
    """A bot that imitates a human can only be caught by the graph layer."""
    chameleon = phased_run["report"]["phases"][2]
    assert chameleon["ai_t3_pct_chameleon"] >= 90.0
    assert chameleon["ai_t3_graph_decisive_pct"] == 100.0
    assert chameleon["ai_t3_reason_counts"]["intra_session"] == 0
    assert chameleon["ai_t3_reason_counts"]["consensus"] > 0


def test_two_runs_with_the_same_seed_are_byte_identical(tmp_path) -> None:
    """The multi-phase run must be fully reproducible for a fixed seed."""
    first = _run_cli(tmp_path / "run_a", DEFAULT_SEED)
    second = _run_cli(tmp_path / "run_b", DEFAULT_SEED)
    assert _digest(first) == _digest(second)
    payload = json.loads(first.read_text(encoding="utf-8"))
    assert {"tool", "version", "seed", "config", "phases", "minutes", "overall"} <= set(payload)


def test_a_different_seed_produces_different_results(tmp_path) -> None:
    """A different seed must change the dataset and therefore the results."""
    first = _run_cli(tmp_path / "seed_a", DEFAULT_SEED)
    second = _run_cli(tmp_path / "seed_b", DEFAULT_SEED + 7)
    assert _digest(first) != _digest(second)


def test_the_command_line_writes_every_artefact(tmp_path) -> None:
    """The command line must produce the machine readable outputs."""
    results = _run_cli(tmp_path / "artefacts", DEFAULT_SEED)
    assert results.exists()
    assert (tmp_path / "artefacts" / "phases_latency.json").exists()
    payload = json.loads(results.read_text(encoding="utf-8"))
    assert len(payload["minutes"]) == 60
    assert len(payload["phases"]) == 4
    assert payload["population"]["ai_chameleon_sessions"] > 0
