# Walk-forward 2025 design

Walk the 2025 regular season and postseason week by week. Predict every game from prior history only, grade those picks, then shrink ensemble weights and knobs toward what won on ATS. Keep a frozen copy of today’s defaults so we can see whether adapting actually helped.

## Goal

After one command, produce a complete 2025 REG + postseason report that answers: did an ATS-first shrinkage adapter beat the current frozen engine?

## Non-goals

- MLflow
- Writing into the live board (`data/predictions/game_predictions.parquet`)
- Changing how `predict.py` picks the upcoming 2026 week
- Training a new model family
- Optimizing O/U, score MAE, or high-confidence-only ATS
- Using 2024 grades to seed week-1 adapted settings

## Vocabulary

- **Walk-forward**: predict week N, then grade week N, then update adapted settings, then move to week N+1.
- **Prior history**: play-by-play, completed scores, and training odds from games before the week being predicted. Closing lines for the week itself are allowed.
- **Frozen track**: current default weights and knobs. Never updates mid-season.
- **Adapted track**: starts as the frozen defaults in week 1; shrinks toward ATS winners after each graded week.
- **Play**: a game whose `spread_confidence` is at or above the current `pick_threshold`. The engine still always leans a side; a play is the betting filter.

## Season loop

`python walkforward.py --season 2025` is the only entry point.

Weeks are every REG, WC, DIV, CON, and SB week in the 2025 schedule that has at least one closing line, ordered by week number (nflverse: REG 1–18, then WC/DIV/CON/SB as 19–22).

For each week W:

1. Cut history to games before W.
2. Rebuild scoring profiles, Elo, EPA, and the line-relative training matrix from that cut.
3. Load pre-week nfelo ratings for season 2025 week W (`select_nfelo_ratings`).
4. Run all eight model ids on the frozen track (default weights and knobs).
5. Run all eight model ids on the adapted track (current adapted weights and knobs). Week 1 uses the same settings as frozen.
6. Grade both tracks against final scores. Skip games that have no final score.
7. If the adapted track produced any non-push spread grades this week, recompute adapted settings from **all adapted-track grades so far**.
8. Print a one-line week summary and continue.

If a week has no closing lines, skip it and warn. If nfelo is missing for that week, run the week with `nfelo_blend=0` and warn. Do not abort the season.

## History cutoff (no leakage)

A row is prior history for season S week W when:

```
(season < S) OR (season == S AND week < W)
```

Apply that cut to:

- play-by-play used for profiles, Elo, EPA, shrinkage, situational, and line-relative training
- `training_odds` (completed games’ closing lines only)
- schedule scores used as features

Allowed at week W, and not a leak:

- that week’s closing spread and total
- nfelo snapshot for week W (pre-game)

Forbidden at week W:

- PBP or scores from week W or later
- nfelo snapshots from week W+1 or later
- adapted settings computed from week W’s grades (those apply starting week W+1)

Preseason (`game_type == PRE`) is excluded from training and from the week list.

## Two tracks

| | Frozen | Adapted |
|---|---|---|
| Ensemble weights | `DEFAULT_ENSEMBLE_WEIGHTS` | shrunk after each graded week |
| `pick_threshold` | 0.55 | shrunk after each graded week |
| `market_blend` | 0.35 | shrunk after each graded week |
| `nfelo_blend` | 0.30 | shrunk after each graded week |
| `n_simulations` | CLI default 10_000 | same |
| Models | all eight `MODEL_IDS` | all eight |

Each pick row stores `track` (`frozen` or `adapted`) plus the weights and knobs actually used that week.

Headline comparison is **all-game ATS** on non-push spreads. `_pick_side` always leans a side, so `pick_threshold` does not change that headline. Threshold is a betting filter: report play-ATS and play count separately. Do not claim the adapter “won” from play-ATS alone.

## Adaptation

Prior strength **k = 64**. After N non-push adapted-track spread grades:

```
λ = N / (N + 64)
adapted = (1 - λ) * default + λ * empirical
```

Week 1: N = 0, λ = 0, both tracks identical.

### Ensemble weights (ATS first)

Use adapted-track grades for the seven base models only (`ensemble` is not a weight).

```
empirical_m = max(ats_m, 0.01) / sum_j max(ats_j, 0.01)
adapted_w = (1 - λ) * default_w + λ * empirical_w
```

