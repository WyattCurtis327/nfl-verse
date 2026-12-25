from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class TableResult:
    frame: pd.DataFrame
    reason: str | None = None
