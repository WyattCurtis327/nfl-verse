"""MetricFlow semantic layer over Gold facts, exposed to viz as semantic.sem_*.

Rates are defined as sums divided by sums, so a season query does not
average the per-game rates. A tackle metric is the model's `tackles`
column, which already excludes assists. Player stats can group by
game_team (team at kickoff) or current_team (latest roster).
"""

from __future__ import annotations

from analytics.dbt_run import GOLD_TABLES, SEMANTIC_VIEWS  # noqa: F401
from analytics.semantic_metrics import DATASET_METRICS  # noqa: F401
