"""Exercise demo preparation using a fresh, disposable MySQL database."""
import os

from app.db import all_rows, one, transaction
from app.demo_scenario import prepare
from app.schemas.contracts import JoinTable
from app.services import entry, orders, staff


if not os.environ.get("DB_NAME", "").startswith("restaurant_pbl_check_"):
    raise SystemExit("Point DB_NAME at a fresh restaurant_pbl_check_* database.")


first = prepare()
assert first["有余量的上架菜品"] >= 45
assert first["演示空桌状态"] == "空桌"
assert first["顾客新一餐"] == "/order?table=DEMO-GUEST"
floor, bill = first["现有演示餐次"]
assert {item["进度"] for item in floor["菜品"]} == {"待制作", "制作中", "待上菜"}
assert floor["待处理服务"] == 1
assert len(bill["菜品"]) == 2 and {item["进度"] for item in bill["菜品"]} == {"已上菜"}

with transaction() as db:
    assert {row["table_code"] for row in staff.kitchen_rows(db)} == {"DEMO-FLOOR"}
    regular_tables = [row for row in staff.staff_tables(db) if row["table_code"] in {"T01", "T02"}]
    assert len(regular_tables) == 2 and not any(row["session_id"] for row in regular_tables)
    before = all_rows(db, "SELECT business_date,dish_id,available_qty,version_no FROM daily_stock")

again = prepare()
assert [row["餐次"] for row in again["现有演示餐次"]] == [floor["餐次"], bill["餐次"]]
assert all(row["准备"] == "继续当前餐次" for row in again["现有演示餐次"])

with transaction() as db:
    assert before == all_rows(db, "SELECT business_date,dish_id,available_qty,version_no FROM daily_stock")
    guest = entry.join_table(db, JoinTable(table_code="DEMO-GUEST"))
    checkout_table = orders.visit_state(db, bill["餐次"])
    staff_id = one(db, "SELECT id FROM app_account WHERE username='staff'")["id"]
    receipt = orders.close_visit(db, bill["餐次"], checkout_table["visit"]["bill_version"], staff_id, True)
    assert receipt["paid"] and receipt["bill"] == checkout_table["bill"]

renewed = prepare()
assert renewed["演示空桌状态"] == "用餐中"
assert renewed["现有演示餐次"][0]["餐次"] == floor["餐次"]
assert renewed["现有演示餐次"][1]["餐次"] != bill["餐次"]
with transaction() as db:
    assert orders.visit_state(db, guest["session_id"])["visit"]["table_code"] == "DEMO-GUEST"
    assert one(db, "SELECT payable_fen FROM meal_payment WHERE session_id=%s",
               (bill["餐次"],))["payable_fen"] == receipt["bill"]["payable_fen"]
print("Demo tables, kitchen stages, isolated guest, checkout and idempotent preparation passed.")
