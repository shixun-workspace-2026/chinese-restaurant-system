"""Prepare repeatable restaurant demonstrations without changing existing visits."""
import json
import os
from uuid import uuid4

from fastapi import HTTPException

from app.bootstrap import bootstrap
from app.core.security import digest
from app.db import all_rows, business_day, one, transaction
from app.schemas.contracts import DraftInput, JoinTable, Submit, VisitSettings
from app.services import entry, menu, orders


GUEST_TABLE = ("DEMO-GUEST", "演示空桌")
SCENARIOS = (
    ("DEMO-FLOOR", "演示传菜与服务", 4, (
        ("GAN-03", "QUEUED"),
        ("CHUAN-02", "COOKING"),
        ("LU-03", "READY"),
    ), True),
    ("DEMO-BILL", "演示待结账", 2, (
        ("YUE-01", "SERVED"),
        ("DRINK-03", "SERVED"),
    ), False),
)
STATES = {
    "QUEUED": "待制作",
    "COOKING": "制作中",
    "READY": "待上菜",
    "SERVED": "已上菜",
    "CANCELLED": "已取消",
    "ABORTED": "已停止",
}


def demo_table(db, table_code, display_name):
    db.execute("INSERT IGNORE INTO dining_table(table_code,display_name) VALUES (%s,%s)",
               (table_code, display_name))
    table = one(db, "SELECT id,table_code,display_name,is_active FROM dining_table WHERE table_code=%s FOR UPDATE",
                (table_code,))
    if table["display_name"] != display_name or not table["is_active"]:
        raise ValueError(f"{table_code} 已有其他用途或已停用")
    return table


def create_order(db, table, people, dishes, staff_id, kitchen_id):
    visit = entry.create_visit(db, table, people, staff_id)
    sid = visit["session_id"]
    guest = entry.join_table(db, JoinTable(table_code=table["table_code"], invite=visit["invite"]))
    guest_id = one(db, "SELECT id FROM session_guest WHERE token_digest=%s", (digest(guest["token"]),))["id"]
    menu.update_settings(db, sid, VisitSettings(guest_count=people, budget_fen=20000, dining_context="演示餐桌"))

    dishes_by_code = {row["dish_code"]: row["id"] for row in all_rows(db, "SELECT id,dish_code FROM dish")}
    items = [{"dish_id": dishes_by_code[code], "quantity": 1} for code, _ in dishes]
    draft = orders.save_draft(db, sid, DraftInput(items=items))
    batch = orders.submit_draft(db, sid, Submit(
        draft_id=draft["id"], draft_version=draft["draft_version"], request_id=uuid4().hex,
    ), guest_id)
    if batch["status"] != "CONFIRMED":
        raise ValueError(f"{table['table_code']} 的演示餐单无法确认")

    target = {dishes_by_code[code]: state for code, state in dishes}
    for item in orders.batch_items(db, batch["id"]):
        state = target[item["dish_id"]]
        if state == "QUEUED":
            continue
        version = orders.change_item(db, item["id"], "cook", item["state_version"], "", kitchen_id)["state_version"]
        if state == "COOKING":
            continue
        version = orders.change_item(db, item["id"], "ready", version, "", kitchen_id)["state_version"]
        if state == "SERVED":
            orders.change_item(db, item["id"], "serve", version, "", staff_id)
    return sid


def snapshot(db, table, sid, prepared):
    state = orders.visit_state(db, sid)
    return {
        "餐桌": table["display_name"],
        "桌号": table["table_code"],
        "餐次": sid,
        "准备": "新建演示餐次" if prepared else "继续当前餐次",
        "菜品": [{"菜名": item["name"], "进度": STATES.get(item["kitchen_state"], item["kitchen_state"])}
               for batch in state["batches"] if batch["status"] == "CONFIRMED" for item in batch["items"]],
        "待处理服务": sum(request["status"] == "PENDING" for request in state["requests"]),
        "已下单应付": f"¥{state['bill']['payable_fen'] / 100:.2f}",
    }


def prepare():
    if os.environ.get("DEMO_MODE") != "1":
        raise SystemExit("请在演示库启用 DEMO_MODE=1 后运行。")
    bootstrap()
    with transaction() as db:
        actors = {row["role"]:row["id"] for row in all_rows(db, """SELECT id,role FROM app_account
            WHERE (username='staff' AND role='STAFF' OR username='kitchen' AND role='KITCHEN') AND is_active""")}
        if not {"STAFF", "KITCHEN"} <= actors.keys():
            raise ValueError("演示前厅和后厨账号需要可用")
        guest_table = demo_table(db, *GUEST_TABLE)
        result = []
        for table_code, display_name, people, dishes, needs_water in SCENARIOS:
            table = demo_table(db, table_code, display_name)
            previous = entry.active_visit(db, table)
            if previous:
                result.append(snapshot(db, table, previous["id"], prepared=False))
                continue
            sid = create_order(db, table, people, dishes, actors["STAFF"], actors["KITCHEN"])
            if needs_water:
                db.execute("INSERT INTO service_request(session_id,request_kind) VALUES (%s,'WATER')", (sid,))
                orders.audit(db, sid, None, "SERVICE_REQUESTED", "service_request", db.lastrowid)
            result.append(snapshot(db, table, sid, prepared=True))
        today = business_day()
        listed = one(db, """SELECT COUNT(*) AS total FROM daily_stock s JOIN dish d ON d.id=s.dish_id
            WHERE s.business_date=%s AND s.is_listed AND s.available_qty>0 AND d.is_active""", (today,))
        return {
            "营业日期": today.isoformat(),
            "有余量的上架菜品": listed["total"],
            "顾客新一餐": "/order?table=" + guest_table["table_code"],
            "演示空桌状态": "用餐中" if entry.active_visit(db, guest_table) else "空桌",
            "前厅": "/staff",
            "后厨": "/kitchen",
            "现有演示餐次": result,
        }


if __name__ == "__main__":
    try:
        print(json.dumps(prepare(), ensure_ascii=False, indent=2))
    except HTTPException as error:
        raise SystemExit(error.detail["message"]) from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
