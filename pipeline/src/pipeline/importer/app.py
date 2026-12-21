import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel

from . import auth, catalog, storage
from .config import get_importer_settings
from .dispatcher import Dispatcher, _record_event, compute_ml_split

dispatcher = Dispatcher()


def _conn():
    return psycopg.connect(get_importer_settings().import_database_url, autocommit=False)


def _active_gold(conn) -> tuple[int | None, set[int], dict[int, str]]:
    row = conn.execute(
        "select id, manifest from ops.data_version where kind = 'gold' order by id desc limit 1"
    ).fetchone()
    if not row:
        return None, set(), {}
    vid = int(row[0])
    mf = row[1] if isinstance(row[1], dict) else {}
    parts = mf.get("partitions", [])
    years = {int(y) for y in mf.get("years", [])}
    md5s = {int(p["year"]): str(p.get("source_md5") or "") for p in parts}
    # fallback untuk versi gold lama yang belum menyimpan manifest di ops.data_version
    if not years:
        st = conn.execute(
            "select active_years from ops.pipeline_status where slot = 'active'"
        ).fetchone()
        years = {int(y) for y in (st[0] or [])} if st else set()
        qdir = get_importer_settings().data_dir / "silver" / "_quality"
        for y in years:
            qp = qdir / f"{y}.json"
            if qp.exists():
                md5s[y] = str(json.loads(qp.read_text()).get("source_md5") or "")
    return vid, years, md5s


def _serialize_job(row, events: list | None = None) -> dict:
    data = {
        "job_id": row[0],
        "year": row[1],
        "source_kind": row[2],
        "archive_name": row[3],
        "sha256": row[4],
        "md5": row[5],
        "size_bytes": row[6],
        "operator_name": row[7],
        "stage": row[8],
        "state": row[9],
        "attempt": row[10],
        "max_attempts": row[11],
        "dag_run_id": row[12],
        "ml_dag_run_id": row[13],
        "source_gold_version": row[14],
        "output_gold_version": row[15],
        "output_ml_version": row[16],
        "error_code": row[17],
        "error_message": row[18],
        "created_at": row[19].isoformat() if row[19] else None,
        "started_at": row[20].isoformat() if row[20] else None,
        "updated_at": row[21].isoformat() if row[21] else None,
        "finished_at": row[22].isoformat() if row[22] else None,
    }
    if events is not None:
        data["events"] = [
            {
                "id": e[0],
                "stage": e[1],
                "state": e[2],
                "attempt": e[3],
                "completed_steps": e[4],
                "total_steps": e[5],
                "message": e[6],
                "detail": e[7],
                "created_at": e[8].isoformat() if e[8] else None,
            }
            for e in events
        ]
    return data


_JOB_COLS = (
    "job_id, year, source_kind, archive_name, sha256, md5, size_bytes, operator_name, "
    "stage, state, attempt, max_attempts, dag_run_id, ml_dag_run_id, source_gold_version, "
    "output_gold_version, output_ml_version, error_code, error_message, "
    "created_at, started_at, updated_at, finished_at"
)


