import pandas as pd

from analytics.db import VIEW_REASONS, QueryCache, missing_reason, rows_payload, view_exists


def test_view_exists_false_when_missing(mem):
    assert view_exists(mem, "dim_game") is False


def test_view_exists_true_for_table(mem):
    mem.execute("CREATE TABLE dim_game AS SELECT 1 AS x")
    assert view_exists(mem, "dim_game") is True


def test_missing_reason_maps_view_name():
    assert VIEW_REASONS["fact_game_prediction"] == "no_predictions"
    assert VIEW_REASONS["fact_prediction_grade"] == "no_grades"
    assert VIEW_REASONS["fact_game_line"] == "no_live_odds"


def test_missing_reason_returns_first_absent(mem):
    mem.execute("CREATE TABLE dim_game AS SELECT 1 AS x")
    assert missing_reason(mem, "dim_game", "fact_play") == "no_pbp"


def test_query_cache_get_set_clear():
    cache = QueryCache()
    assert cache.get(("points", 2025, None)) is None
    cache.set(("points", 2025, None), [1])
    assert cache.get(("points", 2025, None)) == [1]
    cache.clear()
    assert cache.get(("points", 2025, None)) is None


def test_rows_payload_replaces_nan():
    frame = pd.DataFrame([{"team": "SEA", "ppg": float("nan")}])
    rows = rows_payload(frame)
    assert rows == [{"team": "SEA", "ppg": None}]
