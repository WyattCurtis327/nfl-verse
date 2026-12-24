# nflverse + DuckDB

Local NFL warehouse and prediction engine. No Databricks. Data lives as parquet under `data/`; query it through `data/nflverse.duckdb`.

## One-time setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m api.download_pbp      # 1999–present play-by-play (~465 MB); skips seasons already on disk
python update.py                # schedules, rosters, live odds, nfelo, missing PBP only
python predict.py               # next unplayed week, all models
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
python update.py                # schedules, current rosters, live odds, nfelo, PBP
python predict.py               # next unplayed REG/playoff week
```

`update.py` always re-downloads schedules (scores + closing lines), live odds, nfelo, and the current/prior roster. Older roster seasons are skipped unless you pass `--force-rosters`. Past-season play-by-play parquet is left on disk; only a missing season file is fetched, and the current season file is refreshed when nflverse republishes it. Re-download history with `--force-pbp`.

To refresh only what changed:

```powershell
python update.py --odds         # live spreads / totals / moneylines
python update.py --schedules    # games, scores, nflverse closing lines
python update.py --nfelo        # power ratings
python update.py --rosters      # current + last season
```

Then re-run `python predict.py` so picks use the new lines. Each run also writes `data/predictions/YYYYMMDD_HH_MM_SS.csv` (local time) with the same pick rows.

### After the week is in the books (Monday–Tuesday)

1. Pull final scores and any new play-by-play.
2. Grade last week’s picks.
3. Predict the upcoming week.

```powershell
python update.py                # PBP skips seasons already on disk; updates the current file
python grade.py --season 2026   # latest completed week
python predict.py               # next week
```

Refresh (`update.py` or the Refresh data page) fetches PBP the same way. Until nflverse publishes `play_by_play_2026.parquet`, predictions use 2025 PBP. Once that file appears, the same command picks it up and `predict.py` blends 2025 + 2026 automatically.

### Mid-week injury / roster moves

```powershell
python -m api.download_rosters --current
python setup_duckdb.py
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
| 3. Refresh data | Optional. Uncomment `update.py` / `api/download_pbp.py`. Left commented so open does not hit the Odds API |
| 4. Points | REG scoring: PPG, PAPG, point differential |
| 5. Offense (PBP) | EPA/play, success rate, pass/rush EPA. Higher is better |
| 6. Defense (PBP) | EPA allowed, yards allowed, sacks, takeaways. Lower EPA allowed is better |
| 7. Net unit | Joins 4–6. `net_epa` = offense EPA − EPA allowed |
| 8. Live board | Current DraftKings lines from `live_odds` |
| 9. Model grades | ATS / O-U from `prediction_grades` (`grade.py`, not walk-forward) |

Walk-forward parquet is not a DuckDB view. Open `data/predictions/walkforward_2025.parquet` in pandas if you want that experiment.

Download scripts live in `api/` (`python -m api.download_pbp`, or `python api/download_pbp.py`). `update.py` still orchestrates them from the repo root.

## Launch Apache Superset

In this repo you can say **launch superset**, or run:

```powershell
powershell -NoProfile -File superset\launch.ps1
```

That starts Docker Desktop if needed, brings the stack up, waits until http://127.0.0.1:8088/health answers, starts the Refresh data page on :8000, and opens the browser. Log in **admin** / **admin**.

Docker Desktop must already be installed, with WSL2 first-run finished (whale icon idle / engine running). Warehouse parquet should already be under `data/` (one-time setup above). Bind is localhost only.

Optional: copy `superset/.env.example` to `superset/.env` and set `ADMIN_PASSWORD` / `SUPERSET_SECRET_KEY`. Defaults work without a `.env`.

Stop the stack: `docker compose -f superset/docker-compose.yml down`

Refresh data is also at http://127.0.0.1:8000 (the launch script starts it). Buttons: Refresh data (`update.py`), Predict, Grade, Rebuild views. One job at a time. Past-season PBP parquet already on disk is skipped.

Each seeded dashboard also links here. After a successful job, views in the Superset container are rebuilt when Docker Compose is up.

