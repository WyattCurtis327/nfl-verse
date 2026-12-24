#!/usr/bin/env bash
set -euo pipefail

# Stay on the image venv. Do not prepend system site-packages: that loads
# SQLAlchemy 2 and breaks `from sqlalchemy.orm import eagerload`.
PY=/app/.venv/bin/python
SUPERSET=/app/.venv/bin/superset

echo "superset db upgrade"
"$PY" -c 'import sqlalchemy; print("SQLAlchemy", sqlalchemy.__version__)'
"$SUPERSET" db upgrade

echo "create admin"
"$SUPERSET" fab create-admin \
  --username "${ADMIN_USERNAME:-admin}" \
  --firstname Admin \
  --lastname User \
  --email "${ADMIN_EMAIL:-admin@localhost}" \
  --password "${ADMIN_PASSWORD:-admin}" || true

echo "superset init"
"$SUPERSET" init

echo "warehouse views"
"$PY" /app/pythonpath/warehouse.py

echo "seed dashboards"
"$PY" /app/pythonpath/seed_dashboards.py || echo "seed_dashboards skipped"
