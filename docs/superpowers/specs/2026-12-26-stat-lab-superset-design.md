# Stat Superset

Date: 2026-12-26

## Decisions

- Slug stays `game-roster-form`. Title stays `NFL visuals`.
- New facts are new models. Do not add columns onto `fact_team_game` or `fact_player_game`.
- Model outputs land as parquet under `data/landing/board/`, same pattern as `game_predictions.parquet`. dbt only reads them.
- A missing landing file turns its dbt var off. The seed still succeeds and omits charts whose dataset view is absent.
- Season filter stays dashboard-wide and still defaults to the latest `sem_game_roster_form.season`.
- Week filter applies to the week board, usage, 4th downs, the roster tab, and the playoff tab (`as_of_week`). It does not filter season quadrants, the power table, or WAR.
- Game and Inactive stay on the roster tab only. Inactive still defaults to hidden and is clearable.
- Host `data/warehouse/nflverse.duckdb` is not the Superset database. Container rebuild stays `docker compose -f superset/docker-compose.yml up -d --build`.

## Build order

1. Snap counts, usage, WOPR, special-teams EPA, turnover margin, week board.
2. Player WAR.
3. 4th-down win probability.
4. Remaining-season Monte Carlo and a simplified bracket.
5. Rebuild `superset/seed_dashboards.py`, its tests, and `.cursor/skills/html-duckdb-dashboard/`.

Each stage leaves `dbt build` and `pytest` green before the next stage starts.

## Stage 1 — Landing and team/player context

### Snap counts

Download nflverse snap-count parquet the same way rosters are downloaded.

- Release API: `https://api.github.com/repos/nflverse/nflverse-data/releases/tags/snap_counts`
- File URL: `https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_{season}.parquet`
- Destination: `data/landing/snap_counts/snap_counts_{season}.parquet`
- Entry point: `api/download_snap_counts.py`, called from `weekly/update.py` next to rosters.
- Source flag: `has_snap_counts`, glob `snap_counts/snap_counts_*.parquet`.
- dbt names: source `nflverse.snap_counts`, bronze `brz_nflverse_snap_counts`, silver spoke `slv_nflverse_snap_counts_sp`.

Pass `pfr_id` from the roster parquet through the existing roster spoke onto `dim_player_season`. That column is additive. Snap rows join to the roster on `pfr_id`, `season`, and `team` mapped through `slv_conf_team_xref_hb`. Rows with no roster match stay in the snap fact with a null `player_id` and are excluded from semantic views.

### New gold facts

`fact_player_snap`. One row per player, team, and game in the snap file.

Columns: `season`, `week`, `game_id`, `team`, `team_key`, `player_id`, `player`, `position`, `offense_snaps`, `offense_pct`, `defense_snaps`, `defense_pct`, `st_snaps`, `st_pct`, row metadata.

`fact_player_usage`. One row per `player_id`, `team_key`, `game_id` for skill players on the player-game offense spoke or the snap spoke. Gold reads those silver spokes, not other gold facts.

- `target_share` = player `targets` / team `targets` that game. Null when the team has 0 targets.
- `carry_share` = player `carries` / team `carries` that game. Null when the team has 0 carries.
- `snap_pct` = `offense_pct` for QB, RB, FB, WR, TE; `defense_pct` for other positions.
- `snap_pct_delta` = this game's `snap_pct` minus that player's previous game `snap_pct` in the same season. The first game of the season is null.
- `target_share_delta` and `carry_share_delta` use the same previous-game rule.

`fact_player_receiving`. One row per receiver, team, and season, `game_type = 'REG'`.

Built from `slv_nflverse_play_sp`: plays with a non-null `receiver_player_id`. `air_yards` is the sum of `air_yards`. `targets` is the count of those plays.

- `target_share` = player targets / team targets.
- `air_yard_share` = player air yards / team air yards. Null when team air yards are 0.
- `wopr` = `1.5 * target_share + 0.7 * air_yard_share`.

`fact_team_unit`. One row per team-game, regular season and playoffs.

From `slv_nflverse_play_sp`:

- A special-teams play is `play_type` in `kickoff`, `punt`, `field_goal`, `extra_point`.
- `st_epa` = sum of `epa` on those plays where `posteam` is the team.
- `st_plays` = count of those plays.
- `turnovers_lost` = offensive interceptions plus fumbles lost by the team (`interception` = 1, or `fumble_lost` = 1, posteam).
- `turnovers_gained` = the opponent's `turnovers_lost` in the same game.
- `turnover_margin` = `turnovers_gained - turnovers_lost`.

`fact_week_board`. One row per `game_id` on the schedule.

Columns:

Gold reads `slv_conf_game_hb`, the team-game score spoke, the closing-line spoke, and the prediction snapshot spoke.

- From the game hub: `season`, `week`, `game_type`, `game_id`, `away_team`, `home_team`, `game_label` (`away_team || ' at ' || home_team`), kickoff fields already on the schedule (`gametime`, `weekday` when present).
- Scores: `away_score`, `home_score`, `final` (true when both scores are non-null).
- Market: closing `spread_line` and `total_line` when the closing-line spoke is enabled. Home spread keeps the nflverse sign (negative means home is favored).
- Model: latest ensemble row from the prediction snapshot spoke when that spoke is enabled. `model_spread` is `home_spread`. `model_home_win_pct` is a new column written by `weekly.predict`.

`model_home_win_pct` is the share of `simulate_game_outcomes` draws in which the home score is greater than the away score. Ties in the draw count as not a home win. Existing prediction columns stay. The new column is additive on `board/game_predictions.parquet`.

### Semantic views

Each fact gets a `sem_*` view that selects from that Gold model only.

- `sem_player_snap`
- `sem_player_usage`
- `sem_player_receiving`
- `sem_team_unit`
- `sem_week_board`

`sem_team_game` stays the dataset for the EPA quadrants. The special-teams quadrant reads `sem_team_unit`. Do not join `fact_team_unit` into `sem_team_game`.

Rates on `sem_team_unit`, play-weighted:

- `st_epa_per_play` = `SUM(st_epa) / NULLIF(SUM(st_plays), 0)`
- `turnover_margin_per_game` = `SUM(turnover_margin) / NULLIF(COUNT(*), 0)`

## Stage 2 — Player WAR

Module: `predictions/war.py`. Output: `data/landing/board/player_war.parquet`. Flag: `has_player_war`.

Grain: one row per `player_id`, `season`, `team_key`, `position_group`. Groups are `QB`, `RB`, `WR`, `TE`. A player with two teams in a season has two rows. `game_type` is regular season only.

The Python job reads `sem_player_game` and, when the view exists, `sem_player_snap`, after dbt has built them. It does not create a gold-to-gold `ref`.

| Group | Volume | EPA | Qualified when |
| --- | --- | --- | --- |
| QB | `dropbacks` | `passing_epa` | volume >= 100 |
| RB | `carries` | `rushing_epa` | volume >= 50 |
| WR | `targets` | `receiving_epa` | volume >= 35 |
| TE | `targets` | `receiving_epa` | volume >= 35 |

Definitions, per group and season:

- `epa_rate` = EPA / volume.
- `replacement_rate` = the 25th percentile of `epa_rate` among qualified players in that group and season. Percentile method is linear (NumPy default).
- `epa_above_replacement` = EPA - `replacement_rate` * volume.
- `war` = `epa_above_replacement` / 35. The divisor is the constant `EPA_PER_WIN = 35`.
- `epa_grade` = percentile rank of `epa_rate` among qualified players in that group and season, scaled 0 to 100 and rounded to an integer. The lowest qualified rate is 0. The highest is 100.

Unqualified players are absent from the parquet. Defense has no per-play EPA credit in this warehouse, so there is no defensive WAR row. The front-seven board ranks `player_sacks` from `sem_player_game` and does not show a WAR or a grade pill.

Gold `fact_player_war` and `sem_player_war` read the parquet. Columns: `season`, `team_key`, `player_id`, `player`, `position_group`, `volume`, `epa`, `epa_rate`, `replacement_rate`, `war`, `epa_grade`, row metadata.

## Stage 3 — Fourth-down decisions

Module: `predictions/fourth_down.py`. Output: `data/landing/board/fourth_downs.parquet`. Flag: `has_fourth_downs`.

The Python job queries `gold.fact_play` after dbt has built it. That query is not a dbt `ref`. One output row per 4th-down scrimmage decision where `down = 4` and `play_type` is `pass`, `run`, `field_goal`, or `punt`.

The call made:

- `go` when `play_type` is `pass` or `run`
- `field_goal` when `play_type` is `field_goal`
- `punt` when `play_type` is `punt`

Historical lookup uses plays from seasons strictly before the decision's season, so the current season does not grade itself. Bins:

- `yardline_bin`: `yardline_100` in steps of 5, from 1 to 99
- `distance_bin`: `1`, `2`, `3`, `4-6`, `7+` from `ydstogo`
- `score_bin`: leading, tied, trailing from `score_differential` of the posteam

For each option the value is the mean posteam `wp` on the **next** play after historical decisions in that bin that took that option. `wp` is the nflverse pre-play win probability already stored on `fact_play`.

Sample rule: a bin needs at least 30 historical next-plays for that option. If it does not, drop `score_bin` and retry. If it still does not, drop `distance_bin` and retry. If it still does not, that option's WP is null.

Columns:

- Game keys: `season`, `week`, `game_id`, `play_id`, `team` (posteam), `team_key`, `yardline_100`, `ydstogo`
- `call_made`
- `wp_go`, `wp_field_goal`, `wp_punt`
- `wp_best` = max of the non-null option values
- `best_call` = the option name of that max. Ties break toward `go`, then `field_goal`, then `punt`.
- `wp_chosen` = the WP of `call_made`
- `points_given_away` = `wp_best - wp_chosen`. Null when `wp_chosen` or `wp_best` is null.

Gold `fact_fourth_down` and `sem_fourth_down` read the parquet. The dashboard sorts by `points_given_away` descending for the costliest calls and ascending for the best calls (`points_given_away` near 0, and `call_made = best_call`).

## Stage 4 — Playoff odds

Module: `predictions/playoff_odds.py`. It calls the existing game simulator in `predictions/simulation.py`. Output: `data/landing/board/playoff_odds.parquet`. Flag: `has_playoff_odds`.

Grain: `season`, `as_of_week`, `team_key`. One file holds every computed snapshot. Re-running a snapshot replaces rows for that `season` and `as_of_week` only.

Procedure for each snapshot:

1. Lock results of regular-season games with `week <= as_of_week` and non-null scores.
2. Simulate every remaining regular-season game 10,000 times. Seed is 42. Home win probability is `model_home_win_pct` when the ensemble row exists, otherwise the home-win share from `simulate_game_outcomes` using current team scoring profiles. A sim win awards 1 win to the winner and the simulated point differential.
3. Tiebreak, applied in order, is wins, then point differential, then `team_key` ascending. This is not the NFL tiebreaker list. The playoff tab's markdown says so.
4. Division winner is the first team in that tiebreak within `dim_team.division`.
5. Each conference takes its four division winners plus the next three teams by the same tiebreak (wild cards). The bye team is the first team in the conference tiebreak.
6. Bracket: seeds 2 vs 7, 3 vs 6, 4 vs 5, then winners in reseeded order, then the conference final against the bye. Higher seed is home. Win probability comes from the same game simulator with neutral field (home-field advantage 0) except the higher seed is passed as the home team so the existing home parameter still applies. Super Bowl is neutral and the NFC team is passed as home.
7. `playoff_pct`, `division_pct`, `bye_pct`, and `super_bowl_pct` are the share of the 10,000 sims in which the team achieved that outcome.

Gold `fact_playoff_odds` and `sem_playoff_odds` read the parquet.

The default snapshot is the latest `as_of_week` present for the filtered season. Computing a snapshot is a Python command, `python -m predictions.playoff_odds --season YYYY --as-of-week N`, not a dbt model.

## Stage 5 — Dashboard

One dashboard. Seven tabs. Widths in a row sum to 12. NFL `label_colors` stay, including the 32 team primaries.

