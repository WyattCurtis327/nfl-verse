# Analytics interface design

Local FastAPI + React app on top of `data/nflverse.duckdb`. Four pages (Explore, Board, Recommendations, SQL) plus a persistent pipeline bar that runs the existing CLIs. Shared SQL lives in a new `analytics/` package so the UI and `analysis.ipynb` cannot drift.

## Goal

After `uvicorn` and the Vite dev server (or a built `web/dist` served by FastAPI), a browser on 127.0.0.1 can:

1. Browse last-completed-season unit tables and charts (points, offense EPA, defense EPA, net).
2. See this week’s DraftKings (or other book) lines, latest model picks, and ATS / O-U grades.
3. See **Plays** and **Team/unit flags** for the current week.
4. Run `SELECT` against DuckDB.
5. Start `update.py`, `predict.py`, `grade.py`, or `setup_duckdb.py` and watch the log.

## Non-goals

- Authentication, binding off localhost, or deploying anywhere
- Reimplementing `update.py` / `predict.py` / `grade.py` / download scripts
- A PBP download button (`python -m api.download_pbp` stays CLI — it is large and slow)
- Walk-forward parquet (`walkforward_2025.parquet` is not a DuckDB view)
- Fantasy draft board / MFL
- Betting language, bankroll, units, ROI, or placing wagers
- Playwright/Cypress in v1
- Editing DuckDB, parquet, or running DDL/DML from the SQL page
- MotherDuck, remote warehouses, or a second database

## Vocabulary

Use `CONTEXT.md`. In this app:

- **Play**: a game whose ensemble `spread_confidence` or `total_confidence` is at or above `DEFAULT_PICK_THRESHOLD` (0.55 in `predictions/simulation.py`). The engine still always leans a side.
- **Team/unit flag**: a note on a team's offense, defense, or net scoring/EPA profile, optionally versus this week's opponent.
- **Recommendation**: a Play or a Team/unit flag surfaced for the current week.
- **Stats season**: latest season with final scores in `schedules` for `game_type IN ('REG','WC','DIV','CON','SB')`. Same rule as `LAST_SEASON` in `analysis.ipynb` (today: 2025).
- **Board week**: the next unplayed REG/playoff week from `infer_next_week` in `predictions/simulation.py`.

Avoid: bet, wager, tip, insight, alert, watchlist item.

## Layout of new code

| Path | Responsibility |
|---|---|
| `analytics/db.py` | Read-only DuckDB connect; view-exists helpers; query cache |
| `analytics/meta.py` | Stats season, board week, bookmakers, view inventory |
| `analytics/queries.py` | Points, offense, defense, net, odds, picks, grades SQL |
| `analytics/recommendations.py` | Plays + team/unit flags |
| `analytics/sql_sandbox.py` | Parse and run SELECT/WITH/DESCRIBE/SHOW only |
| `app/main.py` | FastAPI app, CORS for Vite, static `web/dist` if present |
| `app/jobs.py` | One-at-a-time subprocess runner + status/log |
| `app/routes/*.py` | HTTP wrappers around `analytics/` and jobs |
| `web/` | Vite + React + TypeScript SPA |
| `tests/test_analytics_*.py` | Query, recommendation, sandbox, job, API tests |

Do not put warehouse SQL in React or in route handlers. `analysis.ipynb` must import `analytics.queries` / `analytics.meta` instead of keeping a second copy of those statements.

Existing `api/`, `predictions/`, `setup_duckdb.py`, and root CLIs stay the implementation of downloads and picks.

## Architecture

One local FastAPI process (`127.0.0.1:8000`). The React SPA talks JSON only. FastAPI calls `analytics/` with DuckDB `read_only=True`. FastAPI never writes `data/nflverse.duckdb`.

Pipeline buttons spawn the existing scripts as **one subprocess at a time**. Those scripts write parquet and call `setup()` themselves (`update.py` and `grade.py` / `predict.py` already refresh views). The Rebuild-views button is `python setup_duckdb.py`.

Dev: Vite on 5173, proxy `/api` to 8000. Prod-local: `uvicorn app.main:app` serves `web/dist` at `/`.

```
Browser (React)
  → GET/POST /api/* on FastAPI
      → analytics/  (read_only DuckDB)
      → app/jobs.py (subprocess of update.py | predict.py | grade.py | setup_duckdb.py)
          → parquet on disk → setup() rebuilds views
```

## Chrome and filters

Persistent header:

- Nav: Explore · Board · Recommendations · SQL
- Bookmaker select (default `draftkings`)
- Season + week (defaults: **board** season and **board** week)
- Pipeline bar: Update · Predict · Grade · Rebuild views · status + last-run time

**Board and Recommendations** use the header season / week / bookmaker.

**Explore** has its own season control (and optional “through week”), defaulting to **stats season**. A global 2026 week-1 header would otherwise render empty EPA tables until 2026 PBP exists. Bookmaker does not apply on Explore.

**SQL** ignores season/week.

