# Apache Superset (local)

Requires Docker Desktop. Warehouse parquet is bind-mounted read-only at `/warehouse`.

From the repo root:

```powershell
powershell -NoProfile -File superset\launch.ps1
```

That starts Docker if needed, `docker compose up -d --build`, waits for health, starts Refresh data on :8000, and opens http://127.0.0.1:8088. Login `admin` / `admin`.

Refresh data is the host app at http://127.0.0.1:8000.
