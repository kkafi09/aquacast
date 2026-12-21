import json
import logging

from . import db

log = logging.getLogger(__name__)


def emit_event(
    job_id: str | None,
    stage: str,
    state: str,
    *,
    year: int | None = None,
    attempt: int = 0,
    completed_steps: int | None = None,
    total_steps: int | None = None,
    message: str | None = None,
    detail: dict | None = None,
    ml_only: bool = False,
) -> None:
    """catat event impor dan perbarui ops.pipeline_status; aman no-op bila job_id kosong."""
    if not job_id:
        return
    try:
        with db.connect() as conn:
            conn.execute(
                "insert into imports.job_events "
                "(job_id, stage, state, attempt, completed_steps, total_steps, message, detail) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)",
                (
                    job_id,
                    stage,
                    state,
                    attempt,
                    completed_steps,
                    total_steps,
                    message,
                    json.dumps(detail, default=str) if detail is not None else None,
                ),
            )
            conn.execute(
                "insert into ops.pipeline_status (slot) values ('active') "
                "on conflict (slot) do nothing"
            )
            if ml_only:
                conn.execute(
                    "update ops.pipeline_status set "
                    "ml_state = %s, ml_message = %s, updated_at = now() "
                    "where slot = 'active'",
                    (state, message),
                )
            else:
                conn.execute(
                    "update ops.pipeline_status set "
                    "job_id = %s, year = coalesce(%s, year), stage = %s, state = %s, "
                    "completed_steps = coalesce(%s, completed_steps), "
                    "total_steps = coalesce(%s, total_steps), "
                    "attempt = greatest(attempt, %s), message = %s, updated_at = now(), "
                    "started_at = case when %s = 'running' and started_at is null "
                    "then now() else started_at end "
                    "where slot = 'active'",
                    (
                        job_id,
                        year,
                        stage,
                        state,
                        completed_steps,
                        total_steps,
                        attempt,
                        message,
                        state,
                    ),
                )
            if not ml_only:
                conn.execute(
                    "update imports.jobs set "
                    "stage = %s, state = %s, attempt = greatest(attempt, %s), "
                    "updated_at = now(), "
                    "started_at = case when %s = 'running' and started_at is null "
                    "then now() else started_at end "
                    "where job_id = %s",
                    (stage, state, attempt, state, job_id),
                )
    except Exception as exc:
        # kegagalan pencatatan event tidak boleh menutupi hasil tahap data
        log.warning("gagal menulis event %s/%s untuk %s: %s", stage, state, job_id, exc)
