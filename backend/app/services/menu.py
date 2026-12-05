import re

from pymysql.err import MySQLError

from app.core.security import fail
from app.db import all_rows, one
from app.services.tastes import named_groups


def visit(db, sid, lock=False):
    row = one(db, """SELECT s.*, t.table_code,t.display_name FROM meal_session s
        JOIN dining_table t ON t.id=s.table_id WHERE s.id=%s""" + (" FOR UPDATE" if lock else ""), (sid,))
    if not row or row["closed_at"]:
        fail(409, "VISIT_CLOSED", "餐桌已关台")
    return row


def settings(db, sid):
    tastes = all_rows(db, "SELECT taste_id FROM meal_taste WHERE session_id=%s", (sid,))
    flags = all_rows(db, """SELECT f.flag_code AS code, e.exclusion_kind AS kind FROM meal_food_exclusion e
        JOIN food_flag f ON f.id=e.food_flag_id WHERE e.session_id=%s""", (sid,))
    return {"taste_ids": [x["taste_id"] for x in tastes], "exclusions": flags}


def lookup_tastes(db, ids):
    if not ids:
        return []
    ids = sorted(set(ids))
    rows = all_rows(db, "SELECT id FROM taste_tag WHERE id IN (" + ",".join(["%s"] * len(ids)) + ")", ids)
    if len(rows) != len(ids):
        fail(422, "INVALID_TASTE", "存在无法识别的口味")
    return ids


def flag_ids(db, codes):
    result = {row["flag_code"]: row["id"] for row in all_rows(db, "SELECT id,flag_code FROM food_flag")}
    if unknown := set(codes) - set(result):
        fail(422, "INVALID_INGREDIENT", "存在无法识别的忌口标签", flags=sorted(unknown))
    return result


def update_settings(db, sid, body):
    visit(db,sid,lock=True)
    tastes=lookup_tastes(db,body.taste_ids)
    flags=flag_ids(db,[x.code for x in body.exclusions])
    db.execute("""UPDATE meal_session SET guest_count=%s,budget_fen=%s,dining_context=%s,avoid_spicy=%s WHERE id=%s""",
               (body.guest_count,body.budget_fen,body.dining_context,body.avoid_spicy,sid))
    db.execute("DELETE FROM meal_taste WHERE session_id=%s",(sid,))
    db.execute("DELETE FROM meal_food_exclusion WHERE session_id=%s",(sid,))
    for identity in tastes:
        db.execute("INSERT INTO meal_taste VALUES (%s,%s)",(sid,identity))
    restrictions={x.code:x.kind for x in body.exclusions}
    for code,kind in restrictions.items():
        db.execute("INSERT INTO meal_food_exclusion VALUES (%s,%s,%s)",(sid,flags[code],kind))


def food_restrictions(db, sid):
    return all_rows(db, """SELECT f.id,f.name,f.flag_code AS code,e.exclusion_kind FROM meal_food_exclusion e
        JOIN food_flag f ON f.id=e.food_flag_id WHERE e.session_id=%s""", (sid,))


def item_issue(dish, qty):
    if not dish or not dish["is_active"] or not dish["is_listed"]:
        return "NOT_LISTED"
    if dish["available_qty"] < qty:
        return "OUT_OF_STOCK"
    return None


def diet_matches(recipe_id, restrictions, reviews):
    return [flag["name"] for flag in restrictions
            if reviews.get((recipe_id, flag["id"]), {}).get("ingredient_presence") == "CONTAINS"]


def menu_references(db):
    return {row["dish_id"]:row["summary"].split("。",1)[0].removeprefix("常见主料参考：")
            for row in all_rows(db,"SELECT dish_id,summary FROM knowledge_entry WHERE kind='CULINARY_REFERENCE'")}


def reference_allergens(db,references):
    codes={row["label"]:row["code"] for row in all_rows(db,"""SELECT name AS label,flag_code AS code FROM food_flag
        UNION ALL SELECT a.alias_name,f.flag_code FROM food_flag_alias a JOIN food_flag f ON f.id=a.food_flag_id""")}
    codes.update({"黄鱼":"MARINE_FISH","鱼头":"FISH_UNSPECIFIED","海味":"SEAFOOD_UNSPECIFIED",
                  "鲤鱼":"FRESHWATER_FISH","鳜鱼":"FRESHWATER_FISH","草鱼":"FRESHWATER_FISH","黄鳝":"FRESHWATER_FISH",
                  "臭豆腐":"SOY","毛豆腐":"SOY","豆腐包":"SOY","酱油":"SOY","蛋饺":"EGG"})
    implications={"FISH_UNSPECIFIED":{"FRESHWATER_FISH","MARINE_FISH"},
                  "SEAFOOD_UNSPECIFIED":{"MARINE_FISH","CRUSTACEAN","MOLLUSC","SEA_CUCUMBER"}}
    result={}
    for dish_id,reference in references.items():
        ingredients=re.split(r"、|，",reference)
        flags={codes.get(name.split("（",1)[0].strip()) for name in ingredients}
        result[dish_id]={flag for code in flags if code for flag in implications.get(code,{code})}
    return result


