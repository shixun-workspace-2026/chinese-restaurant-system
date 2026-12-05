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
EXTRA_GUEST_TABLES = (
    ("DEMO-G2", "雅座二桌"),
    ("DEMO-G3", "雅座三桌"),
    ("DEMO-G4", "竹影包厢"),
    ("DEMO-G5", "兰亭雅座"),
    ("DEMO-G6", "荷风靠窗"),
)
HIST_TABLE = ("DEMO-G6", "荷风靠窗")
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
        for code, name in EXTRA_GUEST_TABLES:
            demo_table(db, code, name)
        hist_table = demo_table(db, *HIST_TABLE)
        member = one(db, "SELECT id FROM app_account WHERE username='member' AND role='MEMBER'")
        if member:
            mid = member["id"]
            if not one(db, "SELECT account_id FROM member_settings WHERE account_id=%s", (mid,)):
                db.execute("INSERT INTO member_settings(account_id,preferences_allowed_at) VALUES (%s,CURRENT_TIMESTAMP(3))", (mid,))
                db.execute("""INSERT IGNORE INTO member_taste(account_id,taste_id)
                    SELECT %s,id FROM taste_tag WHERE name IN ('清淡','咸鲜')""", (mid,))
            if not one(db, "SELECT id FROM meal_session WHERE member_id=%s AND closed_at IS NOT NULL LIMIT 1", (mid,)):
                day = business_day()
                db.execute("""INSERT INTO meal_session(table_id,business_date,guest_count,opened_by,member_id,opened_at,closed_at)
                    VALUES (%s,%s,2,%s,%s,DATE_SUB(CURRENT_TIMESTAMP(3), INTERVAL 25 HOUR),DATE_SUB(CURRENT_TIMESTAMP(3), INTERVAL 24 HOUR))""",
                    (hist_table["id"], day, actors["STAFF"], mid))
                hist_sid = db.lastrowid
                db.execute("""INSERT INTO order_batch(session_id,status,request_id,request_digest,submitted_at,decided_by,decided_at)
                    VALUES (%s,'CONFIRMED',%s,UNHEX(SHA2('demo-hist',256)),DATE_SUB(CURRENT_TIMESTAMP(3), INTERVAL 1 DAY),
                    %s,DATE_SUB(CURRENT_TIMESTAMP(3), INTERVAL 1 DAY))""", (hist_sid, "demo-hist-" + str(hist_sid), actors["STAFF"]))
                hist_batch = db.lastrowid
                for idx, code in enumerate(("YUE-01", "YUE-03"), 1):
                    d = one(db, "SELECT id,name,serving_unit,price_fen FROM dish WHERE dish_code=%s", (code,))
                    if d:
                        db.execute("""INSERT INTO order_item(batch_id,line_no,dish_id,dish_name_snapshot,
                            serving_unit_snapshot,price_fen_snapshot,quantity,kitchen_state)
                            VALUES (%s,%s,%s,%s,%s,%s,1,'SERVED')""",
                            (hist_batch, idx, d["id"], d["name"], d["serving_unit"], d["price_fen"]))
                bill_row = one(db, "SELECT COALESCE(SUM(price_fen_snapshot*quantity),0) AS sub FROM order_item WHERE batch_id=%s", (hist_batch,))
                sub = int(bill_row["sub"])
                from app.services.billing import bill_summary
                summary = bill_summary({"member_id": mid, "business_date": day}, sub)
                db.execute("""INSERT INTO meal_payment(session_id,subtotal_fen,discount_fen,payable_fen,rate_percent,discount_kind,collected_by)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (hist_sid, summary["subtotal_fen"], summary["discount_fen"], summary["payable_fen"],
                     summary["rate_percent"], summary["discount_kind"], actors["STAFF"]))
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


def reset_demo():
    if os.environ.get("DEMO_MODE") != "1":
        raise SystemExit("请在演示库启用 DEMO_MODE=1 后运行。")
    bootstrap()
    today = business_day()
    with transaction() as db:
        staff_acc = one(db, "SELECT id FROM app_account WHERE username='staff' AND role='STAFF'")
        staff_id = staff_acc["id"] if staff_acc else None
        active = all_rows(db, "SELECT id,opened_at FROM meal_session WHERE active_table_id IS NOT NULL FOR UPDATE")
        for s in active:
            sid = s["id"]
            db.execute("DELETE FROM meal_food_exclusion WHERE session_id=%s", (sid,))
            db.execute("DELETE FROM meal_taste WHERE session_id=%s", (sid,))
            db.execute("""DELETE i FROM order_item i JOIN order_batch b ON b.id=i.batch_id
                WHERE b.session_id=%s AND b.status='DRAFT'""", (sid,))
            db.execute("DELETE FROM order_batch WHERE session_id=%s AND status='DRAFT'", (sid,))
            db.execute("""UPDATE order_item i JOIN order_batch b ON b.id=i.batch_id
                SET i.kitchen_state='CANCELLED',i.resolution_reason='演示场景重置',
                i.state_version=i.state_version+1,i.state_changed_at=CURRENT_TIMESTAMP(3)
                WHERE b.session_id=%s AND b.status='CONFIRMED'
                AND i.kitchen_state NOT IN ('SERVED','CANCELLED','ABORTED')""", (sid,))
            db.execute("""UPDATE service_request SET status='CANCELLED',resolution_reason='演示场景重置',
                handled_by=%s,handled_at=CURRENT_TIMESTAMP(3) WHERE session_id=%s AND status='PENDING'""", (staff_id, sid))
            db.execute("DELETE t FROM assistant_turn t JOIN session_guest g ON g.id=t.guest_id WHERE g.session_id=%s", (sid,))
            db.execute("UPDATE session_guest SET revoked_at=CURRENT_TIMESTAMP(3) WHERE session_id=%s AND revoked_at IS NULL", (sid,))
            db.execute("""UPDATE meal_session SET closed_at=GREATEST(CURRENT_TIMESTAMP(3), opened_at),
                bill_version=bill_version+1,guest_phone=NULL,budget_fen=NULL,dining_context=NULL,
                preferred_cuisine=NULL,avoid_spicy=FALSE WHERE id=%s""", (sid,))
        db.execute("""UPDATE daily_stock s JOIN dish d ON d.id=s.dish_id
            SET s.available_qty=IF(d.dish_code='ZHE-01',1,12),s.is_listed=1,s.version_no=s.version_no+1
            WHERE s.business_date=%s""", (today,))
    return prepare()


if __name__ == "__main__":
    try:
        print(json.dumps(prepare(), ensure_ascii=False, indent=2))
    except HTTPException as error:
        raise SystemExit(error.detail["message"]) from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
