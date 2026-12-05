from typing import Annotated

from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse

from app.core.deps import Guest, GuestIdentity, client_address
from app.core.security import fail, limit_join, rate_limit, reset_join, verify_account, verify_sse_access
from app.db import all_rows, one, transaction
from app.schemas.contracts import Ask, DraftInput, JoinTable, PhoneInput, Recommend, ServiceInput, Submit, VisitSettings
from app.services import agent, entry, events, menu, orders, tastes
from app.services.recommend import recommend

router = APIRouter(prefix="/guest", tags=["顾客"])


@router.post("/join")
def join(body: JoinTable, request: Request):
    key = ("visit", client_address(request))
    limit_join(key)
    with transaction() as db:
        result = entry.join_table(db, body)
    reset_join(key)
    events.publish("visit", result["session_id"])
    return result


@router.post("/phone")
def bind_guest_phone(body: PhoneInput, sid: Guest):
    with transaction() as db:
        visit = menu.visit(db, sid, lock=True)
        if visit["member_id"] is not None:
            fail(409, "MEMBER_ALREADY_LINKED", "这餐已经使用会员身份")
        if visit["guest_phone"] and visit["guest_phone"] != body.phone:
            fail(409, "PHONE_ALREADY_BOUND", "本餐已绑定手机号")
        db.execute("UPDATE meal_session SET guest_phone=%s WHERE id=%s", (body.phone, sid))
    events.publish("visit", sid)
    return {"phone_bound": True}


@router.get("/state")
def guest_state(sid: Guest):
    with transaction() as db:
        return orders.visit_state(db, sid)


