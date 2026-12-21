import threading
import time
from datetime import UTC, datetime

import httpx

from .config import get_importer_settings


class AirflowClient:
    """klien tipis Airflow 3 REST API v2 dengan pertukaran token JWT."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._token: str | None = None
        self._token_at: float = 0.0

    def _base(self) -> str:
        return get_importer_settings().airflow_url.rstrip("/")

    def _get_token(self, *, force: bool = False) -> str:
        s = get_importer_settings()
        with self._lock:
            if not force and self._token and (time.monotonic() - self._token_at < 600):
                return self._token
            payload = {"username": s.airflow_api_user, "password": s.airflow_api_password}
            with httpx.Client(timeout=15.0) as client:
                r = client.post(f"{self._base()}/auth/token", json=payload)
                r.raise_for_status()
                tok = r.json().get("access_token")
                if not tok:
                    raise RuntimeError("respons /auth/token Airflow tidak memuat access_token")
                self._token = tok
                self._token_at = time.monotonic()
                return tok

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        tok = self._get_token()
        headers = {**kwargs.pop("headers", {}), "Authorization": f"Bearer {tok}"}
        with httpx.Client(timeout=20.0) as client:
            r = client.request(method, f"{self._base()}{path}", headers=headers, **kwargs)
            if r.status_code == 401:
                tok = self._get_token(force=True)
                headers["Authorization"] = f"Bearer {tok}"
                r = client.request(method, f"{self._base()}{path}", headers=headers, **kwargs)
            return r

    def trigger_dag(self, dag_id: str, dag_run_id: str, conf: dict) -> dict:
        body = {
            "dag_run_id": dag_run_id,
            "logical_date": datetime.now(UTC).isoformat(),
            "conf": conf,
        }
        r = self._request("POST", f"/api/v2/dags/{dag_id}/dagRuns", json=body)
        if r.status_code == 409:
            return self.get_dag_run(dag_id, dag_run_id)
        r.raise_for_status()
        return r.json()

    def get_dag_run(self, dag_id: str, dag_run_id: str) -> dict:
        r = self._request("GET", f"/api/v2/dags/{dag_id}/dagRuns/{dag_run_id}")
        r.raise_for_status()
        return r.json()

    def list_task_instances(self, dag_id: str, dag_run_id: str) -> list[dict]:
        r = self._request("GET", f"/api/v2/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances")
        if r.status_code != 200:
            return []
        return r.json().get("task_instances", [])
