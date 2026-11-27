from datetime import date
import os
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pymysql.err import OperationalError

from app.core.security import (digest, fail, limit_join, matches, reset_join,
                               verify_account, verify_guest)
from app.db import all_rows, business_day, one, transaction
from app.schemas.contracts import (Action, Ask, CloseTable, DraftInput, JoinTable, Login, LotInput,
                                   MemberLogin, OpenTable, PhoneInput, Preferences, RecipeReview,
                                   Recommend, ServiceInput, StockUpdate, Submit, VisitSettings)
from app.services import agent, billing, entry, menu, orders, staff, tastes
from app.services.recommend import recommend

app=FastAPI(title="中餐厅智能点餐与供餐协同系统", version="1.0")
api=APIRouter(prefix="/api/v1")
auth=APIRouter(prefix="/auth",tags=["账号"])
guest=APIRouter(prefix="/guest",tags=["顾客"])
front=APIRouter(prefix="/staff",tags=["前厅"])
kitchen=APIRouter(prefix="/kitchen",tags=["后厨"])
member=APIRouter(prefix="/member",tags=["会员"])


@app.exception_handler(HTTPException)
def on_http(_request, error):
    data=error.detail if isinstance(error.detail,dict) else {"code":"HTTP_ERROR","message":str(error.detail)}
    return JSONResponse(status_code=error.status_code,content=data,headers=error.headers)


@app.exception_handler(RequestValidationError)
def on_validation(_request, error):
    issues=[{"field":".".join(str(x) for x in e["loc"]),"message":e["msg"]} for e in error.errors()]
    return JSONResponse(status_code=422,content={"code":"INVALID_INPUT","message":"输入格式有误","issues":issues})


@app.exception_handler(OperationalError)
def on_database(_request,error):
    if error.args[0] in {1205,1213}:
        return JSONResponse(status_code=409,content={"code":"TRANSACTION_RETRY","message":"数据正在更新，请重试"})
    return JSONResponse(status_code=503,content={"code":"DATABASE_UNAVAILABLE","message":"数据库暂时不可用"})


def guest_id(authorization: Annotated[str | None,Header()] = None):
    return verify_guest(authorization)


def guest_identity(authorization: Annotated[str | None,Header()] = None):
    return verify_guest(authorization, include_identity=True)


def staff_id(authorization: Annotated[str | None,Header()] = None):
    return verify_account(authorization,"STAFF")["id"]


def kitchen_id(authorization: Annotated[str | None,Header()] = None):
    return verify_account(authorization,"KITCHEN")["id"]


def member_id(authorization: Annotated[str | None,Header()] = None):
    return verify_account(authorization,"MEMBER")["id"]


Guest=Annotated[int,Depends(guest_id)]
GuestIdentity=Annotated[dict,Depends(guest_identity)]
Staff=Annotated[int,Depends(staff_id)]
Kitchen=Annotated[int,Depends(kitchen_id)]
Member=Annotated[int,Depends(member_id)]


@api.get("/catalog")
def public_catalog():
    day=business_day()
    fields=("id","dish_code","name","cuisine","menu_category","meal_slot","price_fen","serving_unit",
            "image_path","image_license","available_qty","is_listed","version_no","stock_updated_at",
            "issue","composition","tastes","allergens","verified_recipe")
    with transaction() as db:
        dishes=[{field:row[field] for field in fields} for row in menu.menu_rows(db,day)]
    return {"dishes":dishes,"business_date":day,"demo":os.environ.get("DEMO_MODE")=="1"}


@api.get("/health")
def health():
    with transaction() as db:
        one(db,"SELECT 1")
    return {"status":"ok","business_date":business_day(),"demo":os.environ.get("DEMO_MODE")=="1"}


def account_login(db, row, password, message):
    if not row or not matches(password,row["password_hash"]):
        fail(401,"INVALID_CREDENTIALS",message)
    token=secrets.token_urlsafe(32)
    db.execute("""INSERT INTO account_token VALUES (%s,%s,DATE_ADD(CURRENT_TIMESTAMP(3),INTERVAL 12 HOUR))""",
               (digest(token),row["id"]))
    return {"token":token,"username":row["username"],"role":row["role"]}


def client_address(request):
    return request.client.host if request.client else "-"


