import json
import logging
import threading

import psycopg

from .airflow_client import AirflowClient
from .config import get_importer_settings

log = logging.getLogger(__name__)


def _conn():
    return psycopg.connect(get_importer_settings().import_database_url, autocommit=False)


def _record_event(
    conn,
    job_id: str,
    stage: str,
    state: str,
    *,
    attempt: int = 0,
    completed_steps: int | None = None,
    total_steps: int | None = None,
    message: str | None = None,
    detail: dict | None = None,
    ml_only: bool = False,
) -> None:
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
        "insert into ops.pipeline_status (slot) values ('active') on conflict (slot) do nothing"
    )
    if ml_only:
        conn.execute(
            "update ops.pipeline_status set "
            "ml_state = %s, ml_message = %s, updated_at = now() where slot = 'active'",
            (state, message),
        )
    else:
        conn.execute(
            "update ops.pipeline_status set "
            "job_id = %s, stage = %s, state = %s, "
            "completed_steps = coalesce(%s, completed_steps), "
            "total_steps = coalesce(%s, total_steps), "
            "attempt = greatest(attempt, %s), message = %s, updated_at = now() "
            "where slot = 'active'",
            (job_id, stage, state, completed_steps, total_steps, attempt, message),
        )


def compute_ml_split(active_years: list[int]) -> tuple[dict | None, str | None]:
    """tentukan split ML untuk pembaruan otomatis setelah gold terbit."""
    ys = sorted({int(y) for y in active_years})
    if len(ys) >= 13 and ys[0] == 2012 and ys[-1] >= 2024:
        return {"train_end": 2020, "val_end": 2022, "test_end": 2023}, None
    consecutive = bool(ys) and ys == list(range(ys[0], ys[-1] + 1))
    if consecutive and len(ys) >= 5:
        hi = ys[-1]
        return {"train_end": hi - 2, "val_end": hi - 1, "test_end": hi}, None
    return None, "Data belum cukup atau memiliki tahun terlewat untuk pelatihan otomatis"


