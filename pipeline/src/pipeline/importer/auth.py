import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import psycopg
from fastapi import HTTPException, Request, Response

from .config import get_importer_settings

COOKIE_NAME = "aquacast_op"
CSRF_HEADER = "x-csrf-token"
_FAIL_LOCK = threading.Lock()
_FAILS: dict[str, deque[float]] = defaultdict(deque)
_MAX_FAILS = 5
_WINDOW_SEC = 300.0


def _conn():
    return psycopg.connect(get_importer_settings().import_database_url, autocommit=False)


def _hash_token(raw: str) -> str:
    secret = get_importer_settings().operator_session_secret.encode()
    return hmac.new(secret, raw.encode(), hashlib.sha256).hexdigest()


def verify_password(password: str) -> bool:
    s = get_importer_settings()
    if s.operator_password_hash:
        parts = s.operator_password_hash.split("$")
        if len(parts) == 3 and parts[0] == "scrypt":
            salt = bytes.fromhex(parts[1])
            expected = bytes.fromhex(parts[2])
            derived = hashlib.scrypt(
                password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=len(expected)
            )
            return hmac.compare_digest(derived, expected)
        return False
    if s.operator_password:
        return hmac.compare_digest(password.encode(), s.operator_password.encode())
    return False


def _client_key(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "unknown")


def _check_rate_limit(key: str) -> None:
    now = time.monotonic()
    with _FAIL_LOCK:
        dq = _FAILS[key]
        while dq and now - dq[0] > _WINDOW_SEC:
            dq.popleft()
        if len(dq) >= _MAX_FAILS:
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "rate_limited",
                    "message": "Terlalu banyak percobaan login gagal. Coba lagi nanti.",
                },
            )


def _record_fail(key: str) -> None:
    with _FAIL_LOCK:
        _FAILS[key].append(time.monotonic())


def _clear_fails(key: str) -> None:
    with _FAIL_LOCK:
        _FAILS.pop(key, None)


def require_enabled() -> None:
    if not get_importer_settings().auth_configured:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "imports_disabled",
                "message": "Autentikasi operator belum dikonfigurasi di server lokal.",
            },
        )


def login(request: Request, response: Response, username: str, password: str) -> dict:
    require_enabled()
    key = _client_key(request)
    _check_rate_limit(key)
    s = get_importer_settings()
    user_ok = hmac.compare_digest(username.encode(), s.operator_username.encode())
    pass_ok = verify_password(password)
    if not (user_ok and pass_ok):
        _record_fail(key)
        raise HTTPException(
            status_code=401,
            detail={"code": "invalid_credentials", "message": "Nama operator atau sandi salah."},
        )
    _clear_fails(key)

    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    expires_at = datetime.now(UTC) + timedelta(hours=s.operator_session_ttl_hours)
    with _conn() as conn:
        conn.execute(
            "delete from imports.operator_sessions where expires_at < now()"
        )
        conn.execute(
            "insert into imports.operator_sessions "
            "(token_hash, operator_name, csrf_token, expires_at) "
            "values (%s, %s, %s, %s)",
            (_hash_token(raw_token), s.operator_username, csrf_token, expires_at),
        )
        conn.commit()
    response.set_cookie(
        key=COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=s.operator_cookie_secure,
        path="/imports",
        max_age=s.operator_session_ttl_hours * 3600,
    )
    return {
        "authenticated": True,
        "operator_name": s.operator_username,
        "csrf_token": csrf_token,
        "expires_at": expires_at.isoformat(),
    }


def get_session(request: Request) -> dict | None:
    if not get_importer_settings().auth_configured:
        return None
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        return None
    th = _hash_token(raw)
    with _conn() as conn:
        row = conn.execute(
            "select operator_name, csrf_token, expires_at from imports.operator_sessions "
            "where token_hash = %s and expires_at > now()",
            (th,),
        ).fetchone()
    if not row:
        return None
    return {
        "token_hash": th,
        "operator_name": row[0],
        "csrf_token": row[1],
        "expires_at": row[2].isoformat(),
    }


def require_operator(request: Request, *, check_csrf: bool = False) -> dict:
    require_enabled()
    sess = get_session(request)
    if not sess:
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthorized", "message": "Silakan masuk sebagai operator."},
        )
    if check_csrf:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent.encode(), sess["csrf_token"].encode()):
            raise HTTPException(
                status_code=403,
                detail={"code": "csrf_invalid", "message": "Token CSRF tidak valid."},
            )
    return sess


def logout(request: Request, response: Response) -> dict:
    raw = request.cookies.get(COOKIE_NAME)
    if raw and get_importer_settings().auth_configured:
        with _conn() as conn:
            conn.execute(
                "delete from imports.operator_sessions where token_hash = %s",
                (_hash_token(raw),),
            )
            conn.commit()
    response.delete_cookie(COOKIE_NAME, path="/imports")
    return {"authenticated": False}