| Tab | Charts | Dataset |
| --- | --- | --- |
| Week | Week board table: `game_label`, scores, `model_home_win_pct`, `model_spread`, market spread, market total | `sem_week_board` |
| League | Four bubbles. Overall: x `off_epa_per_play`, y `def_epa_saved`, size `off_plays`. Offense: x `rush_epa_per_play`, y `pass_epa_per_play`. Defense: x `-1 * rush_epa_allowed` rate, y `-1 * pass_epa_allowed` rate, so up and right are better. Special teams: x `st_epa_per_play`, y `turnover_margin_per_game`. Series is `team`. Regular season filter. | `sem_team_game`, `sem_team_unit` |
| League | Power table: team, wins-losses from scored games, `avg_nfelo_base`, offensive EPA/play, defensive EPA saved | `sem_nfelo_rating` and `sem_team_game` as two charts, not a SQL join in the chart |
| Playoffs | Table of `playoff_pct`, `division_pct`, `bye_pct`, `super_bowl_pct`, sorted by Super Bowl descending | `sem_playoff_odds` |
| Players | WAR table sorted by `war`, with `epa_grade`. Three leaderboards: QB `epa_per_dropback`, RB `epa_per_carry`, WR/TE `epa_per_target` (same volume thresholds as WAR). WR WOPR table from `sem_player_receiving`, qualified at 35 targets. Usage movers: bar of `snap_pct_delta`, split by sign is two charts (gainers and decliners), top 15. Front seven: bar of `player_sacks`. | `sem_player_war`, `sem_player_game`, `sem_player_usage`, `sem_player_receiving` |
| Fourth downs | Two tables, costliest and best, columns team, week, yardline, distance, call, best call, `points_given_away` | `sem_fourth_down` |
| Game roster form | Unchanged: matchup banner, four roster tables | `sem_game_roster_form`, `sem_team_game`, `sem_unit_flag` |
| Admin | Unchanged iframe `http://127.0.0.1:8000/?embed=1` | none |

Bubble axes use saved metric names. Defense "saved" rates are new derived metrics on the team-game metric set:

- `rush_epa_saved` = `-1.0 * SUM(rush_epa_allowed_sum) / NULLIF(SUM(def_rush_plays), 0)`
- `pass_epa_saved` = `-1.0 * SUM(pass_epa_allowed_sum) / NULLIF(SUM(def_pass_plays), 0)`

MetricFlow expressions quote the leading minus, same as `def_epa_saved`.

WOPR is the `wopr` column on `sem_player_receiving`. The Players tab sorts that column. Chart SQL does not recompute `1.5 * target_share + 0.7 * air_yard_share`.

Remove the current league heatmap, the current single pass/rush bars, the nfelo stacked bar, the player bubbles, and the plays/grades tab from the layout. Ensemble ATS, over/under, and graded-games cards are not part of this dashboard. Their datasets stay registered so the metrics are not deleted.

`label_colors` gain keys for the new series names that Superset will emit (metric verbose names and team abbreviations). Reference-line color stays `#94A3B8`, width 1.5, dashed, at 0 on EPA bubbles.

## Error handling

- Download failure prints the source name and continues, matching `weekly/update.py` for nfelo and pbp.
- Simulator rows with a null win probability are skipped and counted in the command's stdout. A snapshot with zero simulated games is not written.
- Fourth-down rows with a null `points_given_away` stay in the fact and are filtered out of both dashboard tables with an adhoc `points_given_away IS NOT NULL`.
- Seed looks up slices with `order_by(id).first()` and deletes slices that are not in the keep set, including duplicate names left from older seeds.

## Tests

- `tests/test_war.py`: four qualified QBs, known 25th percentile, known WAR, grade 0 and 100 at the ends. One unqualified QB is absent.
- `tests/test_fourth_down.py`: a hand-built history where go, field goal, and punt have known next-play `wp`. Assert `best_call`, `points_given_away`, and that the current season is not in the history.
- `tests/test_playoff_odds.py`: one conference, four teams, two divisions, two weeks, week 1 already final. Seed 42. `super_bowl_pct` across the four teams sums to 1. A team with more losses than any other team can erase, given the games left, has `playoff_pct` 0.
- dbt fixture build covers `sem_player_usage`, `sem_team_unit`, `sem_week_board`, and `wopr` on a two-play receiver fixture (`1.5 * target_share + 0.7 * air_yard_share`).
- `tests/test_seed_dashboards.py` asserts the seven tab titles, the four bubble encodings, WAR sort, roster charts still on `sem_game_roster_form`, and Admin iframe. Update the skill and `reference.md` in the same change.

## Out of scope

- Logo or headshot columns, story templates, weather pages, coach pages.
- NFL tiebreaker steps beyond wins, point differential, and `team_key`.
- Defensive player WAR.
- Rebuilding the host warehouse file from this spec. The container catalog is rebuilt by the existing image init.