def allergy_matches(recipe_id, restrictions, reviews, reference_flags=()):
    matches = []
    for flag in restrictions:
        if flag["exclusion_kind"] != "ALLERGY":
            continue
        review = reviews.get((recipe_id, flag["id"]), {})
        presence=review.get("ingredient_presence")
        if (presence == "CONTAINS" or review.get("cross_contact") == "POSSIBLE" or
            (presence != "NO_LISTED_INGREDIENT" and flag["code"] in reference_flags)):
            matches.append(flag["name"])
    return matches


def evidence_reviews(db):
    return {(r["recipe_id"], r["food_flag_id"]): r for r in all_rows(db, """SELECT f.*,a.name
        FROM recipe_food_review f JOIN dish_recipe r ON r.id=f.recipe_id
        JOIN food_flag a ON a.id=f.food_flag_id WHERE r.review_status='VERIFIED'""")}


def dish_modifiers(db):
    try:
        groups = all_rows(db, """SELECT g.id AS group_id,g.dish_id,g.group_name,g.is_required,g.max_select,
            o.id AS option_id,o.option_name,o.price_delta_fen,o.is_default
            FROM dish_modifier_group g
            JOIN dish_modifier_option o ON o.group_id=g.id
            ORDER BY g.dish_id,g.display_order,g.id,o.id""")
    except MySQLError:
        return {}
    by_dish = {}
    group_map = {}
    for r in groups:
        d_groups = by_dish.setdefault(r["dish_id"], [])
        g_obj = group_map.get(r["group_id"])
        if g_obj is None:
            g_obj = {
                "id": r["group_id"],
                "group_name": r["group_name"],
                "is_required": bool(r["is_required"]),
                "max_select": r["max_select"],
                "options": [],
            }
            group_map[r["group_id"]] = g_obj
            d_groups.append(g_obj)
        g_obj["options"].append({
            "id": r["option_id"],
            "option_name": r["option_name"],
            "price_delta_fen": int(r["price_delta_fen"]),
            "is_default": bool(r["is_default"]),
        })
    return by_dish


def menu_rows(db, day, sid=None, show_all=False):
    stock = all_rows(db, """SELECT d.id,d.dish_code,d.name,c.name AS cuisine,d.menu_category,d.meal_slot,
        d.price_fen,d.serving_unit,d.portion_score,d.is_active,d.image_path,d.image_license,
        COALESCE(s.available_qty,0) AS available_qty,COALESCE(s.is_listed,0) AS is_listed,
        COALESCE(s.version_no,0) AS version_no,s.recipe_id,s.updated_at AS stock_updated_at
        FROM dish d JOIN cuisine c ON c.id=d.cuisine_id
        LEFT JOIN daily_stock s ON s.dish_id=d.id AND s.business_date=%s
        ORDER BY d.id""", (day,))
    tags_by_dish = {}
    for row in all_rows(db, """SELECT dt.dish_id,t.id,t.name FROM dish_taste dt JOIN taste_tag t
        ON t.id=dt.taste_id ORDER BY dt.dish_id,dt.display_order"""):
        tags_by_dish.setdefault(row["dish_id"], []).append({"id": row["id"], "name": row["name"]})
    refs = menu_references(db)
    recipe_rows = all_rows(db, """SELECT r.recipe_id,i.name FROM recipe_ingredient r JOIN ingredient i ON i.id=r.ingredient_id
        WHERE r.usage_kind='MAIN' ORDER BY r.ingredient_id""")
    main_ingredients = {}
    for component in recipe_rows:
        main_ingredients.setdefault(component['recipe_id'], []).append(component['name'])
    known = evidence_reviews(db)
    modifiers_by_dish = dish_modifiers(db)
    flags = food_restrictions(db, sid) if sid else []
    reference_flags = reference_allergens(db,refs) if any(r["exclusion_kind"]=="ALLERGY" for r in flags) else {}
    for row in stock:
        row["tastes"] = tags_by_dish.get(row["id"], [])
        row["taste_groups"] = named_groups(row["tastes"])
        row["modifier_groups"] = modifiers_by_dish.get(row["id"], [])
        row["issue"] = item_issue(row, 1)
        row["diet_matches"] = diet_matches(row["recipe_id"], flags, known)
        row["allergy_matches"] = allergy_matches(row["recipe_id"], flags, known, reference_flags.get(row["id"],()))
        if row["allergy_matches"] and not row["issue"]:
            row["issue"] = "EXCLUSION_CONFLICT"
        row["allergens"] = sorted({r["name"] for (recipe, _), r in known.items()
                                  if recipe == row["recipe_id"] and r["ingredient_presence"] == "CONTAINS"})
        public_hint = refs.get(row['id'], '')
        row['composition'] = '、'.join(main_ingredients.get(row['recipe_id'], [])[:3]) or public_hint
        row["verified_recipe"] = bool(row["recipe_id"] and any(recipe == row["recipe_id"] for recipe, _ in known))
    if show_all:
        return stock
    return [row for row in stock if row["is_active"] and row["is_listed"]]


