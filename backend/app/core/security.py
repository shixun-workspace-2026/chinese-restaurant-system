from hashlib import pbkdf2_hmac, sha256
import hmac
import os
import secrets
from threading import Lock
from time import monotonic

from fastapi import HTTPException

from app.db import one, transaction


def fail(status, code, message, **data):
    raise HTTPException(status, {"code": code, "message": message, **data})


def digest(token):
    return sha256(token.encode()).digest()


def hash_password(password, salt=None):
    salt_bytes = bytes.fromhex(salt) if salt else secrets.token_bytes(16)
    derived = pbkdf2_hmac("sha256", password.encode(), salt_bytes, 600_000)
    return salt_bytes.hex() + "$" + derived.hex()


def matches(password, password_hash):
    try:
        return hmac.compare_digest(password_hash, hash_password(password, password_hash.split("$", 1)[0]))
    except (ValueError, TypeError):
        return False


def sign_entry(purpose, value):
    key = os.environ.get("APP_SECRET", "")
    if len(key) < 24:
        fail(503, "APP_SECRET_REQUIRED", "请在后端配置 APP_SECRET")
    return hmac.digest(key.encode(), f"{purpose}:{value}".encode(), "sha256").hex()


def verify_account(header, role=None):
    token = (header or "").removeprefix("Bearer ")
    with transaction() as db:
        account = one(db, """SELECT a.id,a.username,a.role FROM account_token t
            JOIN app_account a ON a.id=t.account_id
            WHERE t.token_digest=%s AND t.expires_at>CURRENT_TIMESTAMP AND a.is_active""", (digest(token),))
    if not account:
        fail(401, "LOGIN_REQUIRED", "请先登录")
    if role and account["role"] != role:
        fail(403, "FORBIDDEN", "当前角色没有权限执行此操作")
    return account


def verify_guest(header, include_identity=False):
    token = (header or "").removeprefix("Bearer ")
    with transaction() as db:
        guest = one(db, """SELECT s.id,g.id AS guest_id FROM session_guest g JOIN meal_session s ON s.id=g.session_id
            WHERE g.token_digest=%s AND g.revoked_at IS NULL
              AND g.expires_at>CURRENT_TIMESTAMP AND s.closed_at IS NULL""", (digest(token),))
    if not guest:
        fail(401, "VISIT_REQUIRED", "本餐凭证失效，请重新加入餐桌")
    return guest if include_identity else guest["id"]


attempt_lock = Lock()
attempts = {}


def limit_join(key):
    with attempt_lock:
        now = monotonic()
        if len(attempts) > 2048:
            for old_key, (start, _) in list(attempts.items()):
                if now - start > 300:
                    del attempts[old_key]
        start, count = attempts.get(key, (now, 0))
        if now - start > 300:
            start, count = now, 0
        if count >= 12:
            fail(429, "JOIN_RATE_LIMIT", "尝试次数过多，请稍后重试")
        attempts[key] = start, count + 1


def reset_join(key):
    with attempt_lock:
        attempts.pop(key, None)
