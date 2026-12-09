import secrets
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request

from app.core.deps import Member, client_address
from app.core.security import (
    account_capabilities,
    digest,
    fail,
    hash_password,
    issue_sse_ticket,
    limit_join,
    matches,
    reset_join,
    staff_tier,
    verify_account,
    verify_guest,
)
from app.db import one, transaction
from app.schemas.contracts import Login, MemberLogin, MemberPasswordChange, MemberRegister

router = APIRouter(prefix="/auth", tags=["账号"])


def account_login(db, row, password, message):
    if not row or not matches(password, row["password_hash"]):
        fail(401, "INVALID_CREDENTIALS", message)
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO account_token VALUES (%s,%s,DATE_ADD(CURRENT_TIMESTAMP(3),INTERVAL 12 HOUR))",
        (digest(token), row["id"]),
    )
    payload = {"token": token, "username": row["username"], "role": row["role"]}
    if row["role"] == "STAFF":
        payload["staff_tier"] = staff_tier(row)
        payload["capabilities"] = account_capabilities(row)
    return payload


@router.get("/me")
def current_account(authorization: Annotated[str | None, Header()] = None):
    account = verify_account(authorization)
    return {
        "id": account["id"],
        "username": account["username"],
        "role": account["role"],
        "staff_tier": account.get("staff_tier"),
        "capabilities": account.get("capabilities", []),
    }


@router.post("/login")
def login(body: Login, request: Request):
    key = ("employee", client_address(request), body.username)
    limit_join(key)
    with transaction() as db:
        row = one(
            db,
            "SELECT id,username,role,password_hash FROM app_account WHERE username=%s AND is_active AND role IN ('STAFF','KITCHEN')",
            (body.username,),
        )
        result = account_login(db, row, body.password, "员工账号或密码不正确")
    reset_join(key)
    return result


@router.post("/member/login")
def login_member(body: MemberLogin, request: Request):
    client_key = ("member-client", client_address(request))
    phone_key = ("member-phone", digest(body.phone))
    limit_join(client_key)
    limit_join(phone_key)
    with transaction() as db:
        row = one(db, "SELECT id,username,role,phone,password_hash FROM app_account WHERE phone=%s AND is_active AND role='MEMBER'", (body.phone,))
        result = account_login(db, row, body.password, "手机号或密码不正确") | {"phone": row["phone"] if row else None}
    reset_join(client_key)
    reset_join(phone_key)
    return result


@router.post("/member/register")
def register_member(body: MemberRegister, request: Request):
    client_key = ("member-client", client_address(request))
    phone_key = ("member-phone", digest(body.phone))
    limit_join(client_key)
    limit_join(phone_key)
    raw_password = body.password if body.password else body.phone[-6:]
    with transaction() as db:
        if one(db, "SELECT id FROM app_account WHERE phone=%s", (body.phone,)):
            fail(409, "PHONE_ALREADY_REGISTERED", "该手机号已注册会员，请直接登录")
        username = f"m_{body.phone}"
        if one(db, "SELECT id FROM app_account WHERE username=%s", (username,)):
            fail(409, "ACCOUNT_EXISTS", "该手机号暂不可注册，请直接登录或联系前厅")
        db.execute("INSERT INTO app_account(username,password_hash,role,phone) VALUES (%s,%s,'MEMBER',%s)", (username, hash_password(raw_password), body.phone))
        row = one(db, "SELECT id,username,role,phone,password_hash FROM app_account WHERE id=%s", (db.lastrowid,))
        result = account_login(db, row, raw_password, "注册失败") | {"phone": row["phone"]}
    reset_join(client_key)
    reset_join(phone_key)
    return result


@router.post("/member/password")
def change_member_password(body: MemberPasswordChange, who: Member):
    with transaction() as db:
        row = one(db, "SELECT id,password_hash FROM app_account WHERE id=%s AND is_active AND role='MEMBER'", (who,))
        if not row or not matches(body.old_password, row["password_hash"]):
            fail(401, "INVALID_CREDENTIALS", "原密码不正确")
        db.execute("UPDATE app_account SET password_hash=%s WHERE id=%s", (hash_password(body.new_password), who))
    return {"ok": True}


@router.post("/sse-ticket")
def mint_sse_ticket(
    kind: str = Query(default="GUEST", pattern="^(GUEST|STAFF|KITCHEN)$"),
    authorization: Annotated[str | None, Header()] = None,
):
    if kind == "GUEST":
        ident = verify_guest(authorization, include_identity=True)
    else:
        ident = verify_account(authorization, kind)
    return {"ticket": issue_sse_ticket(kind, ident)}


@router.post("/logout")
def logout(authorization: Annotated[str | None, Header()] = None):
    if authorization:
        with transaction() as db:
            db.execute("DELETE FROM account_token WHERE token_digest=%s", (digest(authorization.removeprefix("Bearer ")),))
    return {"ok": True}
