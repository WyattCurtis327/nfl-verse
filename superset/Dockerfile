FROM apache/superset:6.0.0

USER root

# Install into /app/.venv. System pip3 writes to /usr/local and upgrades
# SQLAlchemy to 2.x, which drops sqlalchemy.orm.eagerload. Superset 6.0
# imports that name and pins SQLAlchemy 1.4, whose Postgres driver is
# postgresql+psycopg2 (psycopg v3's dialect name needs SQLAlchemy 2).
RUN uv pip install --python /app/.venv/bin/python \
    "psycopg2-binary==2.9.6" \
    "duckdb>=1.4.2,<2" \
    "duckdb-engine>=0.17.0" \
    "sqlalchemy>=1.4,<2" \
    "dbt-core>=1.10.0,<2" \
    "dbt-duckdb>=1.9.0,<2"

COPY analytics /app/nflverse/analytics
COPY common.py /app/nflverse/common.py
COPY dbt_project.yml /app/nflverse/dbt_project.yml
COPY profiles.yml /app/nflverse/profiles.yml
COPY models /app/nflverse/models
COPY macros /app/nflverse/macros
COPY seeds /app/nflverse/seeds
COPY superset/warehouse.py /app/pythonpath/warehouse.py
COPY superset/seed_dashboards.py /app/pythonpath/seed_dashboards.py
COPY superset/duckdb_session.py /app/pythonpath/duckdb_session.py
COPY superset/superset_config.py /app/pythonpath/superset_config.py
COPY superset/docker-init.sh /app/docker-init.sh

RUN chmod +x /app/docker-init.sh \
    && mkdir -p /app/nflverse/analytics /app/nflverse/target /app/nflverse/logs /app/pythonpath \
    && chown -R superset:superset /app/nflverse /app/pythonpath

ENV PYTHONPATH="/app/pythonpath:/app/nflverse:${PYTHONPATH}"
ENV SUPERSET_CONFIG_PATH=/app/pythonpath/superset_config.py
ENV WAREHOUSE_DIR=/warehouse
ENV SUPERSET_DUCKDB=/app/superset_home/nflverse.duckdb
ENV DBT_PROFILES_DIR=/app/nflverse

USER superset
