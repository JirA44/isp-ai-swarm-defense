# Swarm Defense

**Operator-grade detection of AI-driven network floods, measured â€” not asserted.**

Swarm Defense is a reproducible research platform for the defensive side of the AI
flood problem. It simulates edge traffic, extracts multi-signal evidence
(intra-session behaviour, inter-session coordination, transport impossibility),
applies a graduated four-tier response and measures false positives, detection
rates and decision latency on a held-out human population.

It answers one question honestly: **what can an operator actually detect at the
edge without hurting legitimate users?**

![Benchmark result](docs/benchmark_results.png)

> Read this first: every number below comes from one reproducible command, run on
> this machine with seed 20261203 (canonical run of 04/12/2026, see
> [Reproducibility](#reproducibility)). The simulator is synthetic, so these are
> *benchmarks on synthetic traffic*, not claims about production networks. The
> limits section states exactly what the numbers do and do not prove.

---

## Headline results

Command: `python -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results`

Canonical run: **04/12/2026 03:48:35 â€“ 03:49:04** (Paris local time), measured on this
machine (Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6). The quality metrics are
identical for the three runs made with that seed (`results.json` SHA256
`91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`); the timing
figures below are the **median** of those three runs, the observed minâ€“max range
being given in the detail column.

| Metric | Value | Detail |
| --- | --- | --- |
| Sessions / requests simulated | 120 000 / 7 386 472 | 77 065 human, 22 417 disguised AI, 20 518 hardened AI |
| False positive rate at T3 (quarantine) | **0.004325 %** | 1 human session out of 23 119 in the held-out test split |
| False positive rate at T2 (rate limit) | 0.0735 % | 17 human sessions out of 23 119 |
| True positive rate at T3, disguised AI | **100.00 %** | 22 417 / 22 417 sessions quarantined |
| True positive rate at T3, hardened AI | 61.64 % | 12 647 / 20 518 sessions; 98.77 % of the synchronised swarms, 0.40 % of the scattered ones |
| True positive rate at T3, all attackers | 81.67 % | 35 064 / 42 935 attacker sessions |
| Mitigation rate at T1+ , disguised AI | 100.00 % | every session slowed or quarantined |
| ROC area under curve | 0.9533 | operating point at FPR 0.0043 % |
| Decision latency, mean per session | 0.0433 ms | measured, batches of 32; median of 3 runs (range 0.0239 â€“ 0.0480 ms) |
| Decision latency, p99 per session | 0.2712 ms | budget was 5 ms; median of 3 runs (range 0.0653 â€“ 0.3087 ms) |
| Friction on human traffic | 0.0957 ms per request | 0.89 % of human sessions in the held-out test split touched, 22 requests ever diverted |
| Wall clock for the full run | 26.6 s | generation, features, scoring, metrics and figures; median of 3 runs (range 23.1 â€“ 32.6 s) |

![ROC curve](docs/roc.png)

---

## Why a graduated response

A binary block/quarantine decision is unusable on a real edge: one false
positive on a paying customer is a support ticket, and one missed flood is an
incident. Swarm Defense therefore never blocks on a single signal.

| Tier | Action | Trigger |
| --- | --- | --- |
| **T0** | pass through, nothing recorded | no family above its cut |
| **T1** | micro-friction (simulated proof-of-work, +3 ms per request) | one family above its cut |
| **T2** | rate limiting (60 requests/minute modelled) | two families above their cut |
| **T3** | quarantine: requests diverted to a honeypot | **two independent families above their cut, one of which must be a proof family** |

The proof families are:

* **C1 â€” coordination density and synchronisation**: cohort density, share of
  sub-five-second gaps, regularity of the request cadence.
* **C2 â€” timing fingerprint agreement**: the mean correlation of the three
  strongest timing-profile matches inside the cohort. Profiles are compared
  after removing their common shape, so shared browsing habits do not look like
  shared scripts.
* **D â€” transport impossibility**: absolute rules that a browser cannot break
  (no `Accept-Language`, no cookie, or half of the inter-arrival times landing
  on a ten-millisecond grid). D never fires on a statistical tail of the human
  population, because a statistical tail would flag natural noise.

A human session can therefore only be quarantined when two *independent* lines
of evidence agree, one of them being a group or impossibility proof.

---

## The five signal families

| Family | Question it answers | Examples |
| --- | --- | --- |
| **A** | does the session look like a scraper? | asset ratio, error rate, requests per page, page fan-out, back-navigation rate |
| **B** | is the timing machine-like? | inter-arrival entropy, coefficient of variation, lag-1 autocorrelation |
| **C1** | is the session part of a synchronised group? | cohort density, tight-gap ratio, cadence regularity |
| **C2** | does the session share a timing fingerprint? | timing-profile correlation inside the cohort |
| **D** | does the transport break a browser rule? | missing `Accept-Language`, missing cookie, timer grid |

Every family score is a bounded 0â€“1 score. The normalisation statistics
(median and robust scale) are fitted on **human training traffic only**.

---

## Calibration discipline (the part that makes the numbers meaningful)

* **Train split (40 % of human traffic)** â€” fits the normalisation statistics.
* **Validation split (30 % of human traffic)** â€” derives every threshold:
  the 99.5th percentile of each family score, the T1 and T2 cuts and the proof
  cuts.
* **Test split (30 % of human traffic, never touched)** â€” measures the false
  positive rate. Every FPR in this README comes from that split.
* **Attacker traffic is never used for fitting or calibration.** It only appears
  in the test split, so no attacker statistic can leak into a threshold.

Additional safeguards:

* **Evidence reliability weighting** â€” a count-based measurement is weighted by
  `n / (n + 60)`, so a four-request session can never accumulate the confidence
  of a four-hundred-request session.
* **Bulk-transfer neutrality** â€” a large download has few assets by nature, so
  the asset-ratio and fan-out terms are neutralised for bulk sessions.
* **Short-session neutrality** â€” below five requests, no family can be raised.

---

## Multi-Phase Adversarial Simulation (60-minute stress test)

The benchmark above answers *"does it detect?"*. The multi-phase simulation
answers the harder question: **does it detect an evolving attack without
harming legitimate traffic, and does it let go when the attack stops?**

```bash
python -m swarm_defense.phases --minutes 60 --seed 20261203 --out results
```

Canonical multi-phase run: **04/12/2026 03:50:41** and **03:50:47** (Paris local
time), measured on this machine with the same seed. Both runs produce the same
`results/phases.json` (SHA256
`b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`); the latencies
below are the median of the two runs.

![Multi-phase adversarial simulation](docs/benchmark_phases.png)

*Left panel*: per-minute curves on one continuous 60-minute timestamp stream
(human fluidity, attacker T1+ and attacker T3) with the four phase bands.
*Right panel*: tier distribution per phase, humans versus attackers.

### The four phases

| Phase | Window | What happens | Traffic |
| --- | --- | --- | --- |
| **P1 â€” baseline** | minutes 0â€“14 | calibration window, humans only | 790 human sessions |
| **P2 â€” aggressive assault** | minutes 15â€“29 | scrapers, saturation, injection attempts, progressive ramp | 814 human + 1 110 aggressive AI |
| **P3 â€” chameleon swarm** | minutes 30â€“44 | browser-like AI: complete assets, few errors, browser headers, natural pauses â€” but a coordinated swarm | 818 human + 600 chameleon AI |
| **P4 â€” rehabilitation** | minutes 45â€“59 | no attacker left, mitigation ledger decays | 818 human |

### Measured results

| Phase | Human fluidity (T0/T1) | Humans quarantined (T3) | Aggressive AI at T3 | Chameleon AI at T3 | AI at T1+ | T3 carried by the graph | Mean decision latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1 baseline | 99.62 % | **0** | â€“ | â€“ | â€“ | â€“ | 0.0453 ms |
| P2 aggressive assault | 100.00 % | **0** | **100.00 %** | â€“ | 100.00 % | 0.00 % | 0.0319 ms |
| P3 chameleon swarm | 100.00 % | **0** | â€“ | **99.83 %** | 100.00 % | **100.00 %** | 0.0380 ms |
| P4 rehabilitation | 100.00 % | **0** | â€“ | â€“ | â€“ | â€“ | 0.0319 ms |
| **Whole hour** | **99.91 %** | **0** | **100.00 %** | **99.83 %** | 100.00 % | 35.05 % | 0.0358 ms |

Totals: 4 950 sessions and 309 180 requests on one continuous timeline, of
which 3 240 human, 1 110 aggressive AI and 600 chameleon AI.

**What the numbers say**

* **Who detects what.** P2 is caught by the intra-session and transport
  families alone (100 % `intra_session`): the coordination graph is not
  needed. P3 is caught by the graph alone (100 % `consensus` = C1 + C2):
  without the coordination layer, none of those 600 sessions would have been
  isolated.
* **Zero collateral damage.** Not one human session was quarantined in the
  whole hour (0 out of 3 240 human sessions, 0 request diverted, 3 human
  sessions at T2 only).
* **Chameleon detection is partial.** 599 quarantines out of 600 = 99.83 %.
  The single miss is reported, not hidden.
* **Automatic rehabilitation.** The last attack cell is released at minute 47
  (three minutes after the last evidence); from minute 47 on, no attack cell
  is active and human fluidity is 100.00 % for the rest of P4.
* **Cost.** Decision latency 0.0358 ms per session (p50 0.0265 ms,
  p95 0.0704 ms, p99 0.1937 ms), human friction 0.0993 ms per request â€” measured
  on this machine, seed 20261203, multi-phase runs of 04/12/2026 03:50:41 and
  03:50:47.

### What this simulation does not prove

* **The thresholds are frozen after P1.** They are calibrated once on the
  15-minute human window and then applied unchanged to the attack phases.
  That is the point of the test â€” the cuts generalise to attack conditions
  instead of being re-tuned per phase â€” but it also means the simulation does
  not exercise the production need for a rolling recalibration window.
* **"Zero human blocked" is density dependent.** 54 human sessions per minute
  over 15 minutes gives 711 calibration sessions (474 train + 237 validation),
  that is about 0.79 calibration session per second, and 790 human sessions on
  the whole P1 window (about 0.88 session per second). That is the density at
  which the 99.5 % quantiles were calibrated; a busier edge would need a longer
  or a wider calibration window, and the FPR would not stay at zero by
  construction.
* **It is still synthetic traffic.** The phases replay the generator's
  assumptions with a time structure. They show that the detector behaves
  sensibly under an evolving attack and releases it afterwards; they do not
  replace a measurement on real traffic.

### Where these numbers come from

| Artifact | Content |
| --- | --- |
| `results/phases.json` | per-minute, per-phase and overall metrics, calibration record, population, rehabilitation ledger |
| `results/phases_latency.json` | measured decision latency per minute |
| `results/benchmark_phases.png` | the figure above |
| `docs/PRESENTATION.md` | five-phase pitch plan (FR + EN) with the anticipated FAQ |

Reproducibility: two runs with the same seed produce a byte-identical
`results/phases.json`, a different seed produces a different one â€” asserted
in `tests/test_phases.py`.

Calibration discipline is preserved inside the simulation: the thresholds are
derived **only** from the P1 human window (474 train / 237 validation / 79
held-out human sessions), so no attacker statistic can leak into the cuts.

Full presentation plan with the anticipated FAQ: **[docs/PRESENTATION.md](docs/PRESENTATION.md)**.

---

## Reproducibility

```bash
python -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results
```

Canonical run used for every figure of this README: **04/12/2026 03:48:35 â€“ 03:49:04**
(Paris local time), executed from the repository root on this machine
(Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6, matplotlib 3.10.8).

* Two runs with the same seed produce **byte-identical** `results.json`.
* A different seed produces a different result set.
* The test suite asserts both properties (`tests/test_reproducibility.py`).
* The three canonical runs of 04/12/2026 03:48â€“03:49 produced the same
  `results.json` (SHA256 `91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`);
  `results/timings.json` holds the **median** of their wall-clock measurements,
  with the minâ€“max range of each metric in its `canonical_provenance` block.
* The multi-phase simulation was run twice on 04/12/2026 03:50 with the same
  seed and produced the same `results/phases.json` (SHA256
  `b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`);
  `results/phases_latency.json` holds the median of the two runs.

Artefacts written to `--out`:

| File | Content |
| --- | --- |
| `results.json` | configuration, thresholds, every metric, environment |
| `timings.json` | runtime and measured decision latency |
| `benchmark_results.png` | tier distribution, family scores, friction, latency |
| `roc.png` | ROC curve with the operating point |

---

## Installation

Cross-platform (Linux, macOS, Windows) — requires Python 3.10+, only numpy and matplotlib (no OS-specific dependencies). CI runs the full test suite on all three platforms.

```bash
python -m pip install -r requirements.txt   # numpy, matplotlib
python -m pip install -e .                  # optional, for the console script
python -m pytest -q                         # 33 tests
```

Python 3.10 or newer. Only `numpy` and `matplotlib` are required at runtime.

## Library usage

```python
from swarm_defense import (
    BenchmarkConfig, DetectionConfig, TierConfig, TrafficConfig,
    extract_features, generate_traffic, make_splits, ResponseEngine, Tier,
)

dataset = generate_traffic(TrafficConfig(), 20_000, seed=20261203)
detection = DetectionConfig()
splits = make_splits(dataset, detection, seed=20261203)
table = extract_features(dataset, detection)

engine = ResponseEngine(detection, TierConfig())
engine.fit(table, splits == 0)                     # human train split
scores = engine.score(table)
engine.calibrate(scores, splits == 1)              # human validation split
decision = engine.decide(scores, table)

print(decision.tier[:10])                          # 0..3
print(engine.thresholds.as_dict())                 # the calibrated cuts
```

---

## What the simulator contains

| Population | Share of sessions | Purpose |
| --- | --- | --- |
| `human_normal` | 48.8 % | baseline browsing |
| `human_fast` | 6.2 % | fast typists, short think time |
| `human_slow` | 3.1 % | accessibility profiles, long pauses |
| `human_short` | 2.1 % | one-page visits |
| `human_long` | 0.8 % | very long sessions |
| `human_bulk` | 1.1 % | large file downloads |
| `human_nat` | 2.1 % | congestion behind a shared NAT egress |
| `ai_disguised` | 18.7 % | scraper with human timing marginal |
| `ai_hardened_swarm` | 10.6 % | browser mimic sharing a timing template |
| `ai_hardened_scatter` | 6.5 % | browser mimic with a randomised template |

---

## Limits â€” what these numbers do not prove

Honesty is a feature of this project, so the boundaries are explicit.

1. **The traffic is synthetic.** The simulator encodes reasonable assumptions
   about browsers, scrapers and swarms. It is not a capture of a real network.
   Real traffic will produce different distributions and different thresholds.
2. **The scattered hardened AI is a deliberate miss.** 0.40 % of
   `ai_hardened_scatter` sessions are quarantined. A decorator that randomises
   the timing template per session destroys the group signature, and the
   coordination layer cannot recover it. The system degrades to T1/T2 there.
   Reporting 61.64 % as a global "hardened AI" rate hides this; the per-variant
   numbers are in `results.json`.
3. **Human NAT egress is the hardest benign case.** 0.08 % of NAT sessions are
   quarantined and 19.66 % receive at least micro-friction, because a
   congested egress legitimately looks dense. A production deployment should
   pair this detector with an operator-managed egress reputation list.
4. **One session, one verdict.** The engine scores sessions independently; it
   has no cross-session case management, no analyst workflow and no appeal
   path. It is a signal layer, not a SOC.
5. **The thresholds are not production thresholds.** They are calibrated on
   this simulator's human traffic. Recalibration on your own traffic is
   mandatory before any deployment, and the calibration discipline above is
   what makes that possible.
6. **Friction is modelled, not measured against real users.** The 3 ms T1
   penalty is a simulation of a proof-of-work challenge. Its user-visible cost
   has to be validated with real devices.

---

## Method

* **Perimeter** â€” edge/operator side of the flood problem, defence only. No
  offensive tooling, no payload generation, no exploit code.
* **Reference** â€” the simulator is deterministic and seeded; the reference
  implementation in `swarm_defense/reference.py` recomputes every score with
  scalar loops and is asserted to match the vectorised engine to 1e-9.
* **Audit** â€” the risk is not missing an attacker, it is harming a paying
  customer. Every design decision favours the false-positive budget.
* **Tests** â€” 33 tests: detection quality, edge cases, threshold monotonicity,
  vectorised/reference equivalence, latency budget, reproducibility, split
  hygiene, multi-phase simulation (phase composition, zero false positive on
  humans, rehabilitation dissipation, reason-code coherence, chameleon
  detection by the graph layer, seeded reproducibility).
* **Practical qualification** â€” the benchmark is the qualification: the
  detector is exercised on 120 000 sessions including the benign edge cases
  that break naive detectors.
* **Progressive usage** â€” T0 â†’ T1 â†’ T2 â†’ T3 is the deployment ladder; each tier
  is observable before the next one is enabled.
* **Evidence** â€” every figure in this README is reproduced by the command
  above and stored in `results.json`.

---

## Call for collaboration

This is an open research platform and it is better with more eyes. Areas where
help is genuinely useful:

* **Real traffic corpora.** The largest weakness is the synthetic generator. A
  sanitised, consented capture of real browser traffic (or an anonymised
  public dataset such as the MAWI or UNSW/NCTU traces) would replace the
  assumptions with measurements. Contributors with access to an operator
  network can share aggregate feature distributions instead of raw flows.
* **Adversarial review of the coordination layer.** The C1/C2 families are the
  core contribution. Someone who builds decoys for a living should try to
  defeat them: randomised jitter, staggered cohorts, mimicked human think
  time, distributed egress.
* **A hardening benchmark.** A third party that runs the simulator against
  their own evasion techniques and reports the miss rate would give the
  project an external honesty check.
* **Real deployments.** An ISP or CDN willing to run the detector in shadow
  mode for a month would produce the one thing this project cannot generate:
  measured false positives on real customers.
* **Alternative traffic models.** Mobility models, TLS fingerprint diversity,
  HTTP/3 behaviour and QUIC migration are all under-modelled here.

Contributions, adversarial feedback and negative results are all welcome.
Negative results especially: the most valuable thing this project can publish
is a well-measured miss.

Join the public validation discussion: [Community review â€” validating beyond
synthetic traffic](https://github.com/JirA44/isp-ai-swarm-defense/issues/1).
Please use synthetic or public data only; do not post customer logs or other
sensitive traffic data.

---

## License

MIT â€” see [LICENSE](LICENSE).

## Repository layout
```
swarm_defense/
  config.py     configuration, signal families, calibration parameters
  traffic.py    deterministic traffic simulator (humans, edge cases, attackers)
  features.py   feature extraction, coordination graph, timing fingerprints
  engine.py     normalisation, calibration, graduated response, tiering
  metrics.py    false positives, detection rates, friction, ROC
  phases.py     multi-phase adversarial simulation (60-minute stress test)
  plotting.py   benchmark, ROC and multi-phase figures
  reference.py  scalar reference implementation used by the tests
  splits.py     train / validation / test split assignment
  cli.py        command line entry point
tests/          33 tests
docs/           figures used by this README, PRESENTATION.md
```
