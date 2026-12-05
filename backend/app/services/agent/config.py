import ipaddress
import json
import logging
import os
import socket
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from cryptography.fernet import Fernet, InvalidToken
from pymysql.err import MySQLError

from app.core.security import derive_fernet_key, fail
from app.db import one, transaction

from .llm_client import RejectRedirects
from .nlu_zh import encode

logger = logging.getLogger(__name__)
_model_lock = Lock()
_runtime_model: dict[str, str] | None = None
_db_loaded = False
_BLOCKED_LOOPBACK_PORTS = {3306, 13306, 13307, 6379, 5432, 27017}


def _encrypt_secret(secret: str) -> str:
    if not secret:
        return ""
    return Fernet(derive_fernet_key()).encrypt(secret.encode()).decode()


def _decrypt_secret(token: str | None) -> str:
    if not token:
        return ""
    try:
        return Fernet(derive_fernet_key()).decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return ""


def _ensure_config_table(db):
    db.execute(
        """CREATE TABLE IF NOT EXISTS app_runtime_config (
            config_key VARCHAR(64) PRIMARY KEY,
            value_json TEXT NOT NULL,
            encrypted_secret TEXT NULL,
            updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"""
    )


def _load_persisted_model():
    global _runtime_model, _db_loaded
    with _model_lock:
        if _db_loaded:
            return _runtime_model
    try:
        with transaction() as db:
            row = one(db, "SELECT value_json, encrypted_secret FROM app_runtime_config WHERE config_key='agent_model'")
    except MySQLError:
        with _model_lock:
            _db_loaded = True
            return _runtime_model
    with _model_lock:
        _db_loaded = True
        if _runtime_model is not None:
            return _runtime_model
        if row:
            data = json.loads(row["value_json"] or "{}")
            secret = _decrypt_secret(row.get("encrypted_secret"))
            if data.get("base_url") or data.get("model_name"):
                _runtime_model = {
                    "base_url": data.get("base_url", ""),
                    "model_name": data.get("model_name", ""),
                    "api_key": secret,
                }
        return _runtime_model


def _save_persisted_model(cfg: dict[str, str] | None):
    try:
        with transaction() as db:
            _ensure_config_table(db)
            if not cfg or (not cfg.get("base_url") and not cfg.get("model_name")):
                db.execute("DELETE FROM app_runtime_config WHERE config_key='agent_model'")
            else:
                meta = json.dumps({"base_url": cfg["base_url"], "model_name": cfg["model_name"]}, ensure_ascii=False)
                encrypted = _encrypt_secret(cfg.get("api_key", ""))
                db.execute(
                    """INSERT INTO app_runtime_config(config_key,value_json,encrypted_secret)
                       VALUES ('agent_model',%s,%s)
                       ON DUPLICATE KEY UPDATE value_json=VALUES(value_json),encrypted_secret=VALUES(encrypted_secret)""",
                    (meta, encrypted),
                )
    except (MySQLError, Exception) as err:
        logger.warning("Failed to persist runtime model config: %s", type(err).__name__)


def _normalize_ip(addr: str):
    try:
        ip_obj = ipaddress.ip_address(addr.strip("[]"))
        if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
            return ip_obj.ipv4_mapped
        return ip_obj
    except ValueError:
        return None


_INTERNAL_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".invalid", ".arpa", ".home.arpa", ".lan")


