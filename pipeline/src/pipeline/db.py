import fcntl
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
IMPORTER_ROLE = "import_worker"
PUBLISH_LOCK_ID = 74200910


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
        "select 1 from information_schema.schemata where schema_name = %s",
        (schema,),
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
            "select table_name from information_schema.tables where table_schema = %s",
            (schema,),
        ).fetchall():
            conn.execute(f'ANALYZE {schema}."{t}"')


@contextmanager
def publish_lock(*, shared: bool = False):
    """kunci lokal dan advisory lock postgres agar publikasi dan pembacaan snapshot aman."""
    locks_dir = get_settings().locks_dir
    locks_dir.mkdir(parents=True, exist_ok=True)
    lock_path = locks_dir / "publish.lock"
    fh = lock_path.open("a+")
    lock_conn = psycopg.connect(get_settings().database_url, autocommit=True)
    pg_acquire = "pg_advisory_lock_shared" if shared else "pg_advisory_lock"
    pg_release = "pg_advisory_unlock_shared" if shared else "pg_advisory_unlock"
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        lock_conn.execute(f"select {pg_acquire}(%s)", (PUBLISH_LOCK_ID,))
        yield
    finally:
        try:
            lock_conn.execute(f"select {pg_release}(%s)", (PUBLISH_LOCK_ID,))
        finally:
            lock_conn.close()
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            fh.close()


def swap_schema(
    kind: str,
    staging: str,
    live: str,
    run_id: str,
    *,
    manifest: dict | None = None,
    source_gold_version: int | None = None,
    source_gold_run_id: str | None = None,
    active_years: list[int] | None = None,
    job_id: str | None = None,
) -> int:
    """tukar staging menjadi live dalam satu transaksi, idempoten per (kind, run_id)."""
    old = f"{live}_old"
    with connect() as conn:
        existing = conn.execute(
            "select id from ops.data_version where kind = %s and run_id = %s "
            "order by id desc limit 1",
            (kind, run_id),
        ).fetchone()
        if existing:
            conn.execute(f"DROP SCHEMA IF EXISTS {staging} CASCADE")
            return int(existing[0])

        conn.execute(f"DROP SCHEMA IF EXISTS {old} CASCADE")
        if schema_exists(conn, live):
            conn.execute(f"ALTER SCHEMA {live} RENAME TO {old}")
        conn.execute(f"ALTER SCHEMA {staging} RENAME TO {live}")
        conn.execute(f"DROP SCHEMA IF EXISTS {old} CASCADE")
        row = conn.execute(
            "insert into ops.data_version "
            "(kind, run_id, source_gold_version, source_gold_run_id, manifest) "
            "values (%s, %s, %s, %s, %s::jsonb) returning id, created_at",
            (
                kind,
                run_id,
                source_gold_version,
                source_gold_run_id,
                json.dumps(manifest, default=str) if manifest is not None else None,
            ),
        ).fetchone()
        version_id, created_at = int(row[0]), row[1]

        conn.execute(
            "insert into ops.pipeline_status (slot) values ('active') "
            "on conflict (slot) do nothing"
        )
        if kind == "gold":
            years = sorted({int(y) for y in active_years}) if active_years is not None else None
            conn.execute(
                "update ops.pipeline_status set "
                "gold_version = %s, gold_run_id = %s, gold_published_at = %s, "
                "active_years = coalesce(%s, active_years), "
                "job_id = coalesce(%s, job_id), updated_at = now() "
                "where slot = 'active'",
                (version_id, run_id, created_at, years, job_id),
            )
        elif kind == "ml":
            conn.execute(
                "update ops.pipeline_status set "
                "ml_version = %s, ml_run_id = %s, ml_source_gold_version = %s, "
                "ml_state = 'succeeded', ml_message = %s, updated_at = now() "
                "where slot = 'active'",
                (version_id, run_id, source_gold_version, f"Model {run_id} terbit"),
            )
        return version_id


def latest_version(kind: str) -> dict | None:
    rows = fetch_all(
        "select id, run_id, created_at, source_gold_version, source_gold_run_id, manifest "
        "from ops.data_version where kind = %s order by id desc limit 1",
        (kind,),
    )
    if not rows:
        return None
    vid, rid, created_at, sgv, sgr, manifest = rows[0]
    return {
        "id": int(vid),
        "run_id": rid,
        "created_at": created_at.isoformat() if created_at else None,
        "source_gold_version": int(sgv) if sgv is not None else None,
        "source_gold_run_id": sgr,
        "manifest": manifest,
    }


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


def upsert_yearly_stats(year: int, run_id: str, stats: dict) -> None:
    execute(
        "insert into ops.yearly_stats (year, run_id, stats) values (%s, %s, %s::jsonb) "
        "on conflict (year) do update set run_id = excluded.run_id, "
        "stats = excluded.stats, updated_at = now()",
        (year, run_id, json.dumps(stats)),
    )


