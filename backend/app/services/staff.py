from pymysql.err import IntegrityError

from app.core.security import fail
from app.db import all_rows, one
from app.services.menu import flag_ids, visit
from app.services.orders import audit, batch_items, visit_state


def staff_tables(db):
    rows = all_rows(db, """SELECT t.table_code,t.display_name,s.id AS session_id,s.guest_count,
        COALESCE((SELECT COUNT(*) FROM order_batch b WHERE b.session_id=s.id AND b.status='SUBMITTED'),0) AS pending_orders,
        COALESCE((SELECT COUNT(*) FROM service_request r WHERE r.session_id=s.id AND r.status='PENDING'),0) AS pending_requests
        FROM dining_table t LEFT JOIN meal_session s ON s.active_table_id=t.id WHERE t.is_active ORDER BY t.table_code""")
    return rows


def kitchen_rows(db):
    return all_rows(db, """SELECT k.*,t.table_code,t.display_name FROM kitchen_queue k
        JOIN dining_table t ON t.id=k.table_id ORDER BY k.decided_at,k.batch_id,k.order_item_id""")


def change_stock(db, day, dish_id, body, actor):
    if not one(db, "SELECT id FROM dish WHERE id=%s FOR UPDATE", (dish_id,)):
        fail(404, "DISH_NOT_FOUND", "菜品未找到")
    current = one(db, """SELECT version_no FROM daily_stock
        WHERE business_date=%s AND dish_id=%s FOR UPDATE""", (day, dish_id))
    version = current["version_no"] if current else 0
    if version != body.version_no:
        fail(409, "STOCK_CHANGED", "余量已更新，请刷新后重试")
    db.execute("UPDATE dish SET price_fen=%s WHERE id=%s", (body.price_fen, dish_id))
    db.execute("""INSERT INTO daily_stock(business_date,dish_id,available_qty,is_listed)
        VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE available_qty=%s,is_listed=%s,
        version_no=version_no+1""", (day,dish_id,body.available_qty,body.is_listed,
                                      body.available_qty,body.is_listed))
    audit(db,None,actor,"STOCK_UPDATED","dish",dish_id)
    return {"dish_id": dish_id, "version_no": version+1}


def named_ingredient(db, name):
    db.execute("INSERT IGNORE INTO ingredient(name) VALUES (%s)", (name,))
    return one(db, "SELECT id FROM ingredient WHERE name=%s", (name,))["id"]


def new_recipe(db, day, dish_id, body, actor):
    if not one(db, "SELECT id FROM dish WHERE id=%s FOR UPDATE", (dish_id,)):
        fail(404, "DISH_NOT_FOUND", "菜品未找到")
    if not one(db, "SELECT dish_id FROM daily_stock WHERE business_date=%s AND dish_id=%s FOR UPDATE", (day,dish_id)):
        fail(409, "STOCK_REQUIRED", "请先登记该菜今日余量")
    ingredient_names = [(kind, name) for kind,names in (("MAIN",body.ingredients),("SAUCE",body.sauces),("STOCK",body.stocks))
                        for name in sorted({n.strip() for n in names if n.strip()})]
    if not any(kind == "MAIN" for kind,_ in ingredient_names) or any(len(n)>80 for _,n in ingredient_names):
        fail(422,"INVALID_INGREDIENTS","请输入主料，每项食材名称不超过八十字")
    present=set(body.flags)
    controlled=set(body.controlled_flags)
    checked=set(body.checked_flags)|present
    lookup=flag_ids(db, checked|controlled)
    if not controlled <= checked-present:
        fail(422,"INVALID_REVIEW","仅对已核对且配方未列的食材登记交叉接触受控")
    revision=one(db,"SELECT COALESCE(MAX(revision_no),0)+1 AS rev FROM dish_recipe WHERE dish_id=%s",(dish_id,))["rev"]
    db.execute("""INSERT INTO dish_recipe(dish_id,revision_no,review_status,reviewed_by,reviewed_at)
        VALUES (%s,%s,'VERIFIED',%s,CURRENT_TIMESTAMP(3))""", (dish_id,revision,actor))
    recipe=db.lastrowid
    for usage,name in ingredient_names:
        ingredient=named_ingredient(db,name)
        db.execute("INSERT INTO recipe_ingredient VALUES (%s,%s,%s)",(recipe,ingredient,usage))
    db.execute("""INSERT INTO knowledge_entry(kind,recipe_id,title,summary,evidence_ref,is_customer_visible)
        VALUES ('STORE_RECIPE',%s,%s,%s,%s,TRUE)""",
        (recipe,f"门店配方 · 第 {revision} 版",body.public_summary,body.evidence_ref))
    evidence=db.lastrowid
    for code in sorted(checked):
        db.execute("""INSERT INTO recipe_food_review(recipe_id,food_flag_id,ingredient_presence,cross_contact,
            evidence_id,reviewed_by,reviewed_at) VALUES (%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP(3))""",
            (recipe,lookup[code],"CONTAINS" if code in present else "NO_LISTED_INGREDIENT",
             "CONTROLLED" if code in controlled else "UNKNOWN",evidence,actor))
    db.execute("""UPDATE daily_stock SET recipe_id=%s,version_no=version_no+1
        WHERE business_date=%s AND dish_id=%s""",(recipe,day,dish_id))
    audit(db,None,actor,"RECIPE_REVIEWED","dish",dish_id)
    return {"recipe_id":recipe,"revision_no":revision}


