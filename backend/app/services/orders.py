import hashlib
import json
import re

from pymysql.err import MySQLError

from app.core.security import fail
from app.db import all_rows, one
from app.services.billing import bill_summary, paid_bill
from app.services.menu import (
    allergy_matches,
    diet_matches,
    evidence_reviews,
    food_restrictions,
    item_issue,
    menu_references,
    reference_allergens,
    settings,
    visit,
)
from app.services.tastes import catalog, groups_for_ids

ISSUES = {
    "NOT_LISTED": "菜品已下架",
    "OUT_OF_STOCK": "余量不足，请重新选菜",
    "EXCLUSION_CONFLICT": "菜品涉及本桌已声明的过敏原，请移除或换菜",
    "ALLERGEN_UNVERIFIED": "配料或交叉接触尚待店员核实",
    "PRICE_CHANGED": "价格已变化，请重新确认",
    "STOCK_CHANGED": "门店配方已变化，请重新核对",
    "BUDGET_EXCEEDED": "总价超出本桌预算",
}


def audit(db, sid, actor, event, kind, reference, reason=None):
    db.execute("""INSERT INTO audit_event (actor_id,session_id,event_code,object_kind,object_id,reason_code)
        VALUES (%s,%s,%s,%s,%s,%s)""", (actor, sid, event, kind, reference, reason))


def _clean_user_note(note):
    text = (note or "").strip()
    prev = ""
    while text and text != prev:
        prev = text
        text = re.sub(r"^\[(?:已确认提醒|规格)\][^·｜]*(?:[·｜]\s*|$)", "", text).strip()
    return text


def batch_items(db, batch_id):
    rows = all_rows(db, """SELECT id,dish_id,recipe_id,dish_name_snapshot AS name,
        serving_unit_snapshot AS serving_unit,price_fen_snapshot AS price_fen,quantity,
        stock_version_at_quote,preparation_note,kitchen_state,state_version,resolution_reason
        FROM order_item WHERE batch_id=%s ORDER BY line_no""", (batch_id,))
    mods_by_item = {}
    if rows:
        item_ids = [r["id"] for r in rows]
        placeholders = ",".join(["%s"] * len(item_ids))
        try:
            mod_rows = all_rows(
                db,
                f"""SELECT order_item_id,option_id,group_name_snapshot AS group_name,
                    option_name_snapshot AS option_name,price_delta_fen
                    FROM order_item_modifier WHERE order_item_id IN ({placeholders}) ORDER BY option_id""",
                item_ids,
            )
            for mr in mod_rows:
                mods_by_item.setdefault(mr["order_item_id"], []).append({
                    "option_id": mr["option_id"],
                    "group_name": mr["group_name"],
                    "option_name": mr["option_name"],
                    "price_delta_fen": int(mr["price_delta_fen"]),
                })
        except MySQLError:
            pass
    for item in rows:
        mods = mods_by_item.get(item["id"], [])
        item["modifiers"] = mods
        item["modifier_option_ids"] = [m["option_id"] for m in mods]
        item["modifier_delta_fen"] = sum(m["price_delta_fen"] for m in mods)
        item["conflict_acknowledged"] = "[已确认提醒]" in (item.get("preparation_note") or "")
    return rows


def bill_total(db, sid):
    return one(db, """SELECT COALESCE(SUM(i.price_fen_snapshot*i.quantity),0) AS total FROM order_item i
        JOIN order_batch b ON b.id=i.batch_id WHERE b.session_id=%s AND b.status='CONFIRMED'
        AND i.kitchen_state NOT IN ('CANCELLED','ABORTED')""", (sid,))["total"]


def current_draft(db, sid):
    draft = one(db, "SELECT id,draft_version FROM order_batch WHERE draft_session_id=%s", (sid,))
    if draft:
        return {**draft, "items": batch_items(db, draft["id"])}
    return {"id": None, "draft_version": 0, "items": []}


def tracked_batches(db, sid):
    rows = all_rows(db, """SELECT id,status,created_at,submitted_at,decided_at,return_reason,return_changes
        FROM order_batch WHERE session_id=%s AND status<>'DRAFT' ORDER BY id DESC""", (sid,))
    for row in rows:
        row["items"] = batch_items(db, row["id"])
        row["changes"] = json.loads(row.pop("return_changes") or "[]")
    return rows


