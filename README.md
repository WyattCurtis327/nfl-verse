# nflverse + DuckDB

Local NFL warehouse and prediction engine. No Databricks. Landing parquet lives under `data/landing/`; query Gold and semantic views through `data/warehouse/nflverse.duckdb`. Weekly commands live in `weekly/` (`python -m weekly.update`). Fantasy/draft tools live in `fantasy/` (`python -m fantasy.ranks`).

## Layout

| Path | What it is |
| --- | --- |
| `data/landing/` | Parquet sources: `pbp/`, `schedules/`, `rosters/`, `odds/`, `nfelo/`, `board/` |
| `data/warehouse/nflverse.duckdb` | Host DuckDB Gold catalog (dbt) |
| `data/jobs/` | Refresh-data UI job state (gitignored except `.gitkeep`) |
| `artifacts/runs/` | Timestamped pick CSVs from `weekly.predict` / `weekly.walkforward` |
| `artifacts/walkforward/` | Walk-forward parquet (not a DuckDB source) |
| `artifacts/fantasy/` | Generated fantasy rank CSVs |
| `weekly/` | In-season CLIs: update, predict, grade, walk-forward, warehouse rebuild |
| `fantasy/` | League ranks, mock draft, draft board, Yahoo OAuth |
| `fantasy/settings/` | League HTML / Excel / mock CSV |

Landing is what dbt reads. Artifacts are inspect-later dumps and are gitignored except `.gitkeep`.

## Target architecture

Data flows one way: weekly CLIs land parquet and rebuild the warehouse, dbt models Silver Source, hubs, spokes, Gold, then semantic views and MetricFlow. Consumers read only the layer they are allowed to read.

```mermaid
flowchart TB
 subgraph ingest["Ingest and rebuild"]
 weekly["weekly CLIs<br/>update / predict / grade / setup_duckdb"]
 landing["Landing parquet<br/>data/landing<br/>pbp · schedules · rosters · odds · nfelo · board"]
 seeds["Seeds<br/>team map · codes"]
 artifacts["artifacts/<br/>runs · walkforward · fantasy"]
 end

 subgraph warehouse["data/warehouse/nflverse.duckdb"]
 silverSrc["Silver Source<br/>schema silver_src<br/>slv_*"]
 hubs["Hubs<br/>schema silver_udm<br/>slv_conf_*_hb<br/>team xref: legacy codes → team_key"]
 spokes["Spokes<br/>schema silver_udm<br/>slv_*_sp"]
 gold["Gold<br/>schema gold<br/>dim_ / fact_<br/>row metadata"]
 semantic["Semantic views<br/>schema semantic<br/>sem_*"]
 mf["MetricFlow metrics<br/>on Gold"]
 end

 subgraph consumers["Consumers"]
 apps["API · predictions · notebooks<br/>read Gold"]
 superset["Superset<br/>reads semantic only"]
 mfq["mf query<br/>reads MetricFlow"]
 end

 weekly -->|download and write board parquet| landing
 weekly -->|dbt build| warehouse
 weekly -.->|inspect-later dumps| artifacts
 landing --> silverSrc
 seeds --> silverSrc
 seeds --> hubs
 silverSrc --> hubs
 silverSrc --> spokes
 hubs --> spokes
 hubs --> gold
 spokes --> gold
 gold --> semantic
 gold --> mf
 gold --> apps
 semantic --> superset
 mf --> mfq
```

| Layer | May read |
|---|---|
| Silver Source (`slv_*`) | sources and seeds only |
| Hubs (`*_hb`) | `silver_src`, `silver_udm`, seeds |
| Spokes (`*_sp`) | `silver_src`, `silver_udm` |
| Gold (`dim_`, `fact_`) | `silver_udm` only |
| Semantic (`sem_*`) and MetricFlow | Gold only |
| API, predictions, notebooks | Gold `dim_` / `fact_` |
| Superset | `sem_*` views |
| `mf query` | MetricFlow metrics |