class LoginBody(BaseModel):
    username: str
    password: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    storage.cleanup_stale_tmp()
    if get_importer_settings().dispatcher_enabled:
        dispatcher.start()
    yield
    dispatcher.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="AquaCast Importer Service", version="1.0.0", lifespan=lifespan)

    @app.get("/imports/health")
    def health():
        s = get_importer_settings()
        return {"status": "ok" if s.auth_configured else "disabled"}

    @app.get("/imports/auth/me")
    def auth_me(request: Request):
        s = get_importer_settings()
        if not s.auth_configured:
            return {"enabled": False, "authenticated": False}
        sess = auth.get_session(request)
        if not sess:
            return {"enabled": True, "authenticated": False}
        return {
            "enabled": True,
            "authenticated": True,
            "operator_name": sess["operator_name"],
            "csrf_token": sess["csrf_token"],
            "expires_at": sess["expires_at"],
        }

    @app.post("/imports/auth/login")
    def auth_login(body: LoginBody, request: Request, response: Response):
        return auth.login(request, response, body.username, body.password)

    @app.post("/imports/auth/logout")
    def auth_logout(request: Request, response: Response):
        return auth.logout(request, response)

    @app.get("/imports/catalog")
    def get_catalog(request: Request):
        auth.require_operator(request)
        with _conn() as conn:
            _, active_years, _ = _active_gold(conn)
            running = {
                int(r[0])
                for r in conn.execute(
                    "select year from imports.jobs "
                    "where state in ('queued', 'running', 'retrying')"
                ).fetchall()
            }
        return {"items": catalog.list_catalog(active_years, running)}

    @app.get("/imports/jobs")
    def list_jobs(request: Request):
        auth.require_operator(request)
        with _conn() as conn:
            rows = conn.execute(
                f"select {_JOB_COLS} from imports.jobs order by created_at desc limit 30"
            ).fetchall()
        return {"items": [_serialize_job(r) for r in rows]}

    @app.get("/imports/jobs/{job_id}")
    def get_job(job_id: str, request: Request):
        auth.require_operator(request)
        with _conn() as conn:
            row = conn.execute(
                f"select {_JOB_COLS} from imports.jobs where job_id = %s",
                (job_id,),
            ).fetchone()
            if not row:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "not_found", "message": "Job impor tidak ditemukan."},
                )
            events = conn.execute(
                "select id, stage, state, attempt, completed_steps, total_steps, "
                "message, detail, created_at from imports.job_events "
                "where job_id = %s order by id asc",
                (job_id,),
            ).fetchall()
        return _serialize_job(row, events)

    @app.post("/imports/jobs", status_code=202)
    async def create_job(request: Request, response: Response):
        sess = auth.require_operator(request, check_csrf=True)
        storage.cleanup_stale_tmp()
        idem_key = request.headers.get("idempotency-key", "").strip() or None
        ctype = request.headers.get("content-type", "")

        if idem_key:
            with _conn() as conn:
                existing = conn.execute(
                    f"select {_JOB_COLS} from imports.jobs where idempotency_key = %s",
                    (idem_key,),
                ).fetchone()
                if existing:
                    response.status_code = 200
                    return _serialize_job(existing)

        tmp_path = None
        is_copy = False
        if "multipart/form-data" in ctype:
            form = await request.form()
            up = form.get("file")
            if up is None or not hasattr(up, "read"):
                raise HTTPException(
                    status_code=400,
                    detail={"code": "missing_file", "message": "Berkas ZIP wajib diunggah."},
                )
            raw_year = form.get("year")
            inferred = storage.infer_year_from_filename(getattr(up, "filename", "") or "")
            year = int(raw_year) if raw_year and str(raw_year).isdigit() else inferred
            if year is None or not (2012 <= year <= 2024):
                raise HTTPException(
                    status_code=400,
                    detail={"code": "invalid_year", "message": "Tahun harus di antara 2012–2024."},
                )
            fname = catalog.archive_name(year)
            tmp_path, sha256, md5, size = await storage.stream_upload_to_tmp(up)
            source_kind = "upload"
            cat_md5 = catalog._read_catalog_file().get(fname, {}).get("md5")
            try:
                storage.validate_zip_file(tmp_path, year, expected_md5=cat_md5)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise
        else:
            try:
                body = await request.json()
            except Exception as exc:
                raise HTTPException(
                    status_code=400,
                    detail={"code": "invalid_body", "message": "Format permintaan tidak valid."},
                ) from exc
            aid = str(body.get("archive_id") or "").strip()
            resolved = catalog.resolve_local_archive(aid)
            if not resolved:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "code": "archive_not_found",
                        "message": "Arsip lokal yang diminta tidak tersedia.",
                    },
                )
            year, fname, local_path, cat_md5 = resolved
            storage.validate_zip_file(local_path, year, expected_md5=cat_md5)
            sha256, md5, size = storage.hash_file(local_path)
            tmp_path = local_path
            is_copy = True
            source_kind = "local_catalog"

        job_id = uuid.uuid4().hex[:12]
        with _conn() as conn:
            gold_ver, active_years, active_md5s = _active_gold(conn)
            dup = conn.execute(
                f"select {_JOB_COLS} from imports.jobs "
                "where sha256 = %s and state in ('queued', 'running', 'retrying') limit 1",
                (sha256,),
            ).fetchone()
            if dup:
                if not is_copy and tmp_path:
                    tmp_path.unlink(missing_ok=True)
                response.status_code = 200
                return _serialize_job(dup)

            if year in active_years:
                if not is_copy and tmp_path:
                    tmp_path.unlink(missing_ok=True)
                if active_md5s.get(year) == md5:
                    response.status_code = 200
                    return {
                        "status": "already_available",
                        "year": year,
                        "message": f"Data tahun {year} sudah tersedia dan identik.",
                    }
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "year_conflict",
                        "message": (
                            f"Tahun {year} sudah aktif dengan berkas berbeda; "
                            "koreksi tahun aktif belum didukung."
                        ),
                    },
                )

            if active_years:
                expected_next = max(active_years) + 1
                if year > expected_next:
                    if not is_copy and tmp_path:
                        tmp_path.unlink(missing_ok=True)
                    missing = list(range(expected_next, year))
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "missing_prior_years",
                            "message": f"Lengkapi tahun sebelumnya terlebih dahulu: {missing}.",
                        },
                    )

            inbox_path = storage.promote_to_inbox(tmp_path, job_id, fname, copy=is_copy)
            conn.execute(
                "insert into imports.jobs "
                "(job_id, year, source_kind, archive_name, sha256, md5, size_bytes, "
                "idempotency_key, operator_name, stage, state, source_gold_version, "
                "workspace_path) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,'antrean','queued',%s,%s)",
                (
                    job_id,
                    year,
                    source_kind,
                    fname,
                    sha256,
                    md5,
                    size,
                    idem_key,
                    sess["operator_name"],
                    gold_ver,
                    str(inbox_path),
                ),
            )
            _record_event(
                conn,
                job_id,
                "antrean",
                "queued",
                completed_steps=0,
                total_steps=7,
                message=f"Berkas {year} diterima, menunggu giliran",
                detail={"sha256": sha256, "source_kind": source_kind},
            )
            row = conn.execute(
                f"select {_JOB_COLS} from imports.jobs where job_id = %s",
                (job_id,),
            ).fetchone()
            conn.commit()
        return _serialize_job(row)

    @app.post("/imports/jobs/{job_id}/retry")
    def retry_job(job_id: str, request: Request):
        auth.require_operator(request, check_csrf=True)
        with _conn() as conn:
            row = conn.execute(
                "select state from imports.jobs where job_id = %s for update", (job_id,)
            ).fetchone()
            if not row:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "not_found", "message": "Job tidak ditemukan."},
                )
            if row[0] != "failed":
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "not_retryable",
                        "message": "Hanya job berstatus gagal yang dapat diulang.",
                    },
                )
            conn.execute(
                "update imports.jobs set state = 'queued', stage = 'antrean', "
                "error_code = null, error_message = null, finished_at = null, updated_at = now() "
                "where job_id = %s",
                (job_id,),
            )
            _record_event(
                conn,
                job_id,
                "antrean",
                "queued",
                message="Job dijadwalkan ulang oleh operator",
            )
            out = conn.execute(
                f"select {_JOB_COLS} from imports.jobs where job_id = %s", (job_id,)
            ).fetchone()
            conn.commit()
        return _serialize_job(out)

    @app.post("/imports/jobs/{job_id}/retry-ml")
    def retry_ml(job_id: str, request: Request):
        auth.require_operator(request, check_csrf=True)
        with _conn() as conn:
            gold_ver, active_years, _ = _active_gold(conn)
            if not gold_ver:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "no_gold", "message": "Belum ada data gold aktif."},
                )
            split, reason = compute_ml_split(sorted(active_years))
            if not split:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "ml_deferred", "message": reason},
                )
            ml_run_id = f"ml_{job_id}_g{gold_ver}_{uuid.uuid4().hex[:4]}"
            try:
                dispatcher._client.trigger_dag(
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
                        "source_gold_version": gold_ver,
                    },
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "code": "airflow_unreachable",
                        "message": f"Gagal memicu pelatihan ML: {exc}",
                    },
                ) from exc
            conn.execute(
                "update imports.jobs set ml_dag_run_id = %s, output_ml_version = null, "
                "updated_at = now() where job_id = %s",
                (ml_run_id, job_id),
            )
            _record_event(
                conn,
                job_id,
                "prediksi",
                "queued",
                message=f"Pelatihan ulang ML dijadwalkan untuk gold #{gold_ver}",
                detail={"ml_dag_run_id": ml_run_id, "split": split},
                ml_only=True,
            )
            conn.commit()
        return {
            "status": "queued",
            "ml_dag_run_id": ml_run_id,
            "gold_version": gold_ver,
            "split": split,
        }

    return app


app = create_app()
