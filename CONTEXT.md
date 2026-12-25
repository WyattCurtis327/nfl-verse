# NFL prediction warehouse

Local nflverse + DuckDB warehouse and multi-model pick engine. Predictions are stored as parquet and graded against final scores.

The warehouse follows adapted SUDM layers: parquet landing (`data/landing/`) → Silver Source → hubs and spokes → Gold in `data/warehouse/nflverse.duckdb`. Weekly CLIs live in `weekly/` (`python -m weekly.update`). Fantasy/draft/Yahoo CLIs live in `fantasy/` (`python -m fantasy.ranks`). Run dumps go to `artifacts/`. The API, notebooks, and prediction models read Gold tables (`dim_`, `fact_`). Superset reads semantic views (`sem_*`) that wrap Gold. See `docs/adr/0002-sudm-layers.md`.

## Language

**Walk-forward**:
A week-by-week replay that predicts, then grades, then optionally updates settings before the next week.
_Avoid_: backtest (the existing `--backtest` flag is a frozen prior-season-PBP replay and does not grade or adapt mid-season)

**Prior history**:
Play-by-play, completed scores, and training odds from games strictly before the week being predicted.
_Avoid_: in-sample, full-season PBP

**Frozen track**:
The current default ensemble weights and knobs, held constant for a whole walk-forward season.

**Adapted track**:
The settings that start as the frozen defaults and shrink toward ATS winners after each graded week.

**Play**:
A game whose spread confidence is at or above the current pick threshold. The engine still always leans a side.
_Avoid_: bet, wager (the engine does not place bets)

**Team/unit flag**:
A note on a team's offense, defense, or net scoring/EPA profile, optionally versus this week's opponent.
_Avoid_: alert, watchlist item

**Recommendation**:
A Play or a Team/unit flag surfaced for the current week.
_Avoid_: bet, tip, insight

**ATS**:
Spread accuracy on non-push games. The walk-forward objective.
_Avoid_: ROI, units, closing-line value

**Scrimmage play**:
A pass or a run while a team has the ball. Spikes, kneels, kicks, and punts are not scrimmage plays.
_Avoid_: snap, down

**Team offense**:
How a team did with the ball on scrimmage plays in one game. Higher EPA per play is better.
_Avoid_: scoring offense, points

**Team defense**:
How a team did against scrimmage plays in one game. Lower EPA per play is better.
_Avoid_: points allowed, scoring defense

**Player offense**:
A player's passing, rushing, and receiving on scrimmage plays in one game.
_Avoid_: fantasy line, box score

**Player defense**:
A player's tackles, pressure, takeaways, and passes defended in one game. A tackle is a solo tackle or the primary tackle when someone assisted. The assister is counted separately.
_Avoid_: team defense, stops