## One-time setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m api.download_pbp      # 1999–present play-by-play (~465 MB); skips seasons already on disk
python -m weekly.update                # schedules, rosters, live odds, nfelo, missing PBP only
python -m weekly.predict               # next unplayed week, all models
```

The Odds API key is read from, in order:

1. `ODDS_API_KEY` / `odds_api_key` in the environment
2. `.env` in this folder
3. `C:\Users\wyatt\nfl_predictions\.env`

Do not commit the key. Copy `.env.example` to `.env` only for a local override.

## Weekly usage (during the season)

Activate the venv first: `.\.venv\Scripts\Activate.ps1`

### Before kickoff (Tuesday–Saturday)

Refresh lines, ratings, and the board for the next week:

```powershell
python -m weekly.update                # schedules, current rosters, live odds, nfelo, PBP
python -m weekly.predict               # next unplayed REG/playoff week
```

`weekly.update` always re-downloads schedules (scores + closing lines), live odds, nfelo, and the current/prior roster. Older roster seasons are skipped unless you pass `--force-rosters`. Past-season play-by-play parquet is left on disk; only a missing season file is fetched, and the current season file is refreshed when nflverse republishes it. Re-download history with `--force-pbp`.

To refresh only what changed:

```powershell
python -m weekly.update --odds         # live spreads / totals / moneylines
python -m weekly.update --schedules    # games, scores, nflverse closing lines
python -m weekly.update --nfelo        # power ratings
python -m weekly.update --rosters      # current + last season
```

Then re-run `python -m weekly.predict` so picks use the new lines. Each run also writes `artifacts/runs/YYYYMMDD_HH_MM_SS.csv` (local time) with the same pick rows.

### After the week is in the books (Monday–Tuesday)

1. Pull final scores and any new play-by-play.
2. Grade last week’s picks.
3. Predict the upcoming week.

```powershell
python -m weekly.update                # PBP skips seasons already on disk; updates the current file
python -m weekly.grade --season 2026   # latest completed week
python -m weekly.predict               # next week
```

Refresh (`python -m weekly.update` or the Refresh data page) fetches PBP the same way. Until nflverse publishes `play_by_play_2026.parquet`, predictions use 2025 PBP. Once that file appears, the same command picks it up and `python -m weekly.predict` blends 2025 + 2026 automatically.

### Mid-week injury / roster moves

```powershell
python -m api.download_rosters --current
python -m weekly.setup_duckdb
```

Rosters are season snapshots from nflverse, not snap-by-snap depth charts.

## Analysis notebook (VS Code)

`analysis.ipynb` is the interactive notebook; Apache Superset is the dashboard UI. Each code block has a markdown cell above it that says what the query is, which table it uses, and how to read the columns. Run **top to bottom** so `con` and `LAST_SEASON` exist.

1. Install the [Jupyter](https://marketplace.visualstudio.com/items?itemName=ms-toolsai.jupyter) extension.
2. Open `analysis.ipynb`.
3. Command Palette → **Notebook: Select Notebook Kernel** → `.venv` (`nfl-verse\.venv\Scripts\python.exe`).
4. If that kernel is missing, run `pip install -r requirements.txt` in the venv (needs `ipykernel`) and pick it again.

| Section | What it does |
| --- | --- |
| 1. Imports and paths | Confirms you are on the `.venv` interpreter and prints `DB_PATH` |
| 2. Warehouse snapshot | Rebuilds DuckDB views (no download). Sets `LAST_SEASON` from completed scores (currently 2025) |
| 3. Refresh data | Optional. Uncomment `python -m weekly.update` / `python -m api.download_pbp`. Left commented so open does not hit the Odds API |
| 4. Points | REG scoring: PPG, PAPG, point differential |
| 5. Offense (PBP) | EPA/play, success rate, pass/rush EPA. Higher is better |
| 6. Defense (PBP) | EPA allowed, yards allowed, sacks, takeaways. Lower EPA allowed is better |
| 7. Net unit | Joins 4–6. `net_epa` = offense EPA − EPA allowed |
| 8. Live board | Current DraftKings lines from `fact_game_line` |
| 9. Model grades | ATS / O-U from `fact_prediction_grade` (`weekly.grade`, not walk-forward) |

Walk-forward parquet is not a DuckDB view. Open `artifacts/walkforward/walkforward_2025.parquet` in pandas if you want that experiment.

Download scripts live in `api/` (`python -m api.download_pbp`, or `python api/download_pbp.py`). `python -m weekly.update` orchestrates them.

## Launch Apache Superset

In this repo you can say **launch superset**, or run:

```powershell
powershell -NoProfile -File superset\launch.ps1
```

That starts Docker Desktop if needed, brings the stack up, waits until http://127.0.0.1:8088/health answers, starts the Refresh data page on :8000, and opens the browser. Log in **admin** / **admin**.

Docker Desktop must already be installed, with WSL2 first-run finished (whale icon idle / engine running). Warehouse parquet should already be under `data/landing/` (one-time setup above). Bind is localhost only.

Optional: copy `superset/.env.example` to `superset/.env` and set `ADMIN_PASSWORD` / `SUPERSET_SECRET_KEY`. Defaults work without a `.env`.

Stop the stack: `docker compose -f superset/docker-compose.yml down`

Refresh data is also at http://127.0.0.1:8000 (the launch script starts it). The Game roster form dashboard has an **Admin** tab that embeds that page. Buttons refresh all sources or one source (play-by-play, schedules, rosters, odds, nfelo), plus Predict, Grade, and Rebuild views. One job at a time. Past-season PBP parquet already on disk is skipped.

After a successful job, views in the Superset container are rebuilt when Docker Compose is up.

| Dashboard | What it is |
| --- | --- |
| Game roster form | Select a game, see both clubs' season rosters, and read each player's previous 12 appearances. Inactive `INA` players are flagged and hidden by default. Open `/superset/dashboard/game-roster-form/` |
| Admin | Dashboard tab that refreshes landing sources and rebuilds views. Same controls as http://127.0.0.1:8000 |
| SQL Lab | Ad-hoc SELECT on the semantic views (`sem_*`) |

## Commands

| Command | What it does |
| --- | --- |
| `python -m api.download_pbp` | PBP parquet. Skips any past season already on disk; refreshes the current season if the GitHub size changed. |
| `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | Refresh data page |
| `powershell -NoProfile -File superset\launch.ps1` | Start Docker if needed, bring up Superset, open http://127.0.0.1:8088 |
| `docker compose -f superset/docker-compose.yml up --build` | Apache Superset at http://127.0.0.1:8088 (manual) |
| `python -m weekly.update` | Schedules, rosters, live odds, nfelo, then rebuilds DuckDB views. |
| `python -m weekly.update --odds` | Live lines only (uses one Odds API request per sport). |
| `python -m api.download_schedules` | Full `games.parquet` (includes scores + closing lines). |
| `python -m api.download_rosters` | Rosters 1999–present; skips old files. |
| `python -m api.download_rosters --current` | This season and last season only. |
| `python -m api.download_odds` | Live lines (same as `python -m weekly.update --odds`). |
| `python -m api.download_nfelo` | nfelo team ratings and per-game lines. |
| `python -m weekly.setup_duckdb` | Rebuild DuckDB views with dbt over whatever is already on disk. |
| `python -m weekly.predict` | Next unplayed week, all 8 models, DraftKings lines. |
| `python -m weekly.predict --week 3` | Force a specific week. |
| `python -m weekly.predict --models ensemble,monte_carlo` | Subset of models. |
| `python -m weekly.predict --backtest 2025` | Frozen REG replay: prior-year PBP + closing lines, no mid-season grading or adapt. |
| `python -m weekly.walkforward --season 2025` | Walk 2025 REG + postseason week by week. Prior history only. Frozen defaults vs adapted shrinkage. Grades as it goes. |
| `python -m weekly.walkforward --season 2025 --start-week 1 --end-week 2` | Same loop, fewer weeks (useful for a smoke run). |
| `python -m weekly.grade --season 2026` | Grade the latest completed week. |
| `python -m weekly.grade --season 2026 --week 2` | Grade one week. |
| `analysis.ipynb` | VS Code notebook. Markdown above each block; optional refresh; last-season offense/defense; live board. |
| `python -m fantasy.ranks` | Rank 2026 rostered players with REAL MFL scoring. Writes `artifacts/fantasy/`. |
| `python -m fantasy.mock_draft` | 12-team snake mock from those ranks. |
| `python -m fantasy.draft_board` | Draft-day Excel board. Mark `ME`/`X`; Dashboard tracks holes and next pick. |
| `python -m fantasy.yahoo` | Yahoo Fantasy OAuth for league 864832. |
| `fantasy/settings/REAL_MFL_2026_draft_board.xlsx` | Generated draft-day board. |

