import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = os.environ.get(
    "SQLALCHEMY_DATABASE_URI",
    "postgresql+psycopg2://superset:superset@db:5432/superset",
)

PREVENT_UNSAFE_DB_CONNECTIONS = False
TALISMAN_ENABLED = False
WTF_CSRF_ENABLED = True
ENABLE_PROXY_FIX = True
ROW_LIMIT = 10000
SQL_MAX_ROW = 100000
SUPERSET_WEBSERVER_TIMEOUT = 120

FEATURE_FLAGS = {
    "ALERT_REPORTS": False,
}

HTML_SANITIZATION_SCHEMA_EXTENSIONS = {
    "attributes": {
        "iframe": ["src", "width", "height", "style", "frameborder", "title"],
    },
    "tagNames": ["iframe"],
}

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")

CACHE_CONFIG = {
    "CACHE_TYPE": "RedisCache",
    "CACHE_DEFAULT_TIMEOUT": 60,
    "CACHE_KEY_PREFIX": "superset_",
    "CACHE_REDIS_URL": REDIS_URL,
}
DATA_CACHE_CONFIG = {
    **CACHE_CONFIG,
    "CACHE_KEY_PREFIX": "superset_data_",
    "CACHE_DEFAULT_TIMEOUT": 60,
}
FILTER_STATE_CACHE_CONFIG = {
    **CACHE_CONFIG,
    "CACHE_KEY_PREFIX": "superset_filter_",
}
EXPLORE_FORM_DATA_CACHE_CONFIG = {
    **CACHE_CONFIG,
    "CACHE_KEY_PREFIX": "superset_explore_",
}


def _install_duckdb_search_path() -> None:
    """Point each SQL Lab session at the schema selected in the dropdown.

    The dropdown value is catalog.schema (nflverse.semantic). DuckDB does not
    switch to it on its own, so unqualified names such as sem_game look in main.
    """
    from duckdb_session import search_path_prequery
    from superset.db_engine_specs.duckdb import DuckDBEngineSpec

    def get_prequeries(cls, database, catalog=None, schema=None):  # noqa: ARG001
        return [search_path_prequery(schema)]

    DuckDBEngineSpec.get_prequeries = classmethod(get_prequeries)
    DuckDBEngineSpec.supports_dynamic_schema = True


_install_duckdb_search_path()
