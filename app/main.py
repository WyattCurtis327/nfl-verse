from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import duckdb
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from analytics.db import QueryCache, connect_readonly
from analytics.meta import warehouse_meta
from app.jobs import JobBusyError, current, start
from app.superset_sync import refresh_container_warehouse

CACHE = QueryCache()
REFRESH_HTML = Path(__file__).with_name("refresh.html")


def _is_lock_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "lock" in text or "conflict" in text


def _raise_pipeline_busy(exc: BaseException | None = None) -> None:
    if exc is None:
        raise HTTPException(status_code=503, detail={"reason": "pipeline_busy"})
    raise HTTPException(status_code=503, detail={"reason": "pipeline_busy"}) from exc


def get_con():
    try:
        con = connect_readonly()
    except duckdb.Error as exc:
        if _is_lock_error(exc):
            _raise_pipeline_busy(exc)
        raise
    try:
        yield con
    finally:
        con.close()


def _after_job_success() -> None:
    CACHE.clear()
    refresh_container_warehouse()


def start_job(
    action: str,
    *,
    season: int | None = None,
    week: int | None = None,
    source: str | None = None,
):
    return start(
        action,
        season=season,
        week=week,
        source=source,
        on_success=_after_job_success,
    )


class JobBody(BaseModel):
    action: str
    season: int | None = None
    week: int | None = None
    source: str | None = None


def create_app() -> FastAPI:
    app = FastAPI(title="nfl-verse refresh")

    @app.exception_handler(HTTPException)
    async def http_exc(request, exc: HTTPException):
        if exc.status_code == 503 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=503, content=exc.detail)
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(duckdb.Error)
    async def duckdb_exc(request, exc: duckdb.Error):
        if _is_lock_error(exc):
            return JSONResponse(status_code=503, content={"reason": "pipeline_busy"})
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.get("/", response_class=HTMLResponse)
    def home():
        return REFRESH_HTML.read_text(encoding="utf-8")

    @app.get("/api/meta")
    def meta(con: duckdb.DuckDBPyConnection = Depends(get_con)):
        try:
            payload = warehouse_meta(con)
        except duckdb.Error as exc:
            if _is_lock_error(exc):
                _raise_pipeline_busy(exc)
            raise
        payload["job"] = asdict(current())
        payload["superset_url"] = "http://127.0.0.1:8088"
        return payload

    @app.get("/api/jobs/current")
    def job_current():
        return asdict(current())

    @app.post("/api/jobs")
    def job_start(body: JobBody):
        try:
            state = start_job(
                action=body.action,
                season=body.season,
                week=body.week,
                source=body.source,
            )
        except JobBusyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return asdict(state)

    return app


app = create_app()
