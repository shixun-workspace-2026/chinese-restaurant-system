import os
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Header
from fastapi.responses import StreamingResponse

from app.core.deps import Staff, StaffAccount, StaffManager
from app.core.security import fail, rate_limit, verify_sse_access
from app.db import all_rows, business_day, one, transaction
from app.schemas.contracts import Action, AgentConfigUpdate, CloseTable, LotInput, OpenTable, RecipeReview, StockUpdate
from app.services import agent, entry, events, menu, orders, staff

router = APIRouter(prefix="/staff", tags=["前厅"])


@router.get("/tables")
def list_tables(_actor: Staff):
    with transaction() as db:
        rows = staff.staff_tables(db)
        return [row | {"invite": entry.invitation(row["table_code"], row["session_id"]) if row["session_id"] else None} for row in rows]


@router.get("/events")
def front_events(ticket: str | None = None, authorization: Annotated[str | None, Header()] = None):
    verify_sse_access("STAFF", ticket=ticket, authorization=authorization)
    return StreamingResponse(events.stream(None), media_type="text/event-stream", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@router.get("/settlements")
def front_settlements(_actor: StaffManager, day: date | None = None):
    with transaction() as db:
        return staff.settlements(db, day)


@router.post("/demo/reset")
def staff_demo_reset(_actor: StaffManager):
    if os.environ.get("DEMO_MODE") != "1":
        fail(403, "DEMO_ONLY", "仅演示模式允许重置场景")
    from app import demo_scenario

    result = demo_scenario.reset_demo()
    events.publish("reset")
    return result


@router.get("/agent-config")
def staff_agent_config(_actor: StaffManager):
    return agent.model_status()


@router.put("/agent-config")
def staff_update_agent_config(body: AgentConfigUpdate, _actor: StaffManager):
    if os.environ.get("DEMO_MODE") != "1":
        fail(403, "DEMO_ONLY", "仅演示模式允许在线修改模型配置")
    return agent.configure_model(body.base_url, body.model_name, body.api_key, body.keep_existing_key)


@router.post("/agent-config/test")
def staff_test_agent_config(actor: StaffManager, body: AgentConfigUpdate | None = None):
    if os.environ.get("DEMO_MODE") != "1":
        fail(403, "DEMO_ONLY", "仅演示模式允许在线测试模型连接")
    rate_limit("model-test", actor, limit=15, window_seconds=120, message="模型连接测试过于频繁，请稍后重试")
    if body is None:
        return agent.test_model_connection()
    return agent.test_model_connection(body.base_url, body.model_name, body.api_key, body.keep_existing_key)


@router.post("/tables/{table_code}/open")
def open_table(table_code: str, body: OpenTable, actor: Staff):
    with transaction() as db:
        table = entry.lock_table(db, table_code.upper())
        if not table:
            fail(404, "TABLE_NOT_FOUND", "没有找到该餐桌")
        result = entry.create_visit(db, table, body.guest_count, actor)
    events.publish("floor", result["session_id"])
    return result


@router.get("/visits/{sid}")
def staff_visit(sid: int, _actor: Staff):
    with transaction() as db:
        return orders.visit_state(db, sid) | {
            "audit": staff.audit_for_visit(db, sid),
            "ai_traces": staff.ai_traces_for_sessions(db, [sid]).get(sid, []),
        }


@router.post("/orders/{batch_id}/confirm")
def staff_confirm(batch_id: int, actor: StaffManager):
    with transaction() as db:
        result = orders.confirm_order(db, batch_id, actor)
    events.publish("orders")
    if result["status"] == "RETURNED":
        code = result.get("return_reason") or "ORDER_RETURNED"
        fail(409, code, orders.ISSUES.get(code, "订单已退回"), batch_id=batch_id, changes=result["changes"])
    return result


@router.post("/items/{item_id}/{action}")
def staff_item(item_id: int, action: Literal["serve", "cancel", "abort"], body: Action, actor: StaffAccount):
    if action in {"cancel", "abort"} and actor.get("staff_tier") != "MANAGER":
        fail(403, "STAFF_MANAGER_REQUIRED", "当前为前厅协作岗，仅前厅主管可执行退撤或终止出品")
    with transaction() as db:
        result = orders.change_item(db, item_id, action, body.expected_version, body.reason, actor["id"])
    events.publish("kitchen")
    return result


@router.post("/visits/{sid}/close")
def staff_close(sid: int, body: CloseTable, actor: StaffManager):
    with transaction() as db:
        result = orders.close_visit(db, sid, body.expected_version, actor, body.payment_confirmed)
    events.publish("visit_closed", sid)
    return result


@router.post("/services/{identity}/{action}")
def staff_service(identity: int, action: Literal["done", "cancel"], body: Action, actor: Staff):
    with transaction() as db:
        row = one(db, "SELECT session_id FROM service_request WHERE id=%s", (identity,))
        if not row:
            fail(404, "SERVICE_NOT_FOUND", "没有找到该服务")
        sid = row["session_id"]
        menu.visit(db, sid, lock=True)
        if action == "cancel" and not body.reason.strip():
            fail(422, "REASON_REQUIRED", "请填写取消原因")
        status = "DONE" if action == "done" else "CANCELLED"
        db.execute(
            "UPDATE service_request SET status=%s,handled_by=%s,handled_at=CURRENT_TIMESTAMP(3),resolution_reason=%s WHERE id=%s AND status='PENDING'",
            (status, actor, body.reason or None, identity),
        )
        if db.rowcount != 1:
            fail(409, "SERVICE_HANDLED", "该服务已处理")
        orders.audit(db, sid, actor, "SERVICE_" + status, "service_request", identity)
        result = {"id": identity, "status": status}
    events.publish("service", sid)
    return result


@router.get("/stock")
def staff_stock(_actor: StaffManager, day: date | None = None):
    with transaction() as db:
        return {"dishes": menu.menu_rows(db, day or business_day(), show_all=True), "flags": all_rows(db, "SELECT flag_code AS code,name FROM food_flag")}


@router.put("/stock/{dish_id}")
def staff_change_stock(dish_id: int, body: StockUpdate, actor: StaffManager, day: date | None = None):
    with transaction() as db:
        result = staff.change_stock(db, day or business_day(), dish_id, body, actor)
    events.publish("stock")
    return result


@router.post("/stock/{dish_id}/recipe")
def staff_recipe(dish_id: int, body: RecipeReview, actor: StaffManager, day: date | None = None):
    with transaction() as db:
        result = staff.new_recipe(db, day or business_day(), dish_id, body, actor)
    events.publish("stock")
    return result


@router.post("/stock/{dish_id}/lots")
def staff_lot(dish_id: int, body: LotInput, actor: StaffManager, day: date | None = None):
    with transaction() as db:
        result = staff.bind_lot(db, day or business_day(), dish_id, body, actor)
    events.publish("stock")
    return result