**Grade** job uses the header season (`python grade.py --season {season}`). If week is set, pass `--week` too. **Predict** is `python predict.py` (engine infers next week; optional `--week` when the header week is set). **Update** is `python update.py` with no extra flags.

## Pages

### Explore

Four sections (tabs): Points, Offense EPA, Defense EPA, Net unit.

Each section: one horizontal bar chart and a sortable table. Columns and grain match `analysis.ipynb`:

**Points** (`schedules`, REG, completed games). Optional through-week: `week <= :week`.

| Column | Meaning |
|---|---|
| team | |
| games | |
| points_for, points_against, point_diff | |
| ppg, papg | |

Chart: `point_diff` by team.

**Offense** (`pbp` ⋈ `schedules`, REG, `play_type IN ('pass','run')`, group `posteam`). Higher EPA is better.

Columns: `team, snaps, off_epa_per_play, success_rate, yards_per_play, pass_epa_per_play, rush_epa_per_play, passing_yards, rushing_yards, tds, ints, sacks_taken`.

Chart: `off_epa_per_play`.

**Defense** — same play filter, group `defteam`. Lower EPA allowed is better.

Columns: `team, snaps, def_epa_per_play, success_rate_allowed, yards_per_play_allowed, pass_epa_allowed, rush_epa_allowed, sacks, ints, fumbles_recovered, tds_allowed`.

Chart: `def_epa_per_play`.

**Net** — join points + offense + defense. `net_epa = off_epa_per_play - def_epa_per_play`.

Columns: `team, off_epa_per_play, def_epa_per_play, net_epa, ppg, papg, point_diff`.

Chart: `net_epa`.

If `pbp` or `schedules` is missing, return `rows: []` and `reason: no_pbp` / `no_schedules`. Do not invent zeros.

### Board

Three blocks on one page.

**Lines** — `live_odds` filtered to header season, week, bookmaker. Columns: `gameday, week, away_team, home_team, spread_line, total_line, home_moneyline, away_moneyline, bookmaker`. `spread_line` is the home spread (negative = home favored). If no rows, `reason: no_live_odds` and point at `python update.py --odds`.

**Picks** — `game_predictions` for that season/week at the single latest `predicted_at` (one snapshot, all models together — not a per-model max). Ensemble first, then the rest of `MODEL_IDS`. Columns: `gameday, away_abbr, home_abbr, model_id, spread_pick, spread_confidence, total_pick, total_confidence, proj_home_score, proj_away_score`. Empty → `reason: no_predictions`.

**Grades** — ATS and O-U **separately**, pushes dropped per market (do not AND `spread_push` and `total_push` on the same average):

- ATS = `AVG(spread_correct)` where `spread_push IS NOT TRUE`
- O-U = `AVG(total_correct)` where `total_push IS NOT TRUE`
- `n_spread` / `n_total` counts for those filters

Group by `model_id`, filter header season (all graded weeks unless week is set). Missing view → `reason: no_grades`. These rows come from `grade.py`, not walk-forward.

### Recommendations

Two lists. Copy uses Play / Flag only.

**Plays** — from the latest ensemble rows for the header season/week.

A spread Play exists when `spread_confidence >= pick_threshold`. A total Play exists when `total_confidence >= pick_threshold`. Threshold default is `DEFAULT_PICK_THRESHOLD`; the page may pass `?threshold=`.

`models_agree` = count of non-ensemble models whose `spread_pick` (or `total_pick`) equals the ensemble pick, using the same latest `predicted_at` snapshot. Display `{models_agree}/{n_base_models}`.

Columns: `game` (away@home), `market` (`spread` \| `total`), `pick`, `line`, `confidence`, `models_agree`, `n_base_models`.

No ensemble snapshot → `plays: []`, `reason: no_ensemble_picks`. Under-threshold games are omitted (they are still leans on the Board).

**Team/unit flags** — rank 32 teams on stats-season REG tables (Explore queries). For each header-week game, emit a flag when any of these hold. At most two flags per team per game (highest priority first).

Priority, highest first:

1. **Offense vs weak defense** — team’s `off_epa_per_play` rank 1–5 and opponent’s `def_epa_per_play` rank 28–32 (defense EPA allowed: higher = worse).
2. **Defense vs strong offense** — team’s `def_epa_per_play` rank 1–5 (low allowed) and opponent’s `off_epa_per_play` rank 1–5.
3. **Net gap** — both teams ranked, `|net_epa_rank_a - net_epa_rank_b| >= 20`.
4. **Scoring** — team `ppg` rank 1–5 and opponent `papg` rank 28–32 (opponent allows the most points).

Ranks are 1 = best for that metric (`def_epa_per_play` and `papg`: 1 = lowest). Text is a short sentence, e.g. `SEA offense (off EPA #2) vs NYJ defense (EPA allowed #31)`. No bet verbs.

If stats-season PBP is missing, `flags: []` with `reason: no_pbp`. Games still listed as Plays can appear without flags.

### SQL

Textarea, Run, result grid. Saved-query chips fill the editor with the exact SQL from `analytics/queries.py`. Explore chips bind the Explore season (and through-week if set). Board/picks/grades chips bind the header season, week, and bookmaker.