def recommendation_context(session, preferences):
    return {
        "cuisine": session["preferred_cuisine"],
        "avoid_spicy": bool(session["avoid_spicy"]),
        "guest_count": session["guest_count"],
        "budget_fen": session["budget_fen"],
        "is_member": session["member_id"] is not None,
        "taste_ids": sorted(preferences["taste_ids"]),
        "exclusions": sorted(preferences["exclusions"], key=lambda x: x["code"]),
    }


def evidence_topic(question):
    if any(word in question for word in ("产地", "到货", "批次", "采购", "来源", "哪里进货")):
        return "LOT_RECORD"
    if any(word in question for word in ("配方", "配料", "过敏", "酱料", "汤底", "食材", "怎么做", "含有", "有没有牛奶", "有没有花生")):
        return "STORE_RECIPE"
    return None


def dish_evidence(db, sid, dish_id, order_item_id=None, question=""):
    session = visit(db, sid)
    historical = None
    if order_item_id:
        historical = one(db, """SELECT i.id,i.dish_id,i.recipe_id FROM order_item i
            JOIN order_batch b ON b.id=i.batch_id
            WHERE i.id=%s AND i.dish_id=%s AND b.session_id=%s AND b.status='CONFIRMED'""",
                         (order_item_id, dish_id, sid))
        if not historical:
            fail(404, "ITEM_NOT_FOUND", "本桌找不到这道已确认菜品")
    dish = one(db, "SELECT id,name FROM dish WHERE id=%s", (dish_id,))
    if not dish:
        fail(404, "DISH_NOT_FOUND", "菜品未找到")
    recipe = historical["recipe_id"] if historical else (
        one(db, "SELECT recipe_id FROM daily_stock WHERE dish_id=%s AND business_date=%s",
            (dish_id, session["business_date"])) or {}).get("recipe_id")
    if historical:
        lots = all_rows(db, """SELECT lot_id,lot_code_snapshot AS lot_code,origin_label_snapshot AS origin_label,
            received_on_snapshot AS received_on,public_label_snapshot AS public_label
            FROM order_item_lot WHERE order_item_id=%s""", (order_item_id,))
    else:
        lots = all_rows(db, """SELECT l.id AS lot_id,l.lot_code,l.origin_label,l.received_on,l.public_label
            FROM daily_stock_lot s JOIN ingredient_lot l ON s.lot_id=l.id
            WHERE s.business_date=%s AND s.dish_id=%s AND l.review_status='VERIFIED'""",
                        (session["business_date"], dish_id))
    lot_ids = [lot.pop("lot_id") for lot in lots]
    lot_filter = " OR lot_id IN (" + ",".join(["%s"] * len(lot_ids)) + ")" if lot_ids else ""
    topic = evidence_topic(question)
    refs = all_rows(db, """SELECT id,title,summary,source_url,evidence_ref,kind FROM knowledge_entry
        WHERE is_customer_visible AND (dish_id=%s OR recipe_id=%s""" + lot_filter + ")",
        (dish_id, recipe, *lot_ids))
    labels = all_rows(db, """SELECT f.id,f.name AS label FROM food_flag f
        UNION ALL SELECT food_flag_id,alias_name FROM food_flag_alias""") if question else []
    mentioned = [r for r in labels if r["label"] in question]
    keywords = {r["label"] for r in mentioned} | {word for word in ("酱料","汤底","到货","产地","配方","做法") if word in question}
    refs.sort(key=lambda r: (r["kind"] == (topic or "STORE_RECIPE"),
                             sum(word in (r["title"]+" "+r["summary"]) for word in keywords),
                             r["kind"] != "CULINARY_REFERENCE",r["id"]), reverse=True)
    refs = refs[:3]
    ingredients = all_rows(db, """SELECT i.name,r.usage_kind FROM recipe_ingredient r
        JOIN ingredient i ON i.id=r.ingredient_id WHERE r.recipe_id=%s""", (recipe,))
    reviews = evidence_reviews(db)
    known = [r["name"] for (rid, _), r in reviews.items()
             if rid == recipe and r["ingredient_presence"] == "CONTAINS"]
    relevant = {r["id"]:r["label"] for r in mentioned}
    ingredient_notes = [{"label":label,"presence":reviews.get((recipe,flag),{}).get("ingredient_presence","UNKNOWN")}
                        for flag,label in relevant.items()]
    has_recipe = any(r["kind"] == "STORE_RECIPE" for r in refs)
    verified = {"LOT_RECORD": bool(lots), "STORE_RECIPE": has_recipe}.get(topic, bool(lots) or has_recipe)
    if ingredient_notes and topic!="LOT_RECORD":
        verified=all(note["presence"]!="UNKNOWN" for note in ingredient_notes)
    return {"dish": dish, "lots": lots, "evidence": refs,
            "ingredients": ingredients, "allergens": known, "ingredient_notes":ingredient_notes,
            "status": "VERIFIED" if verified else "PENDING"}
