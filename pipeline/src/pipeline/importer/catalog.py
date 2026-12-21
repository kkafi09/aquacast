import json
from pathlib import Path

from .config import get_importer_settings

YEARS = list(range(2012, 2025))


def archive_name(year: int) -> str:
    return f"fleet-monthly-csvs-10-v3-{year}.zip"


def archive_id(year: int) -> str:
    return f"gfw-v3-{year}"


def _read_catalog_file() -> dict:
    p = get_importer_settings().download_dir / "catalog.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text()).get("files", {})


def list_catalog(active_years: set[int], running_years: set[int]) -> list[dict]:
    s = get_importer_settings()
    cat = _read_catalog_file()
    items = []
    for y in YEARS:
        fname = archive_name(y)
        local_path = s.download_dir / fname
        exists = local_path.is_file()
        meta = cat.get(fname, {})
        size = local_path.stat().st_size if exists else meta.get("size")
        if y in active_years:
            status = "active"
        elif y in running_years:
            status = "processing"
        elif exists:
            status = "available"
        else:
            status = "missing"
        items.append(
            {
                "archive_id": archive_id(y),
                "year": y,
                "filename": fname,
                "size_bytes": int(size) if size is not None else None,
                "md5": meta.get("md5"),
                "available_local": exists,
                "status": status,
                "provisional": y >= 2024,
            }
        )
    return items


def resolve_local_archive(aid: str) -> tuple[int, str, Path, str | None] | None:
    s = get_importer_settings()
    for y in YEARS:
        if aid == archive_id(y):
            fname = archive_name(y)
            path = s.download_dir / fname
            if not path.is_file():
                return None
            cat = _read_catalog_file()
            return y, fname, path, cat.get(fname, {}).get("md5")
    return None
