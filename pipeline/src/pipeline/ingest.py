import json
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from . import zenodo
from .shared.config import get_settings
from .shared.schema import COLUMN_NAMES

SCHEMA_FILE = "fleet-monthly-v3.schema.json"


def zip_name(year: int) -> str:
    return f"fleet-monthly-csvs-10-v3-{year}.zip"


def manifest_path() -> Path:
    return get_settings().raw_dir / "manifest.json"


def read_manifest() -> dict:
    p = manifest_path()
    return json.loads(p.read_text()) if p.exists() else {"years": {}}


def _write_manifest(m: dict) -> None:
    p = manifest_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=2, sort_keys=True))
    tmp.replace(p)


def silver_md5(year: int) -> str | None:
    q = get_settings().silver_dir / "_quality" / f"{year}.json"
    if not q.exists():
        return None
    return json.loads(q.read_text()).get("source_md5")


def check_schema(info: dict) -> None:
    """bandingkan nama kolom pada skema json zenodo dengan skema acuan."""
    d = get_settings().download_dir
    path = zenodo.download(SCHEMA_FILE, info, d)
    names = [c["name"] for c in json.loads(path.read_text())]
    if names != COLUMN_NAMES:
        raise RuntimeError(f"skema zenodo berubah: {names} != {COLUMN_NAMES}")


def _check_headers(csv_dir: Path) -> None:
    expected = ",".join(COLUMN_NAMES)
    for f in sorted(csv_dir.glob("*.csv")):
        with f.open() as fh:
            header = fh.readline().strip()
        if header != expected:
            raise RuntimeError(f"{f.name}: header {header!r} tidak cocok dengan skema")


def ingest(year: int, force: bool = False) -> dict:
    s = get_settings()
    record = zenodo.get_record()
    files = zenodo.file_index(record)
    name = zip_name(year)
    if name not in files:
        raise RuntimeError(f"{name} tidak ada pada record {s.zenodo_record_id}")
    info = files[name]
    raw = s.raw_dir / str(year)
    m = read_manifest()
    entry = m["years"].get(str(year))

    if not force and silver_md5(year) == info["md5"]:
        return {"year": year, "status": "skipped_silver_ready"}
    if not force and entry and entry["md5"] == info["md5"] and len(list(raw.glob("*.csv"))) == 12:
        return {"year": year, "status": "skipped_raw_ready"}

    check_schema(files[SCHEMA_FILE])
    zpath = zenodo.download(name, info, s.download_dir)
    with zipfile.ZipFile(zpath) as zf:
        bad = zf.testzip()
        if bad:
            zpath.unlink()
            raise RuntimeError(f"{name}: berkas korup ({bad})")
        csvs = [n for n in zf.namelist() if n.endswith(".csv")]
        if len(csvs) != 12:
            raise RuntimeError(f"{name}: {len(csvs)} CSV, diharapkan 12")
        if raw.exists():
            shutil.rmtree(raw)
        raw.mkdir(parents=True)
        for n in csvs:
            with zf.open(n) as src, (raw / Path(n).name).open("wb") as dst:
                shutil.copyfileobj(src, dst)
    _check_headers(raw)

    m["record"] = {"id": s.zenodo_record_id, "version": zenodo.record_version(record)}
    m["years"][str(year)] = {
        "file": name,
        "md5": info["md5"],
        "size": info["size"],
        "csv_count": len(csvs),
        "extracted_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    _write_manifest(m)
    if not s.keep_zip:
        zpath.unlink(missing_ok=True)
    return {"year": year, "status": "ingested", "md5": info["md5"], "csv_count": len(csvs)}


def cleanup_raw(year: int) -> dict:
    raw = get_settings().raw_dir / str(year)
    if raw.exists():
        shutil.rmtree(raw)
        return {"year": year, "status": "removed"}
    return {"year": year, "status": "absent"}