def _is_safe_remote_host(hostname: str) -> bool:
    clean_host = hostname.strip().rstrip(".").lower()
    if not clean_host:
        return False
    ip_obj = _normalize_ip(clean_host)
    if ip_obj is not None:
        return ip_obj.is_global and not (ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast)
    if "." not in clean_host or any(clean_host.endswith(suffix) for suffix in _INTERNAL_HOST_SUFFIXES):
        return False
    try:
        infos = socket.getaddrinfo(clean_host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        addr = info[4][0].split("%")[0]
        resolved = _normalize_ip(addr)
        if (
            resolved is None
            or not resolved.is_global
            or resolved.is_private
            or resolved.is_loopback
            or resolved.is_link_local
            or resolved.is_reserved
            or resolved.is_multicast
        ):
            return False
    return True


def _valid_model_config(base, name, key, allow_local_nokey=False, verify_dns=False):
    base = (base or "").strip().rstrip("/")
    name = (name or "").strip()
    key = (key or "").strip()
    url = urlsplit(base)
    host = (url.hostname or "").lower()
    if not host or url.username or url.password:
        return None
    normalized_ip = _normalize_ip(host)
    local_http = url.scheme == "http" and (
        host in {"localhost", "127.0.0.1", "::1"} or (normalized_ip is not None and normalized_ip.is_loopback)
    )
    if normalized_ip is not None and normalized_ip.is_unspecified:
        return None
    if local_http and url.port in _BLOCKED_LOOPBACK_PORTS:
        return None
    if url.scheme == "https" and verify_dns and not _is_safe_remote_host(host):
        return None
    if allow_local_nokey and local_http and not key:
        key = "local-ollama"
    if base and name and key and (url.scheme == "https" or local_http):
        return base, name, key
    return None


def provider():
    override = _load_persisted_model()
    if override is not None:
        return _valid_model_config(override.get("base_url"), override.get("model_name"), override.get("api_key"), allow_local_nokey=True)
    return _valid_model_config(os.environ.get("MODEL_BASE_URL", ""), os.environ.get("MODEL_NAME", ""), os.environ.get("MODEL_API_KEY", ""))


def model_status():
    override = _load_persisted_model()
    cfg = provider()
    if override is not None:
        src = "runtime"
        base = override.get("base_url", "")
        name = override.get("model_name", "")
        has_key = bool(override.get("api_key"))
    else:
        base = os.environ.get("MODEL_BASE_URL", "").strip().rstrip("/")
        name = os.environ.get("MODEL_NAME", "").strip()
        has_key = bool(os.environ.get("MODEL_API_KEY", "").strip())
        src = "env" if (base or name or has_key) else "none"
    return {"configured": bool(cfg), "mode": "MODEL" if cfg else "LOCAL", "base_url": base, "model_name": name, "has_api_key": has_key, "source": src}


def configure_model(base_url, model_name, api_key="", keep_existing_key=True):
    global _runtime_model, _db_loaded
    base = (base_url or "").strip().rstrip("/")
    name = (model_name or "").strip()
    if not base and not name:
        with _model_lock:
            _runtime_model = {}
            _db_loaded = True
        _save_persisted_model(None)
        return model_status()
    effective_key = (api_key or "").strip()
    if not effective_key and keep_existing_key:
        current = provider()
        effective_key = current[2] if current else os.environ.get("MODEL_API_KEY", "").strip()
    cfg = _valid_model_config(base, name, effective_key, allow_local_nokey=True, verify_dns=True)
    if not cfg:
        fail(422, "INVALID_MODEL_CONFIG", "请填写有效的公网 HTTPS 或本机非数据库端口 HTTP 模型接口地址、名称与 API Key")
    saved = {"base_url": cfg[0], "model_name": cfg[1], "api_key": cfg[2]}
    with _model_lock:
        _runtime_model = saved
        _db_loaded = True
    _save_persisted_model(saved)
    return model_status()


def test_model_connection(base_url=None, model_name=None, api_key="", keep_existing_key=True):
    if base_url is not None and model_name is not None:
        base = (base_url or "").strip().rstrip("/")
        name = (model_name or "").strip()
        effective_key = (api_key or "").strip()
        if not effective_key and keep_existing_key:
            cur = provider()
            effective_key = cur[2] if cur else os.environ.get("MODEL_API_KEY", "").strip()
        cfg = _valid_model_config(base, name, effective_key, allow_local_nokey=True, verify_dns=True)
        if not cfg:
            fail(422, "INVALID_MODEL_CONFIG", "模型配置不完整或地址存在内网安全限制")
    else:
        cfg = provider()
        if not cfg:
            fail(409, "MODEL_NOT_CONFIGURED", "当前尚未配置外部大模型，正在使用本地智能点餐引擎")
    base, name, key = cfg
    started = monotonic()
    payload = {"model": name, "messages": [{"role": "user", "content": "只回复：OK"}], "max_tokens": 16, "stream": False}
    req = Request(base + "/chat/completions", encode(payload).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with build_opener(RejectRedirects()).open(req, timeout=10) as response:
            data = json.load(response)
        latency = int((monotonic() - started) * 1000)
        preview = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        return {"ok": True, "latency_ms": latency, "model_name": name, "reply_preview": str(preview)[:80]}
    except Exception as err:
        latency = int((monotonic() - started) * 1000)
        return {"ok": False, "latency_ms": latency, "model_name": name, "error": f"{type(err).__name__}: {err}"[:160]}
