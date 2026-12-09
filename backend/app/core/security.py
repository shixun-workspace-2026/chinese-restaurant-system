import base64
import hmac
import json
import os
import secrets
from hashlib import pbkdf2_hmac, sha256
from threading import Lock
from time import monotonic, time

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


def _app_secret():
    key = os.environ.get("APP_SECRET", "")
    if len(key) < 24:
        fail(503, "APP_SECRET_REQUIRED", "请在后端配置 APP_SECRET")
    return key


def sign_entry(purpose, value):
    return hmac.digest(_app_secret().encode(), f"{purpose}:{value}".encode(), "sha256").hex()


def derive_fernet_key():
    raw = sha256(f"fernet:{_app_secret()}".encode()).digest()
    return base64.urlsafe_b64encode(raw)


def _bearer_token(header):
    text = (header or "").strip()
    if text.lower().startswith("bearer "):
        return text[7:].strip()
    return text


STAFF_CLERK_ACCOUNTS = {"staff2"}
MANAGER_CAPABILITIES = (
    "floor",
    "open_table",
    "serve_item",
    "handle_service",
    "confirm_legacy_order",
    "cancel_or_abort_item",
    "close_visit",
    "manage_stock",
    "view_settlements",
    "manage_ai_config",
    "reset_demo",
)
CLERK_CAPABILITIES = (
    "floor",
    "open_table",
    "serve_item",
    "handle_service",
)


def staff_tier(account: dict) -> str:
    """Return 'CLERK' for restricted front-desk assistants or 'MANAGER' for supervisors."""
    if account.get("role") != "STAFF":
        return account.get("role") or ""
    return "CLERK" if account.get("username") in STAFF_CLERK_ACCOUNTS else "MANAGER"


def account_capabilities(account: dict) -> list[str]:
    """Return concrete UI/API capability codes matching the authenticated account scope."""
    role = account.get("role")
    if role == "STAFF":
        return list(CLERK_CAPABILITIES if staff_tier(account) == "CLERK" else MANAGER_CAPABILITIES)
    return [role] if role else []


def verify_account(header, role=None):
    token = _bearer_token(header)
    if not token:
        fail(401, "LOGIN_REQUIRED", "请先登录")
    with transaction() as db:
        account = one(db, """SELECT a.id,a.username,a.role FROM account_token t
            JOIN app_account a ON a.id=t.account_id
            WHERE t.token_digest=%s AND t.expires_at>CURRENT_TIMESTAMP AND a.is_active""", (digest(token),))
    if not account:
        fail(401, "LOGIN_REQUIRED", "请先登录")
    if role and account["role"] != role:
        fail(403, "FORBIDDEN", "当前角色没有权限执行此操作")
    if account["role"] == "STAFF":
        account["staff_tier"] = staff_tier(account)
        account["capabilities"] = account_capabilities(account)
    return account


def verify_staff_manager(header):
    """Require a supervisor-level STAFF account; assistant clerks receive 403."""
    account = verify_account(header, "STAFF")
    if staff_tier(account) != "MANAGER":
        fail(403, "STAFF_MANAGER_REQUIRED", "当前为前厅协作岗，仅前厅主管可执行此操作")
    return account


def verify_guest(header, include_identity=False):
    token = _bearer_token(header)
    if not token:
        fail(401, "VISIT_REQUIRED", "本餐凭证失效，请重新加入餐桌")
    with transaction() as db:
        guest = one(db, """SELECT s.id,g.id AS guest_id FROM session_guest g JOIN meal_session s ON s.id=g.session_id
            WHERE g.token_digest=%s AND g.revoked_at IS NULL
              AND g.expires_at>CURRENT_TIMESTAMP AND s.closed_at IS NULL""", (digest(token),))
    if not guest:
        fail(401, "VISIT_REQUIRED", "本餐凭证失效，请重新加入餐桌")
    return guest if include_identity else guest["id"]


_ticket_lock = Lock()
_used_tickets: dict[str, float] = {}


def issue_sse_ticket(kind: str, identity: dict, ttl_seconds: int = 45) -> str:
    payload = {
        "k": kind,
        "id": int(identity["id"]),
        "gid": int(identity["guest_id"]) if "guest_id" in identity else None,
        "exp": int(time()) + max(10, min(120, ttl_seconds)),
        "jti": secrets.token_hex(12),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    encoded = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
    sig = sign_entry("sse-ticket", encoded)[:32]
    return f"{encoded}.{sig}"


def verify_sse_access(expected_kind: str, ticket: str | None = None, authorization: str | None = None):
    if ticket:
        try:
            encoded, sig = ticket.split(".", 1)
            expected_sig = sign_entry("sse-ticket", encoded)[:32]
            if not hmac.compare_digest(sig, expected_sig):
                fail(401, "INVALID_SSE_TICKET", "实时通道票据无效")
            padded = encoded + "=" * (-len(encoded) % 4)
            data = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
            fail(401, "INVALID_SSE_TICKET", "实时通道票据格式错误")
        now = time()
        if data.get("k") != expected_kind or int(data.get("exp", 0)) < now:
            fail(401, "SSE_TICKET_EXPIRED", "实时通道票据已过期，请重新连接")
        jti = data.get("jti", "")
        with _ticket_lock:
            if len(_used_tickets) > 4096:
                for old_jti, exp in list(_used_tickets.items()):
                    if exp < now:
                        _used_tickets.pop(old_jti, None)
            if jti in _used_tickets:
                fail(401, "SSE_TICKET_REUSED", "实时通道票据已使用，请重新申请")
            _used_tickets[jti] = float(data["exp"])
        if expected_kind == "GUEST":
            with transaction() as db:
                active = one(db, "SELECT id FROM meal_session WHERE id=%s AND closed_at IS NULL", (data["id"],))
            if not active:
                fail(401, "VISIT_REQUIRED", "本餐凭证失效，请重新加入餐桌")
            return {"id": data["id"], "guest_id": data["gid"]}
        with transaction() as db:
            acct = one(db, "SELECT id,username,role FROM app_account WHERE id=%s AND role=%s AND is_active",
                       (data["id"], expected_kind))
        if not acct:
            fail(401, "LOGIN_REQUIRED", "请先登录")
        return acct
    if expected_kind == "GUEST":
        return verify_guest(authorization, include_identity=True)
    return verify_account(authorization, expected_kind)


attempt_lock = Lock()
attempts: dict[tuple, tuple[float, int]] = {}


def rate_limit(bucket: str, key, limit: int = 12, window_seconds: int = 300,
               code: str = "RATE_LIMITED", message: str = "尝试次数过多，请稍后重试"):
    full_key = (bucket, key)
    with attempt_lock:
        now = monotonic()
        if len(attempts) > 4096:
            for old_key, (start, _) in list(attempts.items()):
                if now - start > 900:
                    del attempts[old_key]
        start, count = attempts.get(full_key, (now, 0))
        if now - start > window_seconds:
            start, count = now, 0
        if count >= limit:
            fail(429, code, message)
        attempts[full_key] = (start, count + 1)


def reset_rate_limit(bucket: str, key):
    with attempt_lock:
        attempts.pop((bucket, key), None)


def limit_join(key):
    rate_limit("auth", key, limit=12, window_seconds=300, code="JOIN_RATE_LIMIT", message="尝试次数过多，请稍后重试")


def reset_join(key):
    reset_rate_limit("auth", key)
