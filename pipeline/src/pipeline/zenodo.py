import hashlib
import time
from pathlib import Path

import requests

from .shared.config import get_settings

CHUNK = 1 << 20


def get_record() -> dict:
    s = get_settings()
    r = _get(f"{s.zenodo_api}/records/{s.zenodo_record_id}", stream=False)
    return r.json()


def file_index(record: dict) -> dict[str, dict]:
    """nama berkas -> {size, md5, url}"""
    s = get_settings()
    out = {}
    for f in record.get("files", []):
        key = f["key"]
        out[key] = {
            "size": f["size"],
            "md5": f["checksum"].split(":", 1)[-1],
            "url": f"{s.zenodo_api}/records/{s.zenodo_record_id}/files/{key}/content",
        }
    return out


def record_version(record: dict) -> str:
    md = record.get("metadata", {})
    return str(md.get("version") or record.get("id"))


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def _get(url: str, *, stream: bool = True, headers: dict | None = None, tries: int = 6):
    delay = 5.0
    for attempt in range(tries):
        try:
            r = requests.get(url, stream=stream, headers=headers, timeout=60)
            if r.status_code in (429, 500, 502, 503, 504):
                wait = float(r.headers.get("Retry-After", delay))
                time.sleep(min(wait, 120))
                delay = min(delay * 2, 120)
                continue
            if r.status_code not in (200, 206):
                r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == tries - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 120)
    raise RuntimeError(f"gagal mengunduh {url} setelah {tries} percobaan")


def download(name: str, info: dict, dest_dir: Path) -> Path:
    """unduh resumable ke dest_dir/name; kembalikan path setelah ukuran dan md5 cocok."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    final = dest_dir / name
    if final.exists() and final.stat().st_size == info["size"] and md5_of(final) == info["md5"]:
        return final
    part = dest_dir / f"{name}.part"
    for _ in range(3):
        have = part.stat().st_size if part.exists() else 0
        if have > info["size"]:
            part.unlink()
            have = 0
        if have < info["size"]:
            headers = {"Range": f"bytes={have}-"} if have else None
            r = _get(info["url"], headers=headers)
            mode = "ab" if (have and r.status_code == 206) else "wb"
            with part.open(mode) as fh:
                for chunk in r.iter_content(CHUNK):
                    fh.write(chunk)
        if part.stat().st_size == info["size"] and md5_of(part) == info["md5"]:
            part.rename(final)
            return final
        part.unlink(missing_ok=True)
    raise RuntimeError(f"{name}: ukuran atau md5 tidak cocok setelah 3 percobaan")
