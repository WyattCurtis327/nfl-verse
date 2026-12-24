"""MetricFlow semantic layer over the game-grain stat models.

Rates are defined as sums divided by sums, so a season query does not
average the per-game rates. A tackle metric is the model's `tackles`
column, which already excludes assists.
"""

from __future__ import annotations

from analytics.dbt_run import SEMANTIC_VIEWS  # noqa: F401