def service_requests(db, sid):
    return all_rows(db, """SELECT r.id,r.request_kind,r.status,r.order_item_id,r.created_at,r.handled_at,
        r.resolution_reason,i.dish_name_snapshot AS dish_name FROM service_request r
        LEFT JOIN order_item i ON i.id=r.order_item_id WHERE r.session_id=%s ORDER BY r.id DESC""", (sid,))


def visit_state(db, sid):
    session = visit(db, sid)
    allowed = ["id", "table_code", "display_name", "guest_count", "budget_fen", "dining_context",
               "business_date", "bill_version", "preferred_cuisine", "avoid_spicy"]
    restrictions = food_restrictions(db, sid)
    reviews = evidence_reviews(db) if restrictions else {}
    references = reference_allergens(db,menu_references(db)) if any(r["exclusion_kind"]=="ALLERGY" for r in restrictions) else {}
    draft = current_draft(db, sid)
    batches = tracked_batches(db, sid)
    for item in [*draft["items"], *(item for batch in batches for item in batch["items"])]:
        item["diet_matches"] = diet_matches(item["recipe_id"], restrictions, reviews)
        item["allergy_matches"] = allergy_matches(item["recipe_id"], restrictions, reviews, references.get(item["dish_id"],()))
        item["conflict_acknowledged"] = "[已确认提醒]" in (item.get("preparation_note") or "")
    confirmed = int(bill_total(db, sid))
    draft_amount = sum(item["price_fen"] * item["quantity"] for item in draft["items"])
    identity = {"phone_bound": bool(session["guest_phone"]), "is_member": session["member_id"] is not None,
                "avoid_spicy": bool(session["avoid_spicy"])}
    visit_settings = settings(db, sid)
    identity["taste_groups"] = groups_for_ids(catalog(db), visit_settings["taste_ids"])
    return {
        "visit": {k: session[k] for k in allowed} | visit_settings | identity,
        "diet_notes": restrictions,
        "draft": draft,
        "batches": batches,
        "requests": service_requests(db, sid),
        "confirmed_total_fen": confirmed,
        "bill": bill_summary(session, confirmed),
        "estimated_bill": bill_summary(session, confirmed + draft_amount),
    }


def stock_row(db, day, dish_id, lock=False):
    dish = one(db, """SELECT id,name,serving_unit,price_fen,is_active FROM dish WHERE id=%s"""
               + (" FOR UPDATE" if lock else ""), (dish_id,))
    stock = one(db, """SELECT recipe_id,available_qty,is_listed,version_no FROM daily_stock
        WHERE business_date=%s AND dish_id=%s""" + (" FOR UPDATE" if lock else ""), (day, dish_id))
    return (dish | stock) if dish and stock else None


def compare_quote(db, session, items, lock=False, existing_quote=False, previous_quantities=None):
    day = session["business_date"]
    fresh = {item["dish_id"]: stock_row(db, day, item["dish_id"], lock)
             for item in sorted(items, key=lambda item: item["dish_id"])}
    restrictions = [flag for flag in food_restrictions(db, session["id"]) if flag["exclusion_kind"] == "ALLERGY"]
    reviews = evidence_reviews(db) if restrictions else {}
    references = reference_allergens(db,menu_references(db)) if restrictions else {}
    previous_quantities = previous_quantities or {}
    conflicts = []
    for item in items:
        dish = fresh[item["dish_id"]]
        code = item_issue(dish, item["quantity"])
        acknowledged = (
            bool(item.get("acknowledge_conflicts"))
            or "[已确认提醒]" in (item.get("preparation_note") or "")
            or "[已确认提醒]" in (item.get("note") or "")
        )
        if not code and not acknowledged and item["quantity"] > previous_quantities.get(item["dish_id"],0):
            if allergy_matches(dish["recipe_id"], restrictions, reviews, references.get(item["dish_id"],())):
                code = "EXCLUSION_CONFLICT"
        if not code and existing_quote:
            expected_price = dish["price_fen"] + int(item.get("modifier_delta_fen") or 0)
            if item["price_fen"] != expected_price:
                code = "PRICE_CHANGED"
            elif item["recipe_id"] != dish["recipe_id"]:
                code = "STOCK_CHANGED"
        if code:
            conflicts.append({"dish_id": item["dish_id"], "code": code, "detail": ISSUES[code],
                              "current_price_fen": dish["price_fen"] if dish else None,
                              "available_qty": dish["available_qty"] if dish else 0})
    return fresh, conflicts