| Dashboard | What it is |
| --- | --- |
| NFL team dashboard | Regular-season scoring margin, offensive and defensive EPA, pass versus rush, weekly net EPA, season stat line. Open `/superset/dashboard/nfl-teams/` |
| Explore | Stats-season points / EPA / net |
| Efficiency | Net EPA by team |
| Board | Live lines, latest picks, ATS / O-U grades |
| Recommendations | Plays (ensemble confidence ≥ 0.55) and team/unit flags |
| SQL Lab | Ad-hoc SELECT on the warehouse views |

## Commands

| Command | What it does |
| --- | --- |
| `python -m api.download_pbp` | PBP parquet. Skips any past season already on disk; refreshes the current season if the GitHub size changed. |
| `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | Refresh data page |
| `powershell -NoProfile -File superset\launch.ps1` | Start Docker if needed, bring up Superset, open http://127.0.0.1:8088 |
| `docker compose -f superset/docker-compose.yml up --build` | Apache Superset at http://127.0.0.1:8088 (manual) |
| `python update.py` | Schedules, rosters, live odds, nfelo, then rebuilds DuckDB views. |
| `python update.py --odds` | Live lines only (uses one Odds API request per sport). |
| `python -m api.download_schedules` | Full `games.parquet` (includes scores + closing lines). |
| `python -m api.download_rosters` | Rosters 1999–present; skips old files. |
| `python -m api.download_rosters --current` | This season and last season only. |
| `python -m api.download_odds` | Live lines (same as `update.py --odds`). |
| `python -m api.download_nfelo` | nfelo team ratings and per-game lines. |
| `python setup_duckdb.py` | Rebuild DuckDB views with dbt over whatever is already on disk. |
| `python predict.py` | Next unplayed week, all 8 models, DraftKings lines. |
| `python predict.py --week 3` | Force a specific week. |
| `python predict.py --models ensemble,monte_carlo` | Subset of models. |
| `python predict.py --backtest 2025` | Frozen REG replay: prior-year PBP + closing lines, no mid-season grading or adapt. |
| `python walkforward.py --season 2025` | Walk 2025 REG + postseason week by week. Prior history only. Frozen defaults vs adapted shrinkage. Grades as it goes. |
| `python walkforward.py --season 2025 --start-week 1 --end-week 2` | Same loop, fewer weeks (useful for a smoke run). |
| `python grade.py --season 2026` | Grade the latest completed week. |
| `python grade.py --season 2026 --week 2` | Grade one week. |
| `analysis.ipynb` | VS Code notebook. Markdown above each block; optional refresh; last-season offense/defense; live board. |
| `fantasy_settings/REAL_MFL_2026_draft_board.xlsx` | Draft-day board. Mark `ME`/`X`; Dashboard tracks holes and next pick. |

`predict.py` defaults: 10k simulations, `market_blend=0.35`, `nfelo_blend=0.30`, `pick_threshold=0.55`, bookmaker `draftkings`. 2026 uses 2025 play-by-play until 2026 PBP exists.

`predict.py` appends to `data/predictions/game_predictions.parquet` (the live DuckDB board) and writes `data/predictions/YYYYMMDD_HH_MM_SS.csv`. `walkforward.py` does **not** touch that live board. It writes `data/predictions/walkforward_{season}.parquet`, `walkforward_{season}_grades.parquet`, and a timestamped CSV. Full-season walk-forward is slow: after each graded week it re-searches a 9-cell monte carlo grid.

Models: `monte_carlo`, `poisson`, `elo`, `epa_margin`, `line_relative`, `shrinkage_profile`, `situational_total`, `ensemble`.

## DuckDB views

Warehouse SQL lives in the dbt project at the repo root (`dbt_project.yml`). `python setup_duckdb.py` runs `dbt build` against `data/nflverse.duckdb`. MetricFlow metrics are defined on the stats models; query them with `mf query` after a build.

Connect with `duckdb.connect(r"data/nflverse.duckdb")`.

| View | What it is | How it stays current |
| --- | --- | --- |
| `pbp` | Play-by-play, 1999–present | `python -m api.download_pbp` |
| `schedules` | Games, scores, venues | `update.py` / `python -m api.download_schedules` |
| `rosters` | Season roster snapshots | `update.py` / `python -m api.download_rosters` |
| `closing_lines` | Historical nflverse spread / total / ML | rebuilt from the schedule |
| `live_odds` | Current lines, one row per game × book | `update.py --odds` |
| `live_lines` | Long-format spreads, totals, moneylines | `update.py --odds` |
| `nfelo_ratings` | Team power ratings | `update.py --nfelo` |
| `nfelo_games` | nfelo per-game lines | `update.py --nfelo` |
| `game_predictions` | Live pick rows | `predict.py` (not walk-forward) |
| `prediction_grades` | ATS / total grades | `grade.py` |
| `team_offense` | One row per team per game. Scrimmage pass/run EPA, success, and yards. Higher `off_epa_per_play` is better | `setup_duckdb.py` |
| `team_defense` | Those same plays from the defense. Lower `def_epa_per_play` is better | `setup_duckdb.py` |
| `player_offense` | Passing, rushing, and receiving for one player in one game | `setup_duckdb.py` |
| `player_defense` | Tackles, sacks, takeaways, and passes defended for one player in one game | `setup_duckdb.py` |

`spread_line` / `home_spread` is the **home** spread. Negative means the home team is favored.

Stat views are one game each. A rate on the view is that game only. For a season, add the counting columns back up and filter `game_type = 'REG'` when you want the regular season:

```sql
SELECT team, SUM(epa) / SUM(epa_plays) AS off_epa_per_play
FROM team_offense
WHERE season = 2026 AND game_type = 'REG'
GROUP BY team
ORDER BY off_epa_per_play DESC
```

Defense uses `SUM(epa_allowed) / SUM(epa_plays)`. Player passing yards, rushing yards, and sacks add the same way. A tackle is a solo tackle plus a tackle with an assist. An assisted tackle is the teammate who helped, not a second full tackle. Half-sacks count as 0.5.

## Query examples

Same queries (plus last-season EPA tables) live in `analysis.ipynb`. From a script or the DuckDB CLI:

```python
import duckdb