@auth.post("/login")
def login(body:Login, request:Request):
    key=("employee",client_address(request),body.username)
    limit_join(key)
    with transaction() as db:
        row=one(db,"""SELECT id,username,role,password_hash FROM app_account
            WHERE username=%s AND is_active AND role IN ('STAFF','KITCHEN')""",(body.username,))
        result=account_login(db,row,body.password,"员工账号或密码不正确")
    reset_join(key)
    return result


@auth.post("/member/login")
def login_member(body:MemberLogin, request:Request):
    client_key=("member-client",client_address(request))
    phone_key=("member-phone",digest(body.phone))
    limit_join(client_key)
    limit_join(phone_key)
    with transaction() as db:
        row=one(db,"""SELECT id,username,role,password_hash FROM app_account
            WHERE phone=%s AND is_active AND role='MEMBER'""",(body.phone,))
        result=account_login(db,row,body.password,"手机号或密码不正确")
    reset_join(client_key)
    reset_join(phone_key)
    return result


@auth.post("/logout")
def logout(authorization:Annotated[str | None,Header()]=None):
    if authorization:
        with transaction() as db:
            db.execute("DELETE FROM account_token WHERE token_digest=%s",(digest(authorization.removeprefix("Bearer ")),))
    return {"ok":True}


@guest.post("/join")
def join(body:JoinTable,request:Request):
    key=("visit",client_address(request))
    limit_join(key)
    with transaction() as db:
        result=entry.join_table(db,body)
    reset_join(key)
    return result


@guest.post("/phone")
def bind_guest_phone(body:PhoneInput,sid:Guest):
    with transaction() as db:
        visit=menu.visit(db,sid,lock=True)
        if visit["member_id"] is not None:
            fail(409,"MEMBER_ALREADY_LINKED","这餐已经使用会员身份")
        if visit["guest_phone"] and visit["guest_phone"]!=body.phone:
            fail(409,"PHONE_ALREADY_BOUND","本餐已绑定手机号")
        db.execute("UPDATE meal_session SET guest_phone=%s WHERE id=%s",(body.phone,sid))
    return {"phone_bound":True}


@guest.get("/state")
def guest_state(sid:Guest):
    with transaction() as db:
        return orders.visit_state(db,sid)


@guest.get("/menu")
def guest_menu(sid:Guest):
    with transaction() as db:
        v=menu.visit(db,sid)
        return {"dishes":menu.menu_rows(db,v["business_date"],sid),"business_date":v["business_date"],
                "tastes":all_rows(db,"SELECT id,name FROM taste_tag ORDER BY id"),
                "taste_groups":tastes.catalog(db),
                "flags":all_rows(db,"SELECT flag_code AS code,name FROM food_flag ORDER BY id")}


@guest.put("/settings")
def guest_settings(body:VisitSettings,sid:Guest):
    with transaction() as db:
        menu.update_settings(db,sid,body)
        return orders.visit_state(db,sid)


@guest.put("/draft")
def guest_draft(body:DraftInput,sid:Guest):
    with transaction() as db:
        return orders.save_draft(db,sid,body)


@guest.post("/orders")
def guest_submit(body:Submit,identity:GuestIdentity):
    with transaction() as db:
        return orders.submit_draft(db,identity["id"],body,identity["guest_id"])


@guest.post("/recommendations")
def guest_recommend(body:Recommend,sid:Guest):
    with transaction() as db:
        return recommend(db,sid,body.returned_batch_id,body.dish_id)


@guest.post("/assistant")
def guest_assistant(body:Ask,identity:GuestIdentity):
    return agent.respond(identity,body)


@guest.get("/assistant")
def guest_assistant_history(identity:GuestIdentity):
    return agent.history(identity)


@guest.post("/assistant/stream")
def guest_assistant_stream(body:Ask,identity:GuestIdentity):
    return StreamingResponse(agent.events(identity,body),media_type="text/event-stream",
                             headers={"X-Accel-Buffering":"no","Cache-Control":"no-cache"})


@guest.get("/dishes/{dish_id}/evidence")
def guest_evidence(dish_id:int,sid:Guest,order_item_id:int|None=None):
    with transaction() as db:
        return menu.dish_evidence(db,sid,dish_id,order_item_id)


