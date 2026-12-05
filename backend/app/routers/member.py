from fastapi import APIRouter

from app.core.deps import Member
from app.db import all_rows, one, transaction
from app.schemas.contracts import Preferences
from app.services import billing, menu, orders

router = APIRouter(prefix="/member", tags=["会员"])


@router.get("/profile")
def read_profile(who: Member):
    with transaction() as db:
        account = one(db, "SELECT username,phone FROM app_account WHERE id=%s", (who,))
        tastes = all_rows(db, "SELECT taste_id FROM member_taste WHERE account_id=%s", (who,))
        history = all_rows(
            db,
            """SELECT s.id,s.closed_at,t.display_name FROM meal_session s JOIN dining_table t
               ON s.table_id=t.id WHERE s.member_id=%s AND s.closed_at IS NOT NULL ORDER BY s.closed_at DESC LIMIT 20""",
            (who,),
        )
        for entry in history:
            receipt = billing.paid_bill(db, entry["id"])
            entry["total_fen"] = receipt["payable_fen"] if receipt else int(orders.bill_total(db, entry["id"]))
            entry["bill"] = receipt
            entry["batches"] = [r for r in orders.tracked_batches(db, entry["id"]) if r["status"] == "CONFIRMED"]
        return {"phone": account["phone"] if account else None, "taste_ids": [r["taste_id"] for r in tastes], "history": history}


@router.put("/preferences")
def set_profile(body: Preferences, who: Member):
    with transaction() as db:
        ids = menu.lookup_tastes(db, body.taste_ids)
        db.execute(
            """INSERT INTO member_settings VALUES (%s,CURRENT_TIMESTAMP(3))
               ON DUPLICATE KEY UPDATE preferences_allowed_at=CURRENT_TIMESTAMP(3)""",
            (who,),
        )
        db.execute("DELETE FROM member_taste WHERE account_id=%s", (who,))
        for identity in ids:
            db.execute("INSERT INTO member_taste VALUES (%s,%s)", (who, identity))
    return {"taste_ids": ids}


@router.delete("/preferences")
def clear_profile(who: Member):
    with transaction() as db:
        db.execute("DELETE FROM member_settings WHERE account_id=%s", (who,))
    return {"taste_ids": []}
