import json
import resource
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from .config import get_settings


def peak_rss_mb() -> float:
    # linux ru_maxrss dilaporkan dalam KiB
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)


def _record(run_id: str, stage: str, entry: dict) -> None:
    d = get_settings().data_dir / "_runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    path = d / "timings.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    data[stage] = entry
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    tmp.replace(path)


def read_timings(run_id: str) -> dict:
    path = get_settings().data_dir / "_runs" / run_id / "timings.json"
    return json.loads(path.read_text()) if path.exists() else {}


@contextmanager
def track_stage(run_id: str, stage: str) -> Iterator[dict]:
    started = datetime.now(UTC).isoformat(timespec="seconds")
    t0 = time.perf_counter()
    info: dict = {"started_at": started}
    try:
        yield info
        info["status"] = "ok"
    except Exception as exc:
        info["status"] = "failed"
        info["error"] = str(exc)
        raise
    finally:
        info["duration_sec"] = round(time.perf_counter() - t0, 3)
        info["peak_rss_mb"] = peak_rss_mb()
        info["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        _record(run_id, stage, info)
