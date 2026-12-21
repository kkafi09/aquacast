import hashlib
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile

from .config import get_importer_settings

# salinan konstanta kolom agar importer tidak perlu mengimpor pyspark
COLUMN_NAMES = [
    "date",
    "year",
    "month",
    "cell_ll_lat",
    "cell_ll_lon",
    "flag",
    "geartype",
    "hours",
    "fishing_hours",
    "mmsi_present",
]
_MONTH_RE = re.compile(r"fleet-monthly-csvs-10-v3-(\d{4})-(\d{2})-01\.csv$")
_ZIP_YEAR_RE = re.compile(r"fleet-monthly-csvs-10-v3-(\d{4})\.zip$")
CHUNK = 1 << 20


def cleanup_stale_tmp() -> int:
    s = get_importer_settings()
    if not s.tmp_dir.exists():
        return 0
    removed = 0
    cutoff = time.time() - s.temp_ttl_seconds
    for p in s.tmp_dir.glob("*.part"):
        try:
            if p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)
                removed += 1
        except OSError:
            pass
    return removed


def hash_file(path: Path) -> tuple[str, str, int]:
    sha = hashlib.sha256()
    md5 = hashlib.md5()
    size = 0
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            sha.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return sha.hexdigest(), md5.hexdigest(), size


def infer_year_from_filename(filename: str) -> int | None:
    m = _ZIP_YEAR_RE.match(Path(filename).name)
    if not m:
        return None
    y = int(m.group(1))
    return y if 2012 <= y <= 2024 else None


def validate_zip_file(zpath: Path, year: int, expected_md5: str | None = None) -> None:
    s = get_importer_settings()
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_zip", "message": "Berkas bukan arsip ZIP yang valid."},
        ) from exc
    with zf:
        bad = zf.testzip()
        if bad:
            raise HTTPException(
                status_code=400,
                detail={"code": "corrupt_zip", "message": f"Berkas ZIP korup pada {bad}."},
            )
        total = 0
        csvs: list[str] = []
        months: set[int] = set()
        expected_hdr = ",".join(COLUMN_NAMES)
        for info in zf.infolist():
            name = info.filename
            if name.startswith("/") or ".." in Path(name).parts or "\\" in name:
                raise HTTPException(
                    status_code=400,
                    detail={"code": "unsafe_zip", "message": "Arsip memuat path tidak aman."},
                )
            if info.is_dir():
                continue
            total += info.file_size
            if total > s.max_extract_bytes:
                raise HTTPException(
                    status_code=413,
                    detail={
                        "code": "extract_too_large",
                        "message": "Ukuran ekstrak terlalu besar.",
                    },
                )
            if name.endswith(".csv"):
                base = Path(name).name
                m = _MONTH_RE.match(base)
                if m:
                    fy, fm = int(m.group(1)), int(m.group(2))
                    if fy != year:
                        raise HTTPException(
                            status_code=400,
                            detail={
                                "code": "year_mismatch",
                                "message": f"Arsip memuat tahun {fy}, bukan {year}.",
                            },
                        )
                    months.add(fm)
                csvs.append(name)
        if len(csvs) != 12:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "incomplete_archive",
                    "message": f"Arsip berisi {len(csvs)} CSV; diperlukan tepat 12 CSV bulanan.",
                },
            )
        if months and months != set(range(1, 13)):
            missing = sorted(set(range(1, 13)) - months)
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "missing_months",
                    "message": f"Bulan hilang pada arsip: {missing}.",
                },
            )
        for n in csvs:
            with zf.open(n) as src:
                hdr = src.readline().decode("utf-8", errors="replace").strip()
                if hdr != expected_hdr:
                    raise HTTPException(
                        status_code=400,
                        detail={
                            "code": "schema_mismatch",
                            "message": f"Header CSV tidak cocok pada {Path(n).name}.",
                        },
                    )
    if expected_md5:
        _, actual_md5, _ = hash_file(zpath)
        if actual_md5 != expected_md5:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "checksum_mismatch",
                    "message": f"Checksum MD5 tidak cocok dengan katalog resmi {year}.",
                },
            )


async def stream_upload_to_tmp(file: UploadFile) -> tuple[Path, str, str, int]:
    s = get_importer_settings()
    s.tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = s.tmp_dir / f"{uuid.uuid4().hex}.part"
    sha = hashlib.sha256()
    md5 = hashlib.md5()
    size = 0
    try:
        with tmp_path.open("wb") as dst:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > s.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail={
                            "code": "file_too_large",
                            "message": "Ukuran berkas melebihi batas unggahan (250 MiB).",
                        },
                    )
                sha.update(chunk)
                md5.update(chunk)
                dst.write(chunk)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    if size == 0:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail={"code": "empty_file", "message": "Berkas unggahan kosong."},
        )
    return tmp_path, sha.hexdigest(), md5.hexdigest(), size


def promote_to_inbox(src: Path, job_id: str, archive_name: str, *, copy: bool = False) -> Path:
    s = get_importer_settings()
    dest_dir = s.inbox_dir / job_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / archive_name
    if copy:
        tmp = dest_dir / f".{archive_name}.part"
        shutil.copy2(src, tmp)
        tmp.replace(dest)
    else:
        src.replace(dest)
    return dest
