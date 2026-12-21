import hashlib
import json
import re
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from . import zenodo
from .events import emit_event
from .shared.config import get_settings
from .shared.schema import COLUMN_NAMES

SCHEMA_FILE = "fleet-monthly-v3.schema.json"
MAX_EXTRACT_BYTES = 1_610_612_736  # 1.5 GiB
_MONTH_RE = re.compile(r"fleet-monthly-csvs-10-v3-(\d{4})-(\d{2})-01\.csv$")


def zip_name(year: int) -> str:
    return f"fleet-monthly-csvs-10-v3-{year}.zip"


def manifest_path() -> Path:
    return get_settings().raw_dir / "manifest.json"


def catalog_path() -> Path:
    return get_settings().download_dir / "catalog.json"


def read_manifest() -> dict:
    p = manifest_path()
    return json.loads(p.read_text()) if p.exists() else {"years": {}}


def _write_manifest(m: dict) -> None:
    p = manifest_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=2, sort_keys=True))
    tmp.replace(p)


def read_local_catalog() -> dict:
    p = catalog_path()
    return json.loads(p.read_text()) if p.exists() else {"files": {}}


def write_local_catalog(record: dict) -> dict:
    files = zenodo.file_index(record)
    cat = {
        "record": {"id": get_settings().zenodo_record_id, "version": zenodo.record_version(record)},
        "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "files": {k: {"size": v["size"], "md5": v["md5"]} for k, v in files.items()},
    }
    p = catalog_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cat, indent=2, sort_keys=True))
    tmp.replace(p)
    return cat


def silver_md5(year: int, silver_dir: Path | None = None) -> str | None:
    q = (silver_dir or get_settings().silver_dir) / "_quality" / f"{year}.json"
    if not q.exists():
        return None
    return json.loads(q.read_text()).get("source_md5")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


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


def validate_zip_archive(
    zpath: Path,
    year: int,
    *,
    expected_md5: str | None = None,
    max_extract_bytes: int = MAX_EXTRACT_BYTES,
) -> tuple[list[str], str]:
    """validasi CRC, batas ukuran, path aman, dan 12 CSV bulanan unik."""
    actual_md5 = zenodo.md5_of(zpath)
    if expected_md5 and actual_md5 != expected_md5:
        raise RuntimeError(
            f"{zpath.name}: md5 tidak cocok ({actual_md5} != {expected_md5})"
        )
    with zipfile.ZipFile(zpath) as zf:
        bad = zf.testzip()
        if bad:
            raise RuntimeError(f"{zpath.name}: berkas korup ({bad})")
        total_size = 0
        csvs: list[str] = []
        months_seen: set[int] = set()
        for info in zf.infolist():
            name = info.filename
            if name.startswith("/") or ".." in Path(name).parts or "\\" in name:
                raise RuntimeError(f"{zpath.name}: path tidak aman ({name})")
            if info.is_dir():
                continue
            total_size += info.file_size
            if total_size > max_extract_bytes:
                raise RuntimeError(f"{zpath.name}: ukuran ekstraksi melebihi batas")
            if name.endswith(".csv"):
                base = Path(name).name
                m = _MONTH_RE.match(base)
                if m:
                    fy, fm = int(m.group(1)), int(m.group(2))
                    if fy != year:
                        raise RuntimeError(f"{base}: tahun tidak cocok dengan {year}")
                    months_seen.add(fm)
                csvs.append(name)
        if len(csvs) != 12:
            raise RuntimeError(f"{zpath.name}: {len(csvs)} CSV, diharapkan 12")
        if months_seen and months_seen != set(range(1, 13)):
            missing = sorted(set(range(1, 13)) - months_seen)
            raise RuntimeError(f"{zpath.name}: bulan tidak lengkap, hilang {missing}")
        expected_hdr = ",".join(COLUMN_NAMES)
        for n in csvs:
            with zf.open(n) as src:
                header = src.readline().decode("utf-8", errors="replace").strip()
                if header != expected_hdr:
                    raise RuntimeError(f"{n}: header {header!r} tidak cocok dengan skema")
                first = src.readline().decode("utf-8", errors="replace").strip()
                if first:
                    parts = first.split(",")
                    if len(parts) > 1 and parts[1].isdigit() and int(parts[1]) != year:
                        raise RuntimeError(f"{n}: isi tahun {parts[1]} != {year}")
    return csvs, actual_md5