def db_init() -> None:
    """peran, hak, schema ops/imports, serta schema gold dan ml kosong (idempoten)."""
    s = get_settings()
    with psycopg.connect(s.database_admin_url, autocommit=True) as conn:
        dbname = conn.execute("select current_database()").fetchone()[0]
        roles = (
            (WRITER_ROLE, s.pipeline_writer_password),
            (RO_ROLE, s.dashboard_ro_password),
            (IMPORTER_ROLE, s.import_worker_password),
        )
        for role, pwd in roles:
            exists = conn.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            conn.execute(
                psycopg.sql.SQL(f"{verb} ROLE {role} LOGIN PASSWORD {{}}").format(
                    psycopg.sql.Literal(pwd)
                )
            )
        conn.execute(f'GRANT CONNECT ON DATABASE "{dbname}" TO {RO_ROLE}')
        conn.execute(f'GRANT CONNECT ON DATABASE "{dbname}" TO {IMPORTER_ROLE}')
        conn.execute(f'GRANT CONNECT, CREATE ON DATABASE "{dbname}" TO {WRITER_ROLE}')
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS ops AUTHORIZATION {WRITER_ROLE}")
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS imports AUTHORIZATION {WRITER_ROLE}")
        # cabut hak schema internal imports dari public dan dashboard_ro
        conn.execute("REVOKE ALL ON SCHEMA imports FROM PUBLIC")
        conn.execute(f"REVOKE ALL ON SCHEMA imports FROM {RO_ROLE}")
    with connect() as conn:
        conn.execute(_sql("ops.sql"))
        conn.execute(_sql("imports.sql"))
        grant_read(conn, "ops")
        conn.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA ops GRANT SELECT ON TABLES TO {RO_ROLE}")

        conn.execute(f"REVOKE ALL ON SCHEMA imports FROM {RO_ROLE}")
        conn.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA imports FROM {RO_ROLE}")
        conn.execute(f"GRANT USAGE ON SCHEMA imports TO {IMPORTER_ROLE}")
        conn.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES "
            f"IN SCHEMA imports TO {IMPORTER_ROLE}"
        )
        conn.execute(
            f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA imports TO {IMPORTER_ROLE}"
        )
        conn.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA imports "
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {IMPORTER_ROLE}"
        )
        conn.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA imports "
            f"GRANT USAGE, SELECT ON SEQUENCES TO {IMPORTER_ROLE}"
        )

        # import_worker hanya boleh membaca versi/ringkasan dan menulis status publik ops
        conn.execute(f"GRANT USAGE ON SCHEMA ops TO {IMPORTER_ROLE}")
        conn.execute(
            f"GRANT SELECT, INSERT, UPDATE ON TABLE ops.pipeline_status TO {IMPORTER_ROLE}"
        )
        conn.execute(
            f"GRANT SELECT ON TABLE ops.data_version, ops.run_summary TO {IMPORTER_ROLE}"
        )

        for kind in ("gold", "ml"):
            if not schema_exists(conn, kind):
                conn.execute(_sql(f"{kind}.sql", kind))
                conn.execute(_sql(f"{kind}_indexes.sql", kind))
                grant_read(conn, kind)

        # sinkronkan baris status aktif bila gold/ml sudah terisi sebelumnya
        gv = conn.execute(
            "select id, run_id, created_at from ops.data_version "
            "where kind = 'gold' order by id desc limit 1"
        ).fetchone()
        mv = conn.execute(
            "select id, run_id, source_gold_version from ops.data_version "
            "where kind = 'ml' order by id desc limit 1"
        ).fetchone()
        yrs = conn.execute(
            "select array_agg(distinct year order by year) from gold.effort_monthly"
        ).fetchone()[0]
        if gv:
            conn.execute(
                "update ops.pipeline_status set "
                "gold_version = coalesce(gold_version, %s), "
                "gold_run_id = coalesce(gold_run_id, %s), "
                "gold_published_at = coalesce(gold_published_at, %s), "
                "active_years = coalesce(%s, active_years) "
                "where slot = 'active'",
                (gv[0], gv[1], gv[2], yrs),
            )
        if mv:
            conn.execute(
                "update ops.pipeline_status set "
                "ml_version = coalesce(ml_version, %s), "
                "ml_run_id = coalesce(ml_run_id, %s), "
                "ml_source_gold_version = coalesce(ml_source_gold_version, %s), "
                "ml_state = case when ml_state = 'idle' then 'succeeded' else ml_state end "
                "where slot = 'active'",
                (mv[0], mv[1], mv[2]),
            )
