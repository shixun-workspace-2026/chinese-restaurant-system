import os
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from queue import Empty, Full, LifoQueue
from threading import Lock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pymysql
from pymysql.cursors import DictCursor
from pymysql.err import MySQLError

_POOL_LOCK = Lock()
_POOL: LifoQueue | None = None
_POOL_CFG: tuple[str, int, str, str, str] | None = None


def business_day():
    tz_name = os.environ.get("APP_TIMEZONE", "Asia/Shanghai").strip() or "Asia/Shanghai"
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = timezone(timedelta(hours=8))
    return datetime.now(tz).date()


def _db_params():
    return (
        os.environ.get("DB_HOST", "127.0.0.1"),
        int(os.environ.get("DB_PORT", "3306")),
        os.environ.get("DB_USER", "restaurant"),
        os.environ.get("DB_PASSWORD", ""),
        os.environ.get("DB_NAME", "restaurant_pbl"),
    )


def connect():
    host, port, user, password, database = _db_params()
    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=DictCursor,
        init_command="SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
    )


def _get_pool():
    global _POOL, _POOL_CFG
    cfg = _db_params()
    size = max(2, min(64, int(os.environ.get("DB_POOL_SIZE", "16"))))
    with _POOL_LOCK:
        if _POOL is None or _POOL_CFG != cfg:
            old = _POOL
            _POOL = LifoQueue(maxsize=size)
            _POOL_CFG = cfg
            if old is not None:
                while True:
                    try:
                        conn = old.get_nowait()
                        conn.close()
                    except Empty:
                        break
                    except MySQLError:
                        pass
        return _POOL


def _borrow_connection():
    pool = _get_pool()
    while True:
        try:
            conn = pool.get_nowait()
        except Empty:
            return connect()
        try:
            if conn.open:
                conn.ping(reconnect=False)
                return conn
        except MySQLError:
            pass
        try:
            conn.close()
        except MySQLError:
            pass


def _release_connection(conn, unhealthy=False):
    if unhealthy or not getattr(conn, "open", False):
        try:
            conn.close()
        except MySQLError:
            pass
        return
    try:
        _get_pool().put_nowait(conn)
    except Full:
        try:
            conn.close()
        except MySQLError:
            pass


@contextmanager
def transaction():
    connection = _borrow_connection()
    unhealthy = False
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except BaseException as exc:
        unhealthy = isinstance(exc, MySQLError)
        try:
            connection.rollback()
        except MySQLError:
            unhealthy = True
        raise
    finally:
        _release_connection(connection, unhealthy=unhealthy)


def one(db, sql, params=()):
    db.execute(sql, params)
    return db.fetchone()


def all_rows(db, sql, params=()):
    db.execute(sql, params)
    return db.fetchall()
