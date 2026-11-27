from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os

import pymysql
from pymysql.cursors import DictCursor


def business_day():
    return datetime.now(timezone(timedelta(hours=8))).date()


def connect():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "restaurant"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "restaurant_pbl"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        init_command="SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
    )


@contextmanager
def transaction():
    connection = connect()
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def one(db, sql, params=()):
    db.execute(sql, params)
    return db.fetchone()


def all_rows(db, sql, params=()):
    db.execute(sql, params)
    return db.fetchall()