def bind_lot(db, day, dish_id, body, actor):
    if not one(db,"SELECT id FROM dish WHERE id=%s FOR UPDATE",(dish_id,)):
        fail(404,"DISH_NOT_FOUND","菜品未找到")
    if not one(db,"SELECT dish_id FROM daily_stock WHERE business_date=%s AND dish_id=%s FOR UPDATE",(day,dish_id)):
        fail(409,"STOCK_REQUIRED","请先登记该菜今日余量")
    ingredient=named_ingredient(db,body.ingredient)
    existing=one(db,"SELECT * FROM ingredient_lot WHERE ingredient_id=%s AND lot_code=%s",(ingredient,body.lot_code))
    if existing:
        if existing["origin_label"]!=body.origin_label or existing["review_status"]!="VERIFIED":
            fail(409,"LOT_ALREADY_EXISTS","批次编号已被使用，请用正确批次编号")
        lot=existing["id"]
    else:
        db.execute("""INSERT INTO ingredient_lot(ingredient_id,lot_code,origin_label,received_on,public_label,
            review_status,reviewed_by,reviewed_at) VALUES (%s,%s,%s,%s,%s,'VERIFIED',%s,CURRENT_TIMESTAMP(3))""",
            (ingredient,body.lot_code,body.origin_label,day,body.public_label,actor))
        lot=db.lastrowid
    if not one(db,"SELECT id FROM knowledge_entry WHERE kind='LOT_RECORD' AND lot_id=%s",(lot,)):
        public_summary = " · ".join(x for x in (
            existing["origin_label"] if existing else body.origin_label,
            existing["public_label"] if existing else body.public_label,
        ) if x)
        db.execute("""INSERT INTO knowledge_entry(kind,lot_id,title,summary,evidence_ref,is_customer_visible)
            VALUES ('LOT_RECORD',%s,'进货批次记录',%s,%s,TRUE)""",(lot,public_summary,body.lot_code))
    db.execute("""DELETE t FROM daily_stock_lot t JOIN ingredient_lot l ON l.id=t.lot_id
        WHERE t.business_date=%s AND t.dish_id=%s AND l.ingredient_id=%s""",(day,dish_id,ingredient))
    db.execute("INSERT INTO daily_stock_lot VALUES (%s,%s,%s)",(day,dish_id,lot))
    db.execute("UPDATE daily_stock SET version_no=version_no+1 WHERE business_date=%s AND dish_id=%s",(day,dish_id))
    audit(db,None,actor,"LOT_BOUND","dish",dish_id)
    return {"lot_id":lot,"lot_code":body.lot_code}


def audit_for_visit(db, sid):
    return all_rows(db, """SELECT a.event_code,a.object_kind,a.object_id,a.reason_code,a.happened_at,u.username AS actor
        FROM audit_event a LEFT JOIN app_account u ON u.id=a.actor_id
        WHERE a.session_id=%s ORDER BY a.id DESC LIMIT 100""",(sid,))
