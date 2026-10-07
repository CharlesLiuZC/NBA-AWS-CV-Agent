"""BasketJEV: Basketball Joint Event & Value decision model (v1).

Trained on NBA 2015-16 SportVU multi-agent tracking via Canonical WorldState
contract. See docs/basketjev/ for the contract and experiment registry.

Pipeline: raw SportVU JSON -> canonical 25Hz long table (sportvu.py)
        -> 10Hz causal physics + possession (canonicalize.py)
        -> DecisionSampleV1 windows (decision_samples.py + labels.py)
        -> game-level split (splits.py) -> torch Dataset (dataset.py)
"""

__version__ = "0.1.0"
