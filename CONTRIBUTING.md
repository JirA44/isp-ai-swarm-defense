# Contributing to Swarm Defense

Thank you for helping test the assumptions behind this defensive research
simulator. Careful criticism, reproducible misses, and false-positive findings
are especially useful.

## Start here

- Read the [English README](README.md) or [French README](README.fr.md),
  especially the benchmark limits and calibration sections.
- Join the [community validation discussion](https://github.com/JirA44/isp-ai-swarm-defense/issues/1)
  for design feedback, dataset suggestions, and reproducible evaluation ideas.
- Open an issue before a larger change so the scope and evaluation method can be
  agreed in public.

## Local development

Python 3.10 or later is required.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results
```

Keep benchmark changes reproducible. State the seed, session count, split, and
exact command used. Do not compare results from different seeds or calibration
splits as though they were the same run.

## Contribution guidelines

- Preserve the separation between training, validation, and held-out test data.
- Add a deterministic test or scenario for each behavioral change.
- Report false positives and missed attack variants alongside detection rates.
- Do not describe synthetic benchmark results as production performance.
- Keep mitigation behavior graduated and observable; do not add automatic
  blocking without an explicit evaluation of false-positive impact.
- Do not commit credentials, private traffic captures, customer logs, IP
  addresses, or other sensitive data. Use synthetic data or datasets whose
  provenance and permitted use are clear.
- For real-world evaluation, prefer read-only shadow mode and aggregate
  measurements. Document consent, data handling, and retention conditions.

## Pull requests

Keep changes focused. Include the motivation, assumptions, commands run, test
results, and any known limitations in the pull request description. For changes
to metrics, explain the denominator and the exact population used for each
rate.

## Scope

This repository is for defensive measurement and simulation. Contributions
should improve reproducibility, robustness, or operator understanding; do not
add attack execution, exploit payloads, or instructions for disrupting third
party services.
