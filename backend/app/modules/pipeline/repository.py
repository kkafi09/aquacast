from sqlalchemy import Connection, func, literal, select

from app.shared import tables as t
from app.shared.db import ops_schema_caps


def latest_version(conn: Connection):
    d = t.data_version
    stmt = (
        select(d.c.id, d.c.kind, d.c.run_id, d.c.created_at)
        .order_by(d.c.id.desc())
        .limit(1)
    )
    return conn.execute(stmt).first()


def latest_version_id(conn: Connection) -> int | None:
    d = t.data_version
    val = conn.execute(select(func.max(d.c.id))).scalar()
    return int(val) if val is not None else None


def latest_version_by_kind(conn: Connection, kind: str):
    d = t.data_version
    sgv = d.c.source_gold_version if ops_schema_caps(conn)["source_gold_version"] else literal(None)
    stmt = (
        select(d.c.id, d.c.kind, d.c.run_id, d.c.created_at, sgv)
        .where(d.c.kind == kind)
        .order_by(d.c.id.desc())
        .limit(1)
    )
    return conn.execute(stmt).first()


def active_years(conn: Connection) -> list[int]:
    m = t.effort_monthly
    return [int(r[0]) for r in conn.execute(select(m.c.year).distinct().order_by(m.c.year)).all()]


def latest_run(conn: Connection):
    r = t.run_summary
    if not ops_schema_caps(conn)["run_summary_ext"]:
        stmt = (
            select(
                r.c.run_id,
                r.c.finished_at,
                r.c.years_ok,
                r.c.years_failed,
                r.c.source_version,
                r.c.reconciliation,
                literal(None),
                literal(None),
                literal(None),
                literal(None),
                literal(None),
                literal(None),
                literal(None),
                literal(None),
            )
            .order_by(r.c.finished_at.desc())
            .limit(1)
        )
        return conn.execute(stmt).first()
    stmt = (
        select(
            r.c.run_id,
            r.c.finished_at,
            r.c.years_ok,
            r.c.years_failed,
            r.c.source_version,
            r.c.reconciliation,
            r.c.years_requested,
            r.c.years_reused,
            r.c.years_published,
            r.c.strict_mode,
            r.c.gate_ok,
            r.c.gate_error,
            r.c.published,
            r.c.timings,
        )
        .order_by(r.c.finished_at.desc())
        .limit(1)
    )
    return conn.execute(stmt).first()


def quality(conn: Connection, run_id: str):
    q = t.quality_report
    stmt = (
        select(
            q.c.year,
            q.c.status,
            q.c.rows_raw,
            q.c.rows_silver,
            q.c.rows_rejected,
            q.c.checks,
            q.c.created_at,
        )
        .where(q.c.run_id == run_id)
        .order_by(q.c.year)
    )
    return conn.execute(stmt).all()


def status_row(conn: Connection):
    if not ops_schema_caps(conn)["pipeline_status"]:
        return None
    p = t.pipeline_status
    stmt = select(
        p.c.job_id,
        p.c.year,
        p.c.stage,
        p.c.state,
        p.c.completed_steps,
        p.c.total_steps,
        p.c.started_at,
        p.c.updated_at,
        p.c.attempt,
        p.c.message,
        p.c.gold_version,
        p.c.gold_run_id,
        p.c.gold_published_at,
        p.c.ml_version,
        p.c.ml_run_id,
        p.c.ml_source_gold_version,
        p.c.ml_state,
        p.c.ml_message,
        p.c.active_years,
    ).where(p.c.slot == "active")
    return conn.execute(stmt).first()


def yearly_stats(conn: Connection):
    if not ops_schema_caps(conn)["yearly_stats"]:
        return []
    s = t.yearly_stats
    stmt = select(s.c.year, s.c.run_id, s.c.stats, s.c.updated_at).order_by(s.c.year)
    return conn.execute(stmt).all()