`weekly.predict` defaults: 10k simulations, `market_blend=0.35`, `nfelo_blend=0.30`, `pick_threshold=0.55`, bookmaker `draftkings`. 2026 uses 2025 play-by-play until 2026 PBP exists.

`python -m weekly.predict` appends to `data/landing/board/game_predictions.parquet` (the live DuckDB board) and writes `artifacts/runs/YYYYMMDD_HH_MM_SS.csv`. `python -m weekly.walkforward` does **not** touch that live board. It writes `artifacts/walkforward/walkforward_{season}.parquet`, `walkforward_{season}_grades.parquet`, and a timestamped CSV under `artifacts/runs/`. Full-season walk-forward is slow: after each graded week it re-searches a 9-cell monte carlo grid.

Models: `monte_carlo`, `poisson`, `elo`, `epa_margin`, `line_relative`, `shrinkage_profile`, `situational_total`, `ensemble`.

## DuckDB Gold tables

Warehouse SQL lives in the dbt project at the repo root (`dbt_project.yml`). Layers follow SUDM: Silver Source (`slv_*`), hubs (`*_hb`) and spokes (`*_sp`), then Gold (`dim_` / `fact_`), then semantic views (`sem_*`). `python -m weekly.setup_duckdb` runs `dbt build` against `data/warehouse/nflverse.duckdb`. The API and prediction models read Gold. Superset reads the `semantic` schema only. MetricFlow metrics sit on Gold facts; query them with `mf query` after a build. Superset dataset metrics use the same names and SUM/SUM formulas.

