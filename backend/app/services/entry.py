import hmac
import secrets

from pymysql.err import IntegrityError

from app.core.security import digest, fail, sign_entry
from app.db import all_rows, business_day, one
from app.services.orders import audit


def invitation(table_code, sid):
    return f"{sid}.{sign_entry('table-qr', f'{table_code}:{sid}')}"


def lock_table(db, code):
    return one(db,"SELECT id,table_code FROM dining_table WHERE table_code=%s AND is_active FOR UPDATE",(code,))


def active_visit(db, table):
    return one(db,"SELECT id FROM meal_session WHERE active_table_id=%s",(table["id"],))


def create_visit(db, table, guest_count, actor=None):
    if active_visit(db,table):
        fail(409,"TABLE_BUSY","此桌正在用餐")
    db.execute("""INSERT INTO meal_session(table_id,business_date,guest_count,opened_by)
        VALUES (%s,%s,%s,%s)""",(table["id"],business_day(),guest_count,actor))
    sid=db.lastrowid
    audit(db,sid,actor,"OPENED","meal_session",sid)
    code=table["table_code"]
    return {"session_id":sid,"table_code":code,"invite":invitation(code,sid)}


def invite_target(db, code, invite):
    sid=int(invite.split(".",1)[0])
    table=lock_table(db,code)
    if not table or not hmac.compare_digest(invite,invitation(code,sid)):
        fail(404,"INVITE_EXPIRED","餐桌二维码已更新，请扫码加入")
    active=one(db,"SELECT id FROM meal_session WHERE id=%s AND active_table_id=%s FOR UPDATE",(sid,table["id"]))
    if not active:
        fail(404,"INVITE_EXPIRED","这餐已结束，请使用新的餐桌二维码")
    return {"session_id":sid,"table_code":code}


def existing_request(db, token, code, invite):
    row=one(db,"""SELECT s.id AS session_id,t.table_code,
        (s.closed_at IS NULL AND g.revoked_at IS NULL AND g.expires_at>CURRENT_TIMESTAMP) AS active
        FROM session_guest g JOIN meal_session s ON s.id=g.session_id JOIN dining_table t ON t.id=s.table_id
        WHERE g.token_digest=%s""",(digest(token),))
    if not row:
        return None
    if not row.pop("active"):
        fail(409,"ENTRY_FINISHED","这餐已经结束，请重新开始点餐")
    if (code and row["table_code"]!=code) or (invite and
            not hmac.compare_digest(invite,invitation(row["table_code"],row["session_id"]))):
        fail(409,"REQUEST_REUSED","该入桌请求已用于另一桌")
    return row | {"token":token}


def auto_table(db, token):
    available=all_rows(db,"""SELECT t.table_code FROM dining_table t
        LEFT JOIN meal_session s ON s.active_table_id=t.id WHERE t.is_active AND s.id IS NULL ORDER BY t.id""")
    for item in available:
        table=lock_table(db,item["table_code"])
        if prior:=existing_request(db,token,"",None):
            return prior
        if table and not active_visit(db,table):
            return create_visit(db,table,1)
    if prior:=existing_request(db,token,"",None):
        return prior
    fail(409,"NO_FREE_TABLE","暂时没有空桌，扫码可加入你的餐桌")


def join_table(db, body):
    code=(body.table_code or "").strip().upper()
    token=sign_entry("guest-entry",body.request_id) if body.request_id else secrets.token_urlsafe(32)
    if prior:=existing_request(db,token,code,body.invite):
        return prior
    if body.invite:
        target=invite_target(db,code,body.invite)
    elif code:
        table=lock_table(db,code)
        if not table:
            fail(404,"TABLE_NOT_FOUND","没有找到该餐桌")
        if prior:=existing_request(db,token,code,None):
            return prior
        if active_visit(db,table):
            fail(409,"TABLE_IN_USE","这桌有人用餐，可扫餐桌二维码一起点餐")
        target=create_visit(db,table,1)
    else:
        target=auto_table(db,token)
        if "token" in target:
            return target
    if prior:=existing_request(db,token,code,body.invite):
        return prior
    try:
        db.execute("""INSERT INTO session_guest(session_id,token_digest,expires_at)
            VALUES (%s,%s,DATE_ADD(CURRENT_TIMESTAMP(3),INTERVAL 8 HOUR))""",(target["session_id"],digest(token)))
    except IntegrityError as error:
        if error.args[0]!=1062:
            raise
        fail(409,"TRANSACTION_RETRY","入桌请求正在处理，请重试")
    return {"token":token,"session_id":target["session_id"],"table_code":target["table_code"]}