def reject_quote(conflicts):
    if conflicts:
        first = conflicts[0]["code"]
        fail(409, first, ISSUES[first], changes=conflicts)


def _resolve_dish_modifiers(db, dish_id, option_ids):
    unique_ids = list(dict.fromkeys(int(x) for x in (option_ids or []) if int(x) > 0))
    if not unique_ids:
        return []
    placeholders = ",".join(["%s"] * len(unique_ids))
    try:
        rows = all_rows(
            db,
            f"""SELECT o.id AS option_id,o.option_name,o.price_delta_fen,
                g.id AS group_id,g.group_name,g.max_select
                FROM dish_modifier_option o JOIN dish_modifier_group g ON g.id=o.group_id
                WHERE g.dish_id=%s AND o.id IN ({placeholders})""",
            (dish_id, *unique_ids),
        )
    except MySQLError:
        fail(422, "INVALID_MODIFIER", "当前环境尚未初始化菜品规格表")
    by_opt = {r["option_id"]: r for r in rows}
    if len(by_opt) != len(unique_ids):
        fail(422, "INVALID_MODIFIER", "所选规格与菜品不匹配")
    counts = {}
    ordered = [by_opt[oid] for oid in unique_ids]
    for opt in ordered:
        gid = opt["group_id"]
        counts[gid] = counts.get(gid, 0) + 1
        if counts[gid] > opt["max_select"]:
            fail(422, "INVALID_MODIFIER", f"规格组「{opt['group_name']}」最多选择 {opt['max_select']} 项")
    return ordered


