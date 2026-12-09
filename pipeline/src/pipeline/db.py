
import json
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import psycopg.sql

from .shared.config import get_settings

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"
RO_ROLE = "dashboard_ro"
WRITER_ROLE = "pipeline_writer"


@contextmanager
def connect(url: str | None = None):
    conn = psycopg.connect(url or get_settings().database_url, autocommit=False)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def jdbc_url() -> str:
    u = urlparse(get_settings().database_url)
    qs = f"?{u.query}" if u.query else ""
    return f"jdbc:postgresql://{u.hostname}:{u.port or 5432}{u.path}{qs}"


def jdbc_props() -> dict:
    u = urlparse(get_settings().database_url)
    return {
        "user": u.username or "",
        "password": u.password or "",
        "driver": "org.postgresql.Driver",
        "batchsize": "20000",
        "reWriteBatchedInserts": "true",
    }


def _sql(name: str, schema: str | None = None) -> str:
    text = (SQL_DIR / name).read_text()
    return text.replace("{schema}", schema) if schema else text


def schema_exists(conn, schema: str) -> bool:
    row = conn.execute(
        "select 1 from information_schema.schemata where schema_name = %s", (schema,)
    ).fetchone()
    return row is not None


def grant_read(conn, schema: str) -> None:
    conn.execute(f"GRANT USAGE ON SCHEMA {schema} TO {RO_ROLE}")
    conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {RO_ROLE}")


def create_schema(kind: str, schema: str, *, drop_existing: bool = False) -> None:
    """kind: gold atau ml. membuat tabel kosong beserta hak baca."""
    with connect() as conn:
        if drop_existing:
            conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        conn.execute(_sql(f"{kind}.sql", schema))
        grant_read(conn, schema)


def add_indexes(kind: str, schema: str) -> None:
    with connect() as conn:
        conn.execute(_sql(f"{kind}_indexes.sql", schema))
    # analyze tidak boleh di dalam transaksi
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        for (t,) in conn.execute(
            "select table_name from information_schema.tables where table_schema = %s", (schema,)
        ).fetchall():
            conn.execute(f'ANALYZE {schema}."{t}"')


def swap_schema(kind: str, staging: str, live: str, run_id: str) -> int:
    """tukar staging menjadi live dalam satu transaksi dan catat versi data."""
    old = f"{live}_old"
    with connect() as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {old} CASCADE")
        if schema_exists(conn, live):
            conn.execute(f"ALTER SCHEMA {live} RENAME TO {old}")
        conn.execute(f"ALTER SCHEMA {staging} RENAME TO {live}")
        conn.execute(f"DROP SCHEMA IF EXISTS {old} CASCADE")
        row = conn.execute(
            "insert into ops.data_version (kind, run_id) values (%s, %s) returning id",
            (kind, run_id),
        ).fetchone()
        return row[0]


def copy_rows(schema: str, table: str, columns: list[str], rows, batch: int = 50_000) -> int:
    """memuat baris (iterable of tuple) dengan COPY per batch."""
    cols = ", ".join(columns)
    total = 0

    def flush(conn, buf: list):
        with conn.cursor() as cur, cur.copy(f"COPY {schema}.{table} ({cols}) FROM STDIN") as cp:
            for r in buf:
                cp.write_row(r)

    with connect() as conn:
        buf: list = []
        for r in rows:
            buf.append(r)
            if len(buf) >= batch:
                flush(conn, buf)
                total += len(buf)
                buf = []
        if buf:
            flush(conn, buf)
            total += len(buf)
    return total


def copy_dataframe(schema: str, table: str, df, batch: int = 100_000) -> int:
    cols = list(df.columns)

    def gen():
        for r in df.itertuples(index=False, name=None):
            yield tuple(None if _isnull(v) else v for v in r)

    return copy_rows(schema, table, cols, gen(), batch)


def _isnull(v) -> bool:
    try:
        return v != v or v is None
    except Exception:
        return False


def fetch_all(sql: str, params=None) -> list[tuple]:
    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def execute(sql: str, params=None) -> None:
    with connect() as conn:
        conn.execute(sql, params)


def upsert_profile(year: int, profile: dict) -> None:
    execute(
        "insert into ops.profile (year, profile) values (%s, %s::jsonb) "
        "on conflict (year) do update set profile = excluded.profile, updated_at = now()",
        (year, json.dumps(profile)),
    )


def db_init() -> None:
    """peran, hak, schema ops, serta schema gold dan ml kosong (idempoten). memakai kredensial admin."""
    s = get_settings()
    with psycopg.connect(s.database_admin_url, autocommit=True) as conn:
        dbname = conn.execute("select current_database()").fetchone()[0]
        for role, pwd in ((WRITER_ROLE, s.pipeline_writer_password), (RO_ROLE, s.dashboard_ro_password)):
            exists = conn.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            conn.execute(
                psycopg.sql.SQL(f"{verb} ROLE {role} LOGIN PASSWORD {{}}").format(psycopg.sql.Literal(pwd))
            )
        conn.execute(f'GRANT CONNECT ON DATABASE "{dbname}" TO {RO_ROLE}')
        conn.execute(f'GRANT CONNECT, CREATE ON DATABASE "{dbname}" TO {WRITER_ROLE}')
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS ops AUTHORIZATION {WRITER_ROLE}")
    with connect() as conn:
        conn.execute(_sql("ops.sql"))
        grant_read(conn, "ops")
        conn.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA ops GRANT SELECT ON TABLES TO {RO_ROLE}")
        for kind in ("gold", "ml"):
            if not schema_exists(conn, kind):
                conn.execute(_sql(f"{kind}.sql", kind))
                conn.execute(_sql(f"{kind}_indexes.sql", kind))
                grant_read(conn, kind)