@router.get("/events")
def guest_events(ticket: str | None = None, authorization: Annotated[str | None, Header()] = None):
    identity = verify_sse_access("GUEST", ticket=ticket, authorization=authorization)
    return StreamingResponse(events.stream(identity["id"]), media_type="text/event-stream", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@router.get("/menu")
def guest_menu(sid: Guest):
    with transaction() as db:
        v = menu.visit(db, sid)
        return {
            "dishes": menu.menu_rows(db, v["business_date"], sid),
            "business_date": v["business_date"],
            "tastes": all_rows(db, "SELECT id,name FROM taste_tag ORDER BY id"),
            "taste_groups": tastes.catalog(db),
            "flags": all_rows(db, "SELECT flag_code AS code,name FROM food_flag ORDER BY id"),
        }


@router.put("/settings")
def guest_settings(body: VisitSettings, sid: Guest):
    with transaction() as db:
        menu.update_settings(db, sid, body)
        state = orders.visit_state(db, sid)
    events.publish("visit", sid)
    return state


@router.put("/draft")
def guest_draft(body: DraftInput, sid: Guest):
    with transaction() as db:
        result = orders.save_draft(db, sid, body)
    events.publish("visit", sid)
    return result


@router.post("/orders")
def guest_submit(body: Submit, identity: GuestIdentity):
    with transaction() as db:
        result = orders.submit_draft(db, identity["id"], body, identity["guest_id"])
    events.publish("orders", identity["id"])
    return result


@router.post("/recommendations")
def guest_recommend(body: Recommend, sid: Guest):
    with transaction() as db:
        return recommend(db, sid, body.returned_batch_id, body.dish_id)


@router.post("/assistant")
def guest_assistant(body: Ask, identity: GuestIdentity):
    rate_limit("assistant", identity["guest_id"], limit=60, window_seconds=120, message="点餐助手请求较快，请稍候再问")
    return agent.respond(identity, body)


@router.get("/assistant")
def guest_assistant_history(identity: GuestIdentity):
    return agent.history(identity)


@router.post("/assistant/stream")
def guest_assistant_stream(body: Ask, identity: GuestIdentity):
    rate_limit("assistant", identity["guest_id"], limit=60, window_seconds=120, message="点餐助手请求较快，请稍候再问")
    return StreamingResponse(agent.events(identity, body), media_type="text/event-stream", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@router.get("/dishes/{dish_id}/evidence")
def guest_evidence(dish_id: int, sid: Guest, order_item_id: int | None = None):
    with transaction() as db:
        return menu.dish_evidence(db, sid, dish_id, order_item_id)


@router.post("/services")
def guest_service(body: ServiceInput, sid: Guest):
    with transaction() as db:
        menu.visit(db, sid, lock=True)
        if body.request_kind == "REMIND_DISH":
            if not body.order_item_id:
                fail(422, "DISH_REQUIRED", "请选择本桌未上菜的菜品")
            row = one(
                db,
                """SELECT i.id FROM order_item i JOIN order_batch b ON b.id=i.batch_id
                   WHERE i.id=%s AND b.session_id=%s AND b.status='CONFIRMED'
                   AND i.kitchen_state IN ('QUEUED','COOKING','READY')""",
                (body.order_item_id, sid),
            )
            if not row:
                fail(404, "ITEM_NOT_FOUND", "本桌没有这道待上菜的菜品")
            existing = one(db, "SELECT id FROM service_request WHERE pending_reminder_item_id=%s", (body.order_item_id,))
            if existing:
                return {"id": existing["id"], "status": "PENDING"}
        elif body.order_item_id is not None:
            fail(422, "ITEM_NOT_ALLOWED", "该服务无需选择菜品")
        if body.request_kind == "CHECKOUT":
            existing = one(db, "SELECT id FROM service_request WHERE session_id=%s AND request_kind='CHECKOUT' AND status='PENDING'", (sid,))
            if existing:
                return {"id": existing["id"], "status": "PENDING"}
            if orders.current_draft(db, sid)["items"]:
                fail(409, "UNSUBMITTED_DRAFT", "本桌还有未提交的菜品，请先处理草稿")
            if not orders.bill_total(db, sid):
                fail(409, "EMPTY_BILL", "本桌暂无需要结账的菜品")
        db.execute("INSERT INTO service_request(session_id,request_kind,order_item_id) VALUES (%s,%s,%s)", (sid, body.request_kind, body.order_item_id))
        identity = db.lastrowid
        orders.audit(db, sid, None, "SERVICE_REQUESTED", "service_request", identity)
        result = {"id": identity, "status": "PENDING"}
    events.publish("service", sid)
    return result


@router.post("/services/{identity}/cancel")
def guest_cancel_service(identity: int, sid: Guest):
    with transaction() as db:
        menu.visit(db, sid, lock=True)
        row = one(db, "SELECT id,status FROM service_request WHERE id=%s AND session_id=%s FOR UPDATE", (identity, sid))
        if not row:
            fail(404, "SERVICE_NOT_FOUND", "没有找到该服务请求")
        if row["status"] != "PENDING":
            fail(409, "SERVICE_HANDLED", "该服务已处理，无法撤回")
        db.execute("DELETE FROM service_request WHERE id=%s AND session_id=%s AND status='PENDING'", (identity, sid))
        orders.audit(db, sid, None, "SERVICE_WITHDRAWN", "service_request", identity)
        result = {"id": identity, "status": "CANCELLED"}
    events.publish("service", sid)
    return result


@router.post("/member")
def link_member(sid: Guest, x_member_token: Annotated[str | None, Header()] = None):
    who = verify_account(x_member_token, "MEMBER")["id"]
    with transaction() as db:
        v = menu.visit(db, sid, lock=True)
        if v["member_id"] not in (None, who):
            fail(409, "MEMBER_ALREADY_LINKED", "该桌已关联另一个会员")
        if v["member_id"] is None:
            db.execute("UPDATE meal_session SET member_id=%s,bill_version=bill_version+1,guest_phone=NULL WHERE id=%s", (who, sid))
    events.publish("visit", sid)
    return {"linked": True}


@router.delete("/member")
def unlink_member(sid: Guest):
    with transaction() as db:
        v = menu.visit(db, sid, lock=True)
        if v["member_id"] is not None:
            db.execute("UPDATE meal_session SET member_id=NULL,bill_version=bill_version+1 WHERE id=%s", (sid,))
            orders.audit(db, sid, None, "MEMBER_UNLINKED", "meal_session", sid)
    events.publish("visit", sid)
    return {"unlinked": True}