def save_draft(db, sid, body):
    session = visit(db, sid, lock=True)
    old = current_draft(db, sid)
    if (old["id"], old["draft_version"]) != (body.draft_id, body.draft_version):
        fail(409, "DRAFT_CHANGED", "这桌草稿已更新，请刷新后重试")
    items = [row.model_dump() for row in body.items]
    previous_quantities = {item["dish_id"]:item["quantity"] for item in old["items"]}
    fresh, conflicts = compare_quote(db, session, items, lock=True, previous_quantities=previous_quantities)
    reject_quote(conflicts)
    resolved_mods = {item["dish_id"]: _resolve_dish_modifiers(db, item["dish_id"], item.get("modifier_option_ids")) for item in items}
    restrictions = [flag for flag in food_restrictions(db, sid) if flag["exclusion_kind"] == "ALLERGY"]
    reviews = evidence_reviews(db) if restrictions else {}
    references = reference_allergens(db, menu_references(db)) if restrictions else {}
    batch_id = old["id"]
    if batch_id:
        db.execute("UPDATE order_batch SET draft_version=draft_version+1 WHERE id=%s", (batch_id,))
        db.execute("DELETE FROM order_item WHERE batch_id=%s", (batch_id,))
    else:
        db.execute("INSERT INTO order_batch(session_id) VALUES (%s)", (sid,))
        batch_id = db.lastrowid
    for idx, item in enumerate(items, 1):
        dish = fresh[item["dish_id"]]
        chosen_mods = resolved_mods[item["dish_id"]]
        mod_delta = sum(int(m["price_delta_fen"]) for m in chosen_mods)
        unit_price = dish["price_fen"] + mod_delta
        parts = []
        if item.get("acknowledge_conflicts"):
            matched = allergy_matches(dish["recipe_id"], restrictions, reviews, references.get(item["dish_id"], ()))
            warn_prefix = f"[已确认提醒] 含{'/'.join(matched)}（同行确认食用）" if matched else "[已确认提醒]"
            parts.append(warn_prefix)
        if chosen_mods:
            mod_text = "、".join(
                f"{m['option_name']}(+¥{m['price_delta_fen']/100:g})" if m["price_delta_fen"] > 0 else m["option_name"]
                for m in chosen_mods
            )
            parts.append(f"[规格] {mod_text}")
        clean_user = _clean_user_note(item.get("note"))
        if clean_user:
            parts.append(clean_user)
        note_text = " · ".join(parts)
        db.execute("""INSERT INTO order_item (batch_id,line_no,dish_id,recipe_id,dish_name_snapshot,
            serving_unit_snapshot,price_fen_snapshot,quantity,stock_version_at_quote,preparation_note)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (batch_id, idx, dish["id"], dish["recipe_id"], dish["name"], dish["serving_unit"],
             unit_price, item["quantity"], dish["version_no"], note_text[:240] or None))
        new_item_id = db.lastrowid
        for mod in chosen_mods:
            db.execute(
                """INSERT INTO order_item_modifier (order_item_id,option_id,group_name_snapshot,option_name_snapshot,price_delta_fen)
                   VALUES (%s,%s,%s,%s,%s)""",
                (new_item_id, mod["option_id"], mod["group_name"], mod["option_name"], mod["price_delta_fen"]),
            )
    return current_draft(db, sid)


def submit_draft(db, sid, body, guest_id):
    session = visit(db, sid, lock=True)
    fingerprint = hashlib.sha256(f"{body.draft_id}:{body.draft_version}".encode()).digest()
    prior = one(db, "SELECT id,status,request_digest FROM order_batch WHERE session_id=%s AND request_id=%s",
                (sid, body.request_id))
    if prior:
        if prior["request_digest"] != fingerprint:
            fail(409, "REQUEST_REUSED", "同一请求编号已用于其他草稿")
        return {"id": prior["id"], "status": prior["status"]}
    draft = current_draft(db, sid)
    if (draft["id"], draft["draft_version"]) != (body.draft_id, body.draft_version):
        fail(409, "DRAFT_CHANGED", "这桌草稿已更新，请刷新后重试")
    if not draft["items"]:
        fail(422, "EMPTY_ORDER", "请先选菜")
    _, changes = compare_quote(db, session, draft["items"], lock=True, existing_quote=True)
    reject_quote(changes)
    db.execute("""UPDATE order_batch SET status='SUBMITTED',request_id=%s,request_digest=%s,
        submitted_at=CURRENT_TIMESTAMP(3) WHERE id=%s""", (body.request_id, fingerprint, body.draft_id))
    audit(db, sid, None, "SUBMITTED", "order_batch", body.draft_id)
    return confirm_order(db, body.draft_id, None, guest_id)


def confirm_order(db, batch_id, actor, guest_id=None):
    entry = one(db, "SELECT session_id FROM order_batch WHERE id=%s", (batch_id,))
    if not entry:
        fail(404, "ORDER_NOT_FOUND", "没有找到该批次")
    sid = entry["session_id"]
    session = visit(db, sid, lock=True)
    batch = one(db, "SELECT status,return_reason,return_changes FROM order_batch WHERE id=%s FOR UPDATE", (batch_id,))
    if batch["status"] in {"CONFIRMED", "RETURNED"}:
        return {"id": batch_id, **batch, "changes": json.loads(batch.pop("return_changes") or "[]")}
    if batch["status"] != "SUBMITTED":
        fail(409, "ORDER_NOT_SUBMITTED", "该批菜品尚未提交")
    items = batch_items(db, batch_id)
    _, conflicts = compare_quote(db, session, items, lock=True, existing_quote=True)
    if conflicts:
        reason = conflicts[0]["code"]
        db.execute("""UPDATE order_batch SET status='RETURNED',decided_by=%s,decided_guest_id=%s,decided_at=CURRENT_TIMESTAMP(3),
            return_reason=%s,return_changes=%s WHERE id=%s""",
            (actor, guest_id, reason, json.dumps(conflicts,ensure_ascii=False), batch_id))
        audit(db, sid, actor, "RETURNED", "order_batch", batch_id, reason)
        return {"id": batch_id, "status": "RETURNED", "return_reason": reason, "changes": conflicts}
    for item in sorted(items, key=lambda i: i["dish_id"]):
        db.execute("""UPDATE daily_stock SET available_qty=available_qty-%s,version_no=version_no+1
            WHERE business_date=%s AND dish_id=%s AND is_listed AND available_qty>=%s""",
                   (item["quantity"], session["business_date"], item["dish_id"], item["quantity"]))
        if db.rowcount != 1:
            fail(409, "OUT_OF_STOCK", ISSUES["OUT_OF_STOCK"])
        db.execute("""INSERT INTO order_item_lot (order_item_id,lot_id,ingredient_name_snapshot,lot_code_snapshot,
            origin_label_snapshot,received_on_snapshot,public_label_snapshot)
            SELECT %s,l.id,i.name,l.lot_code,l.origin_label,l.received_on,l.public_label
            FROM daily_stock_lot a JOIN ingredient_lot l ON l.id=a.lot_id
            JOIN ingredient i ON i.id=l.ingredient_id
            WHERE a.business_date=%s AND a.dish_id=%s AND l.review_status='VERIFIED'""",
                   (item["id"], session["business_date"], item["dish_id"]))
        audit(db, sid, actor, "STOCK_DECREMENTED", "dish", item["dish_id"])
    restrictions = food_restrictions(db, sid)
    table_note = "本桌顾客声明 · " + "、".join(x["name"] for x in restrictions) if restrictions else None
    for item in items:
        custom_note = (item.get("preparation_note") or "").strip()
        combined = " ｜ ".join(part for part in (custom_note, table_note) if part)
        db.execute("""UPDATE order_item SET kitchen_state='QUEUED',state_changed_at=CURRENT_TIMESTAMP(3),
            preparation_note=%s WHERE id=%s""", (combined[:240] or None, item["id"]))
    db.execute("""UPDATE order_batch SET status='CONFIRMED',decided_by=%s,decided_guest_id=%s,decided_at=CURRENT_TIMESTAMP(3)
        WHERE id=%s""", (actor, guest_id, batch_id))
    db.execute("UPDATE meal_session SET bill_version=bill_version+1 WHERE id=%s", (sid,))
    audit(db, sid, actor, "CONFIRMED", "order_batch", batch_id)
    return {"id": batch_id, "status": "CONFIRMED", "changes": []}


def change_item(db, item_id, action, version, reason, actor):
    loc = one(db, """SELECT b.session_id FROM order_item i JOIN order_batch b ON b.id=i.batch_id
        WHERE i.id=%s AND b.status='CONFIRMED'""", (item_id,))
    if not loc:
        fail(404, "ITEM_NOT_FOUND", "没有找到该菜行")
    sid = loc["session_id"]
    session = visit(db, sid, lock=True)
    item = one(db, "SELECT dish_id,quantity,kitchen_state,state_version FROM order_item WHERE id=%s FOR UPDATE", (item_id,))
    rules = {"cook": ("QUEUED", "COOKING"), "ready": ("COOKING", "READY"),
             "serve": ("READY", "SERVED"), "cancel": ("QUEUED", "CANCELLED")}
    if action == "abort":
        allowed = item["kitchen_state"] in {"COOKING", "READY"}
        new_state = "ABORTED"
    else:
        old_state, new_state = rules[action]
        allowed = item["kitchen_state"] == old_state
    if not allowed or version != item["state_version"]:
        fail(409, "ITEM_STATE_CHANGED", "菜品状态已变化，请刷新")
    if action in {"cancel", "abort"} and not reason.strip():
        fail(422, "REASON_REQUIRED", "请填写变更原因")
    if action == "cancel":
        stock_row(db, session["business_date"], item["dish_id"], lock=True)
        db.execute("""UPDATE daily_stock SET available_qty=available_qty+%s,version_no=version_no+1
            WHERE business_date=%s AND dish_id=%s""", (item["quantity"], session["business_date"], item["dish_id"]))
        audit(db, sid, actor, "STOCK_RESTORED", "dish", item["dish_id"], "CANCELLED")
    db.execute("""UPDATE order_item SET kitchen_state=%s,state_version=state_version+1,
        resolution_reason=%s,state_changed_at=CURRENT_TIMESTAMP(3) WHERE id=%s""", (new_state, reason or None, item_id))
    if action in {"cancel", "abort"}:
        db.execute("UPDATE meal_session SET bill_version=bill_version+1 WHERE id=%s", (sid,))
    audit(db, sid, actor, new_state, "order_item", item_id)
    return {"id": item_id, "kitchen_state": new_state, "state_version": version + 1}


def closed_bill(sid, bill):
    return {"id": sid, "closed": True, "paid": bill["payable_fen"] > 0,
            "total_fen": bill["subtotal_fen"], "bill": bill}


def close_visit(db, sid, expected_version, actor, payment_confirmed=False):
    session = one(db, "SELECT * FROM meal_session WHERE id=%s FOR UPDATE", (sid,))
    if not session:
        fail(409, "VISIT_CLOSED", "餐桌已关台")
    if session["closed_at"]:
        saved = paid_bill(db, sid)
        if saved:
            return closed_bill(sid, saved)
        fail(409, "VISIT_CLOSED", "餐桌已关台")
    if session["bill_version"] != expected_version:
        fail(409, "BILL_CHANGED", "账单已更新，请重新核对")
    pending = one(db, """SELECT EXISTS(SELECT 1 FROM order_batch WHERE session_id=%s AND status='SUBMITTED')
        OR EXISTS(SELECT 1 FROM order_item i JOIN order_batch b ON i.batch_id=b.id WHERE b.session_id=%s
            AND b.status='CONFIRMED' AND i.kitchen_state IN ('QUEUED','COOKING','READY'))
        OR EXISTS(SELECT 1 FROM service_request WHERE session_id=%s AND status='PENDING'
            AND request_kind<>'CHECKOUT') AS unfinished""", (sid,sid,sid))
    if pending["unfinished"]:
        fail(409, "UNFINISHED_VISIT", "还有未确认菜品、传菜或服务待处理")
    if current_draft(db, sid)["items"]:
        fail(409, "UNSUBMITTED_DRAFT", "本桌还有未提交的菜品草稿")
    bill = bill_summary(session, bill_total(db, sid))
    if bill["payable_fen"]:
        if not payment_confirmed:
            fail(409, "PAYMENT_CONFIRMATION_REQUIRED", "请确认已收款后再关台", bill=bill)
        db.execute("""INSERT INTO meal_payment
            (session_id,subtotal_fen,discount_fen,payable_fen,rate_percent,discount_kind,collected_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (sid, bill["subtotal_fen"], bill["discount_fen"], bill["payable_fen"],
             bill["rate_percent"], bill["discount_kind"], actor))
        audit(db, sid, actor, "PAYMENT_COLLECTED", "meal_session", sid)
    db.execute("""UPDATE service_request SET status='DONE',handled_by=%s,handled_at=CURRENT_TIMESTAMP(3)
        WHERE session_id=%s AND request_kind='CHECKOUT' AND status='PENDING'""",(actor,sid))
    db.execute("DELETE FROM meal_food_exclusion WHERE session_id=%s", (sid,))
    db.execute("DELETE FROM meal_taste WHERE session_id=%s", (sid,))
    db.execute("DELETE FROM order_batch WHERE draft_session_id=%s", (sid,))
    db.execute("""UPDATE order_item i JOIN order_batch b ON i.batch_id=b.id
        SET i.preparation_note=NULL WHERE b.session_id=%s""", (sid,))
    db.execute("DELETE t FROM assistant_turn t JOIN session_guest g ON g.id=t.guest_id WHERE g.session_id=%s", (sid,))
    db.execute("UPDATE session_guest SET revoked_at=CURRENT_TIMESTAMP(3) WHERE session_id=%s", (sid,))
    db.execute("""UPDATE meal_session SET closed_at=CURRENT_TIMESTAMP(3),bill_version=bill_version+1,
        guest_phone=NULL,budget_fen=NULL,dining_context=NULL,preferred_cuisine=NULL,avoid_spicy=FALSE WHERE id=%s""", (sid,))
    audit(db, sid, actor, "CLOSED", "meal_session", sid)
    return closed_bill(sid, bill)