con = duckdb.connect(r"data/nflverse.duckdb")

# This week's DraftKings board
con.sql("""
    SELECT gameday, away_team, home_team, spread_line, total_line,
           home_moneyline, away_moneyline
    FROM live_odds
    WHERE season = 2026 AND week = 1 AND bookmaker = 'draftkings'
    ORDER BY gameday
""").show()

# Latest ensemble picks
con.sql("""
    SELECT gameday, away_abbr, home_abbr, spread_pick, spread_confidence,
           total_pick, total_confidence, proj_home_score, proj_away_score
    FROM game_predictions
    WHERE season = 2026 AND model_id = 'ensemble'
    QUALIFY predicted_at = MAX(predicted_at) OVER ()
    ORDER BY gameday
""").show()

# How the models did
con.sql("""
    SELECT model_id,
           AVG(CAST(spread_correct AS DOUBLE)) AS ats,
           AVG(CAST(total_correct AS DOUBLE)) AS ou
    FROM prediction_grades
    WHERE season = 2026 AND spread_push IS NOT TRUE AND total_push IS NOT TRUE
    GROUP BY 1
    ORDER BY ats DESC
""").show()
```

## Suggested in-season rhythm

| When | Run |
| --- | --- |
| Tuesday after MNF | `update.py`, `grade.py --season 2026`, `predict.py` |
| Wednesday–Saturday if lines move | `update.py --odds --nfelo`, `predict.py` |
| After a big roster cut / trade | `python -m api.download_rosters --current`, `setup_duckdb.py` |
| Anytime nflverse republishes history | `python update.py --force-pbp` |
| Exploring last season or the board | open `analysis.ipynb` in VS Code (`.venv` kernel) |

Odds snapshots are also written under `data/odds/snapshots/` so you can see line movement between refreshes.

Sources: [nflverse-data](https://github.com/nflverse/nflverse-data/releases), [The Odds API](https://the-odds-api.com), [nfelo](https://www.nfeloapp.com/nfl-power-ratings/).