class Dispatcher:
    def __init__(self) -> None:
        self._client = AirflowClient()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="import-dispatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3.0)

    def _loop(self) -> None:
        s = get_importer_settings()
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                log.warning("dispatcher tick gagal: %s", exc)
            self._stop.wait(s.dispatcher_poll_seconds)

    def tick(self) -> None:
        self._reconcile_running()
        self._dispatch_next()
        self._reconcile_ml()

    def _dispatch_next(self) -> None:
        with _conn() as conn:
            active = conn.execute(
                "select 1 from imports.jobs where state = 'running' limit 1"
            ).fetchone()
            if active:
                return
            row = conn.execute(
                "select job_id, year, attempt, max_attempts "
                "from imports.jobs where state in ('queued', 'retrying') "
                "order by created_at asc for update skip locked limit 1"
            ).fetchone()
            if not row:
                return
            job_id, year, attempt, max_attempts = row
            next_attempt = int(attempt) + 1
            dag_run_id = f"imp_{job_id}_a{next_attempt}"
            try:
                self._client.trigger_dag(
                    "gfw_pipeline",
                    dag_run_id,
                    {
                        "years": [int(year)],
                        "force": True,
                        "keep_raw": False,
                        "start_at": "ingest",
                        "strict_mode": True,
                        "source": "upload",
                        "job_id": job_id,
                    },
                )
            except Exception as exc:
                if next_attempt >= int(max_attempts):
                    conn.execute(
                        "update imports.jobs set state = 'failed', stage = 'antrean', "
                        "attempt = %s, error_code = 'airflow_unreachable', "
                        "error_message = %s, updated_at = now(), finished_at = now() "
                        "where job_id = %s",
                        (next_attempt, str(exc), job_id),
                    )
                    _record_event(
                        conn,
                        job_id,
                        "antrean",
                        "failed",
                        attempt=next_attempt,
                        message=f"Gagal memicu Airflow: {exc}",
                    )
                else:
                    conn.execute(
                        "update imports.jobs set state = 'retrying', attempt = %s, "
                        "error_message = %s, updated_at = now() where job_id = %s",
                        (next_attempt, str(exc), job_id),
                    )
                    _record_event(
                        conn,
                        job_id,
                        "antrean",
                        "retrying",
                        attempt=next_attempt,
                        message="Airflow belum terjangkau, akan dicoba ulang",
                    )
                conn.commit()
                return

            conn.execute(
                "update imports.jobs set state = 'running', stage = 'antrean', "
                "attempt = %s, dag_run_id = %s, started_at = coalesce(started_at, now()), "
                "error_code = null, error_message = null, updated_at = now() where job_id = %s",
                (next_attempt, dag_run_id, job_id),
            )
            _record_event(
                conn,
                job_id,
                "antrean",
                "running",
                attempt=next_attempt,
                completed_steps=0,
                total_steps=7,
                message=f"Airflow menerima run {dag_run_id}",
                detail={"dag_run_id": dag_run_id},
            )
            conn.commit()

    def _reconcile_running(self) -> None:
        with _conn() as conn:
            rows = conn.execute(
                "select job_id, year, attempt, dag_run_id "
                "from imports.jobs where state = 'running' and dag_run_id is not null"
            ).fetchall()
            for job_id, year, attempt, dag_run_id in rows:
                try:
                    dr = self._client.get_dag_run("gfw_pipeline", dag_run_id)
                except Exception as exc:
                    log.warning("tidak bisa cek status %s: %s", dag_run_id, exc)
                    continue
                af_state = str(dr.get("state") or "").lower()
                if af_state == "success":
                    gv = conn.execute(
                        "select id, manifest from ops.data_version "
                        "where kind = 'gold' order by id desc limit 1"
                    ).fetchone()
                    gold_ver = int(gv[0]) if gv else None
                    years = (gv[1] or {}).get("years", []) if gv else []
                    conn.execute(
                        "update imports.jobs set state = 'succeeded', stage = 'publikasi', "
                        "output_gold_version = %s, finished_at = now(), updated_at = now() "
                        "where job_id = %s",
                        (gold_ver, job_id),
                    )
                    _record_event(
                        conn,
                        job_id,
                        "publikasi",
                        "succeeded",
                        attempt=int(attempt),
                        completed_steps=7,
                        total_steps=7,
                        message=f"Data tahun {year} berhasil dipublikasikan",
                        detail={"gold_version": gold_ver},
                    )
                    self._maybe_trigger_ml(conn, job_id, gold_ver, years)
                    conn.commit()
                elif af_state == "failed":
                    conn.execute(
                        "update imports.jobs set state = 'failed', error_code = 'dag_failed', "
                        "error_message = 'Pipeline Airflow gagal; versi data lama tetap aktif', "
                        "finished_at = now(), updated_at = now() where job_id = %s",
                        (job_id,),
                    )
                    _record_event(
                        conn,
                        job_id,
                        "verifikasi",
                        "failed",
                        attempt=int(attempt),
                        message="Pipeline gagal; data aktif tetap aman",
                    )
                    conn.commit()

    def _maybe_trigger_ml(
        self, conn, job_id: str, gold_version: int | None, active_years: list[int]
    ) -> None:
        if not gold_version:
            return
        split, reason = compute_ml_split(active_years)
        if not split:
            _record_event(
                conn,
                job_id,
                "prediksi",
                "deferred",
                message=reason,
                ml_only=True,
            )
            return
        ml_run_id = f"ml_{job_id}_g{gold_version}"
        try:
            self._client.trigger_dag(
                "gfw_train",
                ml_run_id,
                {
                    "models": ["lr", "xgb"],
                    "train_end": split["train_end"],
                    "val_end": split["val_end"],
                    "test_end": split["test_end"],
                    "sample_rows": 2_000_000,
                    "max_publish_cells": 20_000,
                    "job_id": job_id,
                    "source_gold_version": int(gold_version),
                },
            )
            conn.execute(
                "update imports.jobs set ml_dag_run_id = %s, updated_at = now() "
                "where job_id = %s",
                (ml_run_id, job_id),
            )
            _record_event(
                conn,
                job_id,
                "prediksi",
                "queued",
                completed_steps=0,
                total_steps=4,
                message=f"Pelatihan ulang dijadwalkan untuk versi gold #{gold_version}",
                detail={"ml_dag_run_id": ml_run_id, "split": split},
                ml_only=True,
            )
        except Exception as exc:
            _record_event(
                conn,
                job_id,
                "prediksi",
                "failed",
                message=f"Gagal memicu pelatihan ML: {exc}",
                ml_only=True,
            )

    def _reconcile_ml(self) -> None:
        with _conn() as conn:
            rows = conn.execute(
                "select job_id, ml_dag_run_id from imports.jobs "
                "where ml_dag_run_id is not null and output_ml_version is null"
            ).fetchall()
            for job_id, ml_run_id in rows:
                try:
                    dr = self._client.get_dag_run("gfw_train", ml_run_id)
                except Exception:
                    continue
                st = str(dr.get("state") or "").lower()
                if st == "success":
                    mv = conn.execute(
                        "select id from ops.data_version where kind = 'ml' order by id desc limit 1"
                    ).fetchone()
                    ver = int(mv[0]) if mv else None
                    conn.execute(
                        "update imports.jobs set output_ml_version = %s, updated_at = now() "
                        "where job_id = %s",
                        (ver, job_id),
                    )
                    conn.commit()
                elif st == "failed":
                    _record_event(
                        conn,
                        job_id,
                        "prediksi",
                        "failed",
                        message="Pelatihan ML gagal; data aktual tetap aktif",
                        ml_only=True,
                    )
                    conn.execute(
                        "update imports.jobs set ml_dag_run_id = null, updated_at = now() "
                        "where job_id = %s",
                        (job_id,),
                    )
                    conn.commit()
