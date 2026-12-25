# Game roster form dashboard

Date: 2026-12-24

## Goal

Replace the current Superset dashboards with one game-preview analysis. The user selects a game, sees both clubs' season rosters, and reads each rostered player's stats from that player's own previous 12 appearances before kickoff. Charts read Superset semantic datasets only.

## Decisions

- One dashboard replaces Explore, Efficiency, Board, Recommendations, NFL team dashboard, and Player stats.
- Kickoff roster is the season roster already landed as `data/landing/rosters/roster_{season}.parquet`. Every game in a season uses that same team roster.
- A player's form window is that player's own previous 12 appearances, not the team's previous 12 games.
- Inactive means season-roster `status = 'INA'`. Other non-ACT codes stay visible.
- If a needed semantic view does not exist, add a Gold model and a `sem_*` view. Do not point charts at Gold, Silver, or parquet, and do not compute the last-12 window in chart SQL.

## Data model

### Roster

`dim_player_season` / `sem_player_season` is the season roster. Grain is one row per player on a team in a season. Older season files can list the same player on more than one team; keep each team row. Use `team_key` after the existing franchise mapping.

For a selected game, the roster is every season-roster row whose `team_key` matches the home or away franchise.

### Appearance window

An appearance is a `fact_player_game` row for that `player_id`. Order appearances by `metric_date`, then `game_id`. Keep the 12 most recent appearances with `metric_date` strictly before the selected game's kickoff date. The selected game is never included.

If the player has fewer than 12 prior appearances, use every available appearance. Store `prior_games` as the count used. Players with zero prior appearances stay on the roster with null counting stats.

Appearances count regardless of which team the player was on in those earlier games.

### Gold and semantic grain

New Gold model `fact_game_roster_form`: one row per selected `game_id`, `roster_team_key`, and rostered `player_id`.

Columns:

- Game: `game_id`, `season`, `week`, `game_type`, `metric_date`, `home_team`, `away_team`
- Roster: `player_id`, `player`, `position`, `roster_team`, `roster_team_key`, `roster_status`, `is_inactive`
- Window: `prior_games`
- Counting stats summed over the prior appearances: dropbacks, attempts, completions, passing yards/TDs/interceptions, sacks suffered, passing EPA, carries, rushing yards/TDs/EPA, targets, receptions, receiving yards/TDs/EPA, fumbles lost, tackles, assisted tackles, tackles for loss, sacks, QB hits, interceptions, passes defended, fumbles forced, fumbles recovered
- Row metadata: `meta_source_system_code`, `meta_source_table`, `meta_load_ts`

`sem_game_roster_form` wraps `fact_game_roster_form` and is the only dataset the new dashboard reads.

Rates are dataset metrics, SUM/SUM over the stored counting columns:

- `completion_pct` = `SUM(completions) / NULLIF(SUM(attempts), 0)`
- `epa_per_dropback` = `SUM(passing_epa) / NULLIF(SUM(dropbacks), 0)`
- `yards_per_carry` = `SUM(rushing_yards) / NULLIF(SUM(carries), 0)`
- `epa_per_carry` = `SUM(rushing_epa) / NULLIF(SUM(carries), 0)`
- `yards_per_target` = `SUM(receiving_yards) / NULLIF(SUM(targets), 0)`
- `epa_per_target` = `SUM(receiving_epa) / NULLIF(SUM(targets), 0)`

MetricFlow definitions for these rates live on the Gold model in tandem with `analytics/semantic_metrics.py`.

`is_inactive` is true only when `roster_status = 'INA'`.

## Dashboard

Slug: `game-roster-form`. Title: Game roster form.

Native filters:

- Season
- Week
- Game, labeled as away at home
- Inactive: default `is_inactive = false`, clearable so flagged inactive players can be shown

Layout:

1. Away offense table
2. Home offense table
3. Away defense table
4. Home defense table

Offense tables show passing, rushing, and receiving columns plus `prior_games`. Defense tables show tackle, sack, and coverage columns plus `prior_games`. Each player appears on one table only:

- Offense: `QB`, `RB`, `FB`, `WR`, `TE`, `OL`, `T`, `G`, `C`, `OT`, `OG`, `K`, `P`, `LS`
- Defense: every other roster position

Each table is filtered to the selected game and one `roster_team_key`.

The seed removes the current dashboards. SQL Lab can still query the other `sem_*` views.

## Edge cases

- Missing season roster file: the game remains selectable and the roster tables are empty.
- Player on two teams in an older season file: the player appears on each of those teams' rosters.
- Fewer than 12 prior appearances: show the player and the actual `prior_games`.
- `INA` players are hidden by the default filter and remain flagged when the filter is cleared.

## Testing

- Roster grain is season + team + player, reused for every game in that season.
- Prior window excludes the selected game and stops at 12 appearances.
- Rates are SUM/SUM, not averages of per-game rates.
- `is_inactive` is true only for `INA`.
- Seed registers `sem_game_roster_form` and no longer publishes the replaced dashboards.
- Lineage tests still require Superset consumers to read semantic views only.

## Deploy

1. Rebuild the warehouse with `python -m weekly.setup_duckdb`.
2. Reseed Superset so the new dataset, metrics, and dashboard replace the old dashboards.
3. Open `http://127.0.0.1:8088/superset/dashboard/game-roster-form/`.

Local deploy is the existing Docker Superset stack. No separate hosted environment is in scope.