def _extract_csvs(zpath: Path, csvs: list[str], raw: Path) -> None:
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as zf:
        for n in csvs:
            base = Path(n).name
            with zf.open(n) as src, (raw / base).open("wb") as dst:
                shutil.copyfileobj(src, dst)


def ingest(
    year: int,
    force: bool = False,
    *,
    source: str = "zenodo",
    job_id: str | None = None,
    workspace_dir: Path | None = None,
) -> dict:
    s = get_settings()
    name = zip_name(year)

    if source == "upload":
        if not job_id:
            raise ValueError("job_id wajib saat source='upload'")
        emit_event(
            job_id,
            "pemeriksaan",
            "running",
            year=year,
            completed_steps=1,
            total_steps=7,
            message=f"Memeriksa arsip dan kelengkapan bulan {year}",
        )
        zpath = s.inbox_dir / job_id / name
        if not zpath.exists():
            # jangan pernah diam-diam mengganti unggahan gagal dengan unduhan zenodo
            raise FileNotFoundError(f"arsip unggahan tidak ditemukan: {zpath}")
        cat = read_local_catalog()
        expected = cat.get("files", {}).get(name, {}).get("md5")
        csvs, md5_val = validate_zip_archive(zpath, year, expected_md5=expected)
        raw = (
            (workspace_dir / "raw" / str(year))
            if workspace_dir
            else (s.raw_dir / str(year))
        )
        _extract_csvs(zpath, csvs, raw)
        _check_headers(raw)
        ws_meta = {
            "year": year,
            "file": name,
            "md5": md5_val,
            "sha256": sha256_of(zpath),
            "size": zpath.stat().st_size,
            "csv_count": len(csvs),
            "source": "upload",
            "source_version": cat.get("record", {}).get("version"),
            "extracted_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        if workspace_dir:
            (workspace_dir / f"ingest_{year}.json").write_text(json.dumps(ws_meta, indent=2))
        else:
            m = read_manifest()
            m["years"][str(year)] = ws_meta
            _write_manifest(m)
        return {"year": year, "status": "ingested", "md5": md5_val, "csv_count": len(csvs)}

    record = zenodo.get_record()
    write_local_catalog(record)
    files = zenodo.file_index(record)
    if name not in files:
        raise RuntimeError(f"{name} tidak ada pada record {s.zenodo_record_id}")
    info = files[name]
    raw = (workspace_dir / "raw" / str(year)) if workspace_dir else (s.raw_dir / str(year))
    m = read_manifest()
    entry = m["years"].get(str(year))

    if not force and not workspace_dir and silver_md5(year) == info["md5"]:
        return {"year": year, "status": "skipped_silver_ready", "md5": info["md5"]}
    if not force and entry and entry["md5"] == info["md5"] and len(list(raw.glob("*.csv"))) == 12:
        return {"year": year, "status": "skipped_raw_ready", "md5": info["md5"]}

    check_schema(files[SCHEMA_FILE])
    zpath = zenodo.download(name, info, s.download_dir)
    try:
        csvs, md5_val = validate_zip_archive(zpath, year, expected_md5=info["md5"])
    except RuntimeError:
        zpath.unlink(missing_ok=True)
        raise
    _extract_csvs(zpath, csvs, raw)
    _check_headers(raw)

    meta = {
        "file": name,
        "md5": md5_val,
        "size": info["size"],
        "csv_count": len(csvs),
        "extracted_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    if workspace_dir:
        meta["source_version"] = zenodo.record_version(record)
        (workspace_dir / f"ingest_{year}.json").write_text(json.dumps(meta, indent=2))
    else:
        m["record"] = {"id": s.zenodo_record_id, "version": zenodo.record_version(record)}
        m["years"][str(year)] = meta
        _write_manifest(m)
    if not s.keep_zip:
        zpath.unlink(missing_ok=True)
    return {"year": year, "status": "ingested", "md5": md5_val, "csv_count": len(csvs)}


def cleanup_raw(year: int, *, workspace_dir: Path | None = None) -> dict:
    s = get_settings()
    raw = (workspace_dir / "raw" / str(year)) if workspace_dir else (s.raw_dir / str(year))
    if raw.exists():
        shutil.rmtree(raw)
        return {"year": year, "status": "removed"}
    return {"year": year, "status": "absent"}
