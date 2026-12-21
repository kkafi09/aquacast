from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Connection, Engine, create_engine, func, select, text

from app.config import get_settings
from app.shared.tables import data_version


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    # read-only session and statement timeout are enforced server side too,
    # so a bug here can never write
    options = f"-c default_transaction_read_only=on -c statement_timeout={s.statement_timeout_ms}"
    return create_engine(
        s.sqlalchemy_url,
        pool_size=s.pool_size,
        max_overflow=s.pool_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_timeout=10,
        connect_args={"connect_timeout": s.connect_timeout_seconds, "options": options},
    )


@contextmanager
def read_conn() -> Iterator[Connection]:
    with get_engine().connect() as conn:
        yield conn


def read_data_version() -> int | None:
    with read_conn() as conn:
        return conn.execute(select(func.max(data_version.c.id))).scalar()


def ops_schema_caps(conn: Connection) -> dict[str, bool]:
    # keep read API working against older production ops schema before migration
    rows = conn.execute(
        text(
            "select table_name, column_name from information_schema.columns "
            "where table_schema = 'ops'"
        )
    ).all()
    cols = {(r[0], r[1]) for r in rows}
    return {
        "source_gold_version": ("data_version", "source_gold_version") in cols,
        "run_summary_ext": ("run_summary", "years_requested") in cols,
        "pipeline_status": ("pipeline_status", "slot") in cols,
        "yearly_stats": ("yearly_stats", "year") in cols,
    }


def ping() -> None:
    with read_conn() as conn:
        conn.execute(select(1))


def dispose_engine() -> None:
    if get_engine.cache_info().currsize:
        get_engine().dispose()