Then L1-normalize `adapted_w`. `ats_m` is spread hits / non-push spread grades for model `m` on all adapted-track games so far. Totals do not enter the update.

### pick_threshold

Replay stored `away_cover_pct` / `home_cover_pct` on adapted-track **ensemble** rows so far. Candidates: `0.50, 0.52, 0.54, 0.55, 0.56, 0.58, 0.60`.

For each candidate t, a play is `max(away_cover_pct, home_cover_pct) >= t`. Score is ATS on those plays only. If a candidate has fewer than 8 plays, discard it. The empirical threshold is the surviving candidate with the highest play-ATS; ties keep the value closer to 0.55.

```
adapted_threshold = (1 - λ) * 0.55 + λ * empirical_threshold
```

This changes next week’s play filter and the play-ATS report. It does not change headline all-game ATS.

### market_blend and nfelo_blend

These only affect `monte_carlo`. Search the grid:

- `market_blend`: 0.20, 0.35, 0.50
- `nfelo_blend`: 0.15, 0.30, 0.45

For each of the 9 pairs, re-run **monte_carlo only** on already-completed 2025 weeks using prior-history cuts, `n_simulations=2000`, and score all-game ATS. Empirical pair = highest ATS; ties keep the pair closer to (0.35, 0.30).

```
adapted_market = (1 - λ) * 0.35 + λ * empirical_market
adapted_nfelo  = (1 - λ) * 0.30 + λ * empirical_nfelo
```

Next week’s full run still uses `--n-simulations` (default 10_000).

If a week produced zero new non-push spread grades, skip the update and keep the previous adapted settings.

## Outputs

Do not write `data/predictions/game_predictions.parquet` or `prediction_grades.parquet`.

Write:

- `data/predictions/walkforward_{season}.parquet` — every pick row, both tracks
- `data/predictions/walkforward_{season}_grades.parquet` — every grade row, both tracks
- `data/predictions/YYYYMMDD_HH_MM_SS.csv` — same pick rows, via the existing timestamped CSV helper
- stdout report

### Report (stdout)

1. Season headline: frozen all-game ATS vs adapted all-game ATS, hit counts, and whether adapted beat frozen.
2. Per-model ATS on each track (spread, then O/U as a report card only).
3. Week-by-week table: frozen ATS, adapted ATS, λ, adapted weights, adapted knobs, play-ATS, plays.
4. Final adapted weights and knobs.

## CLI

```
python walkforward.py --season 2025
python walkforward.py --season 2025 --start-week 1 --end-week 4
python walkforward.py --season 2025 --n-simulations 2000
```

Defaults: `--season` required, `--start-week` / `--end-week` unrestricted, `--n-simulations 10000`, `--prior-strength 64`.

## Errors

| Situation | Behavior |
|---|---|
| No 2025 PBP yet | Week 1+ still run on 2024 (and earlier) PBP. Expected. |
| Week missing closing lines | Skip week, warn, continue. |
| Week missing nfelo | Run that week with `nfelo_blend=0`, warn, continue. |
| Week has picks but no final scores | Grade nothing for those games; do not update settings from them. |
| No weeks at all | Exit non-zero with a clear message. |

## Testing

Unit tests, no full-season run required in CI:

1. History cutoff for 2025 week 5 drops 2025 week 5+ PBP and keeps 2024 plus 2025 weeks 1–4.
2. Week 1 adapted settings equal frozen defaults.
3. After 16 fake games where poisson is 16-0 and every other model is 8-8, poisson’s adapted weight rises and stays below 0.50 (k=64 ⇒ λ=16/80=0.20).
4. Threshold replay with a high t marks fewer plays than t=0.50.
5. Week list includes at least one postseason week when the schedule has WC/DIV/CON/SB rows with lines.
6. Frozen weights and knobs never change after an update call.
7. Report helper includes per-model ATS, the weekly weight path, and final knobs.

## Files

- Create: `walkforward.py` — CLI and season loop
- Create: `predictions/walkforward.py` — cutoff, week list, shrinkage update, threshold replay, blend search, report
- Create: `tests/test_walkforward.py`
- Do not modify `predict.py`’s live-week behavior
- Do not append to the live prediction or grade parquet files