Allowed: a single statement that is `SELECT`, `WITH`, `DESCRIBE`, or `SHOW`.

Rejected: multiple statements, or any statement whose first keyword is not in that allow list (including `INSERT`, `COPY`, `INSTALL`, `LOAD`, `ATTACH`, `PRAGMA`, DDL, and DML).

Limits: 15s timeout, 5_000 rows, return `truncated: true` if capped. Errors: HTTP 400, `{ "detail": "<short message>" }` — no traceback.

## HTTP API

All JSON. Envelope for table endpoints:

```json
{ "rows": [], "reason": null }
```

`reason` is a string when empty for a known cause (`no_pbp`, `no_schedules`, `no_live_odds`, `no_predictions`, `no_grades`, `no_ensemble_picks`, `pipeline_busy`).

| Method | Path | Notes |
|---|---|---|
| GET | `/api/meta` | `stats_season`, `board_season`, `board_week`, `bookmakers`, `views` (name → row count or missing), `job` |
| GET | `/api/explore/points` | `season`, optional `week` |
| GET | `/api/explore/offense` | same |
| GET | `/api/explore/defense` | same |
| GET | `/api/explore/net` | same |
| GET | `/api/board/odds` | `season`, `week`, `bookmaker` |
| GET | `/api/board/picks` | `season`, `week` |
| GET | `/api/board/grades` | `season`, optional `week` |
| GET | `/api/recommendations` | `season`, `week`, optional `threshold`; response `{ plays, flags, reason }` |
| POST | `/api/sql` | `{ "query": "..." }` → `{ "columns", "rows", "truncated" }` |
| GET | `/api/jobs/current` | `{ status: idle\|running\|failed\|succeeded, action, started_at, finished_at, log_tail }` |
| POST | `/api/jobs` | `{ "action": "update"\|"predict"\|"grade"\|"rebuild", "season"?, "week"? }` |

While a job holds the DuckDB write lock (view rebuild), query routes return **503** with `reason: pipeline_busy`. The UI keeps the last successful payload and shows a banner. Downloads that only write parquet do not 503.

`POST /api/jobs` while `status=running` → **409**.

## Jobs

`app/jobs.py` keeps process-local state (one FastAPI worker in v1: `uvicorn` without `--workers` > 1). Status is also written to `data/jobs/current.json` and logs to `data/jobs/current.log` so a refresh can show the last run.

Actions:

| action | argv |
|---|---|
| update | `{python} update.py` |
| predict | `{python} predict.py` plus `--week N` if week sent |
| grade | `{python} grade.py --season S` plus `--week N` if week sent |
| rebuild | `{python} setup_duckdb.py` |

`python` is `sys.executable`. `cwd` is the repo root. Capture stdout+stderr. On non-zero exit: `failed`, log retained. No parquet rollback. Retry is another POST.

Clear the in-memory Explore cache on `succeeded`.

## Caching

EPA queries scan ~1.3M PBP rows. Cache results in process memory keyed by `(name, season, week)`. TTL is “until a job succeeds”, not a timer. Odds/picks/recommendations are not cached (they change when predict/odds run).

## Error handling

- Missing view: empty `rows` + `reason`, UI names the CLI that fills it.
- Job failure: `failed` + log tail. Warehouse left as the script left it (`update.py` already skips nfelo on error).
- SQL reject/timeout/too many rows: 400, short message.
- Predict with no odds: job fails with the CLI `SystemExit` text.
- Bind `127.0.0.1` only. No auth.

## Frontend

Vite + React + TypeScript. React Router for the four pages. Plotly for Explore charts. Tables are sortable. Pipeline buttons disable while `running`. Poll `GET /api/jobs/current` every 1.5s while running, otherwise on load and after navigation.

Empty states quote the `reason` and the matching command from the README.

## Testing

Pytest, in-memory DuckDB (tiny dataframes registered as views). No full warehouse.

- Query column sets and a few values for points / offense / defense / net / odds / picks / grades.
- Plays: confidence 0.55 is included, 0.54 is not; `models_agree` counts matching non-ensemble picks.
- Flags: top-5 offense vs bottom-5 defense fires; two mid-pack teams produce no flags; cap two flags per team per game.
- SQL sandbox allow/deny list, including multiple statements and `COPY`.
- Jobs: fake subprocess; second start 409; failure → `failed`; success clears cache.
- FastAPI `TestClient`: `/api/meta`, one Explore route, SQL 400, jobs 409, pipeline_busy 503.

React: manual pass of four pages + one pipeline dry-run (`rebuild`). No browser automation in v1.

## How to run (once built)

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd web; npm install; npm run dev
# other terminal
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Add `fastapi`, `uvicorn`, and `pydantic` to `requirements.txt`. Document the UI in the README next to the notebook.

## Implementation order

1. `analytics/` queries + meta + tests (notebook switched over).
2. Recommendations + tests.
3. SQL sandbox + tests.
4. FastAPI routes + job runner + API tests.
5. React shell, chrome, four pages.
6. README.

That is one product, sequenced so each step is independently testable.
