import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from .shared.config import get_settings


def manifest_file() -> Path:
    return get_settings().gold_dir / "_manifest.json"


def year_checksum(year_dir: Path) -> str:
    """hash deterministik atas nama berkas dan ukuran/isi parquet untuk audit partisi."""
    h = hashlib.sha256()
    files = sorted(p for p in year_dir.rglob("*.parquet") if p.is_file())
    for p in files:
        rel = p.relative_to(year_dir).as_posix()
        st = p.stat()
        h.update(f"{rel}:{st.st_size}:".encode())
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def build_partition_entry(year: int, silver_root: Path | None = None) -> dict:
    root = silver_root or get_settings().silver_dir
    ydir = root / f"year={year}"
    if not ydir.exists():
        raise FileNotFoundError(f"partisi silver tidak ditemukan: {ydir}")
    months = sorted(
        int(p.name.split("=", 1)[1])
        for p in ydir.glob("month=*")
        if p.is_dir() and any(p.glob("*.parquet"))
    )
    qpath = root / "_quality" / f"{year}.json"
    q = json.loads(qpath.read_text()) if qpath.exists() else {}
    return {
        "year": year,
        "path": str(ydir.resolve()),
        "source_md5": q.get("source_md5"),
        "rows_raw": q.get("rows_raw"),
        "rows_silver": q.get("rows_silver"),
        "rows_rejected": q.get("rows_rejected"),
        "months": months,
        "missing_months": [m for m in range(1, 13) if m not in months],
        "checksum": year_checksum(ydir),
    }


def read_active_manifest() -> dict | None:
    p = manifest_file()
    if p.exists():
        return json.loads(p.read_text())
    return None


def bootstrap_manifest_from_silver(silver_root: Path | None = None) -> dict:
    root = silver_root or get_settings().silver_dir
    qdir = root / "_quality"
    years = sorted(int(p.stem) for p in qdir.glob("*.json")) if qdir.exists() else []
    if not years and root.exists():
        years = sorted(
            int(p.name.split("=", 1)[1])
            for p in root.glob("year=*")
            if p.is_dir() and p.name.split("=", 1)[1].isdigit()
        )
    partitions = [build_partition_entry(y, root) for y in years]
    return {
        "run_id": None,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "years": years,
        "partitions": partitions,
    }


def resolve_candidate_partitions(
    candidate_years: list[int] | None = None,
    candidate_silver_dir: Path | None = None,
    *,
    base_manifest: dict | None = None,
) -> list[dict]:
    """gabungkan partisi manifest aktif dengan partisi kandidat tanpa glob year=*."""
    active = base_manifest or read_active_manifest() or bootstrap_manifest_from_silver()
    by_year: dict[int, dict] = {int(p["year"]): p for p in active.get("partitions", [])}
    s_root = get_settings().silver_dir

    if candidate_years:
        for y in sorted({int(x) for x in candidate_years}):
            if candidate_silver_dir and (candidate_silver_dir / f"year={y}").exists():
                by_year[y] = build_partition_entry(y, candidate_silver_dir)
            elif (s_root / f"year={y}").exists():
                by_year[y] = build_partition_entry(y, s_root)
    elif not by_year:
        by_year = {
            int(p["year"]): p
            for p in bootstrap_manifest_from_silver(s_root).get("partitions", [])
        }
    return [by_year[y] for y in sorted(by_year)]


def make_manifest(run_id: str, partitions: list[dict], source_version: str | None = None) -> dict:
    return {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_version": source_version,
        "years": [int(p["year"]) for p in partitions],
        "partitions": partitions,
    }


def write_active_manifest(manifest: dict) -> Path:
    p = manifest_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    tmp.replace(p)
    return p


def write_run_manifest(run_id: str, manifest: dict) -> Path:
    d = get_settings().data_dir / "_runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    p = d / "manifest.json"
    p.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    return p


def read_run_manifest(run_id: str) -> dict | None:
    p = get_settings().data_dir / "_runs" / run_id / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else None