Connect with `duckdb.connect(r"data/warehouse/nflverse.duckdb")` then `SET search_path = 'semantic,gold,silver_udm,silver_src,main'`.

| Table | What it is | How it stays current |
| --- | --- | --- |
| `dim_team` | Current franchise (`team_key`). Legacy codes such as `OAK`, `STL`, `SD`, `ARZ`, and `LAR` map onto `LV`, `LA`, `LAC`, and `ARI`; current codes stay current | seeds + schedules |
| `dim_date` | Calendar spine for MetricFlow | `weekly.setup_duckdb` |
| `fact_play` | Play-by-play, 1999–present, plus `is_scrimmage_play` | `python -m api.download_pbp` |
| `dim_game` | Games, scores, venues | `weekly.update` / `python -m api.download_schedules` |
| `fact_game_result` | Final scores at game grain | `weekly.update` / `python -m api.download_schedules` |
| `dim_player` / `dim_player_season` | Players, latest roster team (`current_team`), and roster snapshots | `weekly.update` / `python -m api.download_rosters` |
| `fact_game_line` | Live and closing spreads / totals / moneylines (`line_source`) | `weekly.update --odds` and schedules |
| `fact_game_line_long` | Long-format live spreads, totals, moneylines | `weekly.update --odds` |
| `fact_nfelo_rating` | Team power ratings | `weekly.update --nfelo` |
| `fact_nfelo_game` | nfelo per-game lines | `weekly.update --nfelo` |
| `fact_game_prediction` | Latest live pick snapshot | `weekly.predict` (not walk-forward) |
| `fact_prediction_grade` | ATS / total grades | `weekly.grade` |
| `fact_team_game` | One row per team per game: points plus scrimmage EPA, success, and yards | `weekly.setup_duckdb` |
| `fact_team_game_net` | Offense minus defense at team-game grain | `weekly.setup_duckdb` |
| `fact_player_game` | Passing, rushing, receiving, tackles, and takeaways for one player in one game | `weekly.setup_duckdb` |
| `fact_team_season` / `fact_team_week` | Regular-season rollups | `weekly.setup_duckdb` |
| `fact_pick` | Ensemble plays at or above the confidence threshold | `weekly.setup_duckdb` |
| `fact_unit_flag` | Team offense / defense / net notes versus this week's opponent | `weekly.setup_duckdb` |
| `fact_game_roster_form` | Season-roster players for a game, with each player's previous 12 appearances before kickoff | `weekly.setup_duckdb` |

