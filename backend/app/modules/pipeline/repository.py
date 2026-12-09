from sqlalchemy import Connection, select

from app.shared import tables as t


def latest_version(conn: Connection):
    d = t.data_version
    stmt = select(d.c.id, d.c.kind, d.c.run_id, d.c.created_at).order_by(d.c.id.desc()).limit(1)
    return conn.execute(stmt).first()


def latest_run(conn: Connection):
    r = t.run_summary
    stmt = (
        select(
            r.c.run_id,
            r.c.finished_at,
            r.c.years_ok,
            r.c.years_failed,
            r.c.source_version,
            r.c.reconciliation,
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
