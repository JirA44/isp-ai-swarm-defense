"""Entry point for ``python -m swarm_defense.benchmark``.

The module exposes the command line interface of the simulator so that a
benchmark can be launched without installing the package.
"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