@guest.post("/services")
def guest_service(body:ServiceInput,sid:Guest):
    with transaction() as db:
        menu.visit(db,sid, lock=True)
        if body.request_kind=="REMIND_DISH":
            if not body.order_item_id:
                fail(422,"DISH_REQUIRED","请选择本桌未上菜的菜品")
            row=one(db, """SELECT i.id FROM order_item i JOIN order_batch b ON b.id=i.batch_id
                 WHERE i.id=%s AND b.session_id=%s AND b.status='CONFIRMED'
                 AND i.kitchen_state IN ('QUEUED','COOKING','READY')""",(body.order_item_id,sid))
            if not row:
                fail(404,"ITEM_NOT_FOUND","本桌没有这道待上菜的菜品")
            existing=one(db,"SELECT id FROM service_request WHERE pending_reminder_item_id=%s",(body.order_item_id,))
            if existing:
                return {"id":existing["id"],"status":"PENDING"}
        elif body.order_item_id is not None:
            fail(422,"ITEM_NOT_ALLOWED","该服务无需选择菜品")
        if body.request_kind=="CHECKOUT":
            existing=one(db,"""SELECT id FROM service_request
                WHERE session_id=%s AND request_kind='CHECKOUT' AND status='PENDING'""",(sid,))
            if existing:
                return {"id":existing["id"],"status":"PENDING"}
            if orders.current_draft(db,sid)["items"]:
                fail(409,"UNSUBMITTED_DRAFT","本桌还有未提交的菜品，请先处理草稿")
            if not orders.bill_total(db,sid):
                fail(409,"EMPTY_BILL","本桌暂无需要结账的菜品")
        db.execute("INSERT INTO service_request(session_id,request_kind,order_item_id) VALUES (%s,%s,%s)",
                   (sid,body.request_kind,body.order_item_id))
        identity=db.lastrowid
        orders.audit(db,sid,None,"SERVICE_REQUESTED","service_request",identity)
        return {"id":identity,"status":"PENDING"}


@guest.post("/member")
def link_member(sid:Guest,x_member_token:Annotated[str | None,Header()]=None):
    who=verify_account(x_member_token,"MEMBER")["id"]
    with transaction() as db:
        v=menu.visit(db,sid,lock=True)
        if v["member_id"] not in (None,who):
            fail(409,"MEMBER_ALREADY_LINKED","该桌已关联另一个会员")
        if v["member_id"] is None:
            db.execute("""UPDATE meal_session SET member_id=%s,bill_version=bill_version+1,guest_phone=NULL
                WHERE id=%s""",(who,sid))
    return {"linked":True}


@front.get("/tables")
def list_tables(_actor:Staff):
    with transaction() as db:
        rows=staff.staff_tables(db)
        return [row | {"invite":entry.invitation(row["table_code"],row["session_id"]) if row["session_id"] else None}
                for row in rows]


@front.post("/tables/{table_code}/open")
def open_table(table_code:str,body:OpenTable,actor:Staff):
    with transaction() as db:
        table=entry.lock_table(db,table_code.upper())
        if not table:
            fail(404,"TABLE_NOT_FOUND","没有找到该餐桌")
        return entry.create_visit(db,table,body.guest_count,actor)


@front.get("/visits/{sid}")
def staff_visit(sid:int,_actor:Staff):
    with transaction() as db:
        return orders.visit_state(db,sid) | {"audit":staff.audit_for_visit(db,sid)}


@front.post("/orders/{batch_id}/confirm")
def staff_confirm(batch_id:int,actor:Staff):
    with transaction() as db:
        result=orders.confirm_order(db,batch_id,actor)
    if result["status"]=="RETURNED":
        code=result.get("return_reason") or "ORDER_RETURNED"
        fail(409,code,orders.ISSUES.get(code,"订单已退回"),batch_id=batch_id,changes=result["changes"])
    return result


@front.post("/items/{item_id}/{action}")
def staff_item(item_id:int,action:Literal["serve","cancel","abort"],body:Action,actor:Staff):
    with transaction() as db:
        return orders.change_item(db,item_id,action,body.expected_version,body.reason,actor)


@front.post("/visits/{sid}/close")
def staff_close(sid:int,body:CloseTable,actor:Staff):
    with transaction() as db:
        return orders.close_visit(db,sid,body.expected_version,actor,body.payment_confirmed)