`spread_line` / `home_spread` is the **home** spread. Negative means the home team is favored.

`sem_player_game` carries `game_team` (team at kickoff) and `current_team` (latest roster). Group by either.

`sem_game_roster_form` is the dashboard dataset. Every game in a season uses that season's roster file. `is_inactive` is true only when roster status is `INA`.

`fact_team_game` is one game each. A rate on the table is that game only. For a season, add the counting columns back up and filter `game_type = 'REG'` when you want the regular season:

```sql
SELECT team, SUM(epa) / SUM(off_epa_plays) AS off_epa_per_play
FROM fact_team_game
WHERE season = 2026 AND game_type = 'REG'
GROUP BY team
ORDER BY off_epa_per_play DESC
```

Defense uses `SUM(epa_allowed) / SUM(def_epa_plays)`. Player passing yards, rushing yards, and sacks add the same way. A tackle is a solo tackle plus a tackle with an assist. An assisted tackle is the teammate who helped, not a second full tackle. Half-sacks count as 0.5. The EPA prediction model uses the same scrimmage-play definition and drops null EPA.

## Query examples

Same queries (plus last-season EPA tables) live in `analysis.ipynb`. From a script or the DuckDB CLI:

```python
import duckdb

con = duckdb.connect(r"data/warehouse/nflverse.duckdb")
con.execute("SET search_path = 'semantic,gold,silver_udm,silver_src,main'")

# This week's DraftKings board
con.sql("""
    SELECT gameday, away_team, home_team, spread_line, total_line,
           home_moneyline, away_moneyline
    FROM fact_game_line
    WHERE season = 2026 AND week = 1 AND bookmaker = 'draftkings'
      AND (line_source = 'live' OR line_source IS NULL)
    ORDER BY gameday
""").show()

# Latest ensemble picks
con.sql("""
    SELECT gameday, away_abbr, home_abbr, spread_pick, spread_confidence,
           total_pick, total_confidence, proj_home_score, proj_away_score
    FROM fact_game_prediction
    WHERE season = 2026 AND model_id = 'ensemble'
    ORDER BY gameday
""").show()

# How the models did
con.sql("""
    SELECT model_id,
           AVG(CAST(spread_correct AS DOUBLE)) AS ats,
           AVG(CAST(total_correct AS DOUBLE)) AS ou
    FROM fact_prediction_grade
    WHERE season = 2026 AND spread_push IS NOT TRUE AND total_push IS NOT TRUE
    GROUP BY 1
    ORDER BY ats DESC
""").show()
```

## Suggested in-season rhythm

| When | Run |
| --- | --- |
| Tuesday after MNF | `python -m weekly.update`, `python -m weekly.grade --season 2026`, `python -m weekly.predict` |
| Wednesday–Saturday if lines move | `python -m weekly.update --odds --nfelo`, `python -m weekly.predict` |
| After a big roster cut / trade | `python -m api.download_rosters --current`, `python -m weekly.setup_duckdb` |
| Anytime nflverse republishes history | `python -m weekly.update --force-pbp` |
| Exploring last season or the board | open `analysis.ipynb` in VS Code (`.venv` kernel) |

Odds snapshots are also written under `data/landing/odds/snapshots/` so you can see line movement between refreshes.

Sources: [nflverse-data](https://github.com/nflverse/nflverse-data/releases), [The Odds API](https://the-odds-api.com), [nfelo](https://www.nfeloapp.com/nfl-power-ratings/).