@front.post("/services/{identity}/{action}")
def staff_service(identity:int,action:Literal["done","cancel"],body:Action,actor:Staff):
    with transaction() as db:
        row=one(db,"SELECT session_id FROM service_request WHERE id=%s",(identity,))
        if not row:
            fail(404,"SERVICE_NOT_FOUND","没有找到该服务")
        menu.visit(db,row["session_id"],lock=True)
        if action=="cancel" and not body.reason.strip():
            fail(422,"REASON_REQUIRED","请填写取消原因")
        status="DONE" if action=="done" else "CANCELLED"
        db.execute("""UPDATE service_request SET status=%s,handled_by=%s,handled_at=CURRENT_TIMESTAMP(3),
            resolution_reason=%s WHERE id=%s AND status='PENDING'""",(status,actor,body.reason or None,identity))
        if db.rowcount!=1:
            fail(409,"SERVICE_HANDLED","该服务已处理")
        orders.audit(db,row["session_id"],actor,"SERVICE_"+status,"service_request",identity)
        return {"id":identity,"status":status}


@front.get("/stock")
def staff_stock(_actor:Staff,day:date|None=None):
    with transaction() as db:
        return {"dishes":menu.menu_rows(db,day or business_day(),show_all=True),
                "flags":all_rows(db,"SELECT flag_code AS code,name FROM food_flag")}


@front.put("/stock/{dish_id}")
def staff_change_stock(dish_id:int,body:StockUpdate,actor:Staff,day:date|None=None):
    with transaction() as db:
        return staff.change_stock(db,day or business_day(),dish_id,body,actor)


@front.post("/stock/{dish_id}/recipe")
def staff_recipe(dish_id:int,body:RecipeReview,actor:Staff,day:date|None=None):
    with transaction() as db:
        return staff.new_recipe(db,day or business_day(),dish_id,body,actor)


@front.post("/stock/{dish_id}/lots")
def staff_lot(dish_id:int,body:LotInput,actor:Staff,day:date|None=None):
    with transaction() as db:
        return staff.bind_lot(db,day or business_day(),dish_id,body,actor)


@kitchen.get("/queue")
def kitchen_queue(_actor:Kitchen):
    with transaction() as db:
        return staff.kitchen_rows(db)


@kitchen.post("/items/{item_id}/{action}")
def kitchen_update(item_id:int,action:Literal["cook","ready"],body:Action,actor:Kitchen):
    with transaction() as db:
        return orders.change_item(db,item_id,action,body.expected_version,body.reason,actor)


@member.get("/profile")
def read_profile(who:Member):
    with transaction() as db:
        tastes=all_rows(db,"SELECT taste_id FROM member_taste WHERE account_id=%s",(who,))
        history=all_rows(db,"""SELECT s.id,s.closed_at,t.display_name FROM meal_session s JOIN dining_table t
            ON s.table_id=t.id WHERE s.member_id=%s AND s.closed_at IS NOT NULL ORDER BY s.closed_at DESC LIMIT 20""",(who,))
        for entry in history:
            receipt=billing.paid_bill(db,entry["id"])
            entry["total_fen"]=receipt["payable_fen"] if receipt else int(orders.bill_total(db,entry["id"]))
            entry["bill"]=receipt
            entry["batches"]=[r for r in orders.tracked_batches(db,entry["id"]) if r["status"]=="CONFIRMED"]
        return {"taste_ids":[r["taste_id"] for r in tastes],"history":history}


@member.put("/preferences")
def set_profile(body:Preferences,who:Member):
    with transaction() as db:
        ids=menu.lookup_tastes(db,body.taste_ids)
        db.execute("""INSERT INTO member_settings VALUES (%s,CURRENT_TIMESTAMP(3))
            ON DUPLICATE KEY UPDATE preferences_allowed_at=CURRENT_TIMESTAMP(3)""",(who,))
        db.execute("DELETE FROM member_taste WHERE account_id=%s",(who,))
        for identity in ids:
            db.execute("INSERT INTO member_taste VALUES (%s,%s)",(who,identity))
    return {"taste_ids":ids}


@member.delete("/preferences")
def clear_profile(who:Member):
    with transaction() as db:
        db.execute("DELETE FROM member_settings WHERE account_id=%s",(who,))
    return {"taste_ids":[]}


for router in (auth,guest,front,kitchen,member):
    api.include_router(router)
app.include_router(api)
