from collections import Counter
from time import monotonic

from ortools.sat.python import cp_model

from app.core.security import fail
from app.db import all_rows, one
from app.services.billing import bill_summary, gross_budget_limit
from app.services.menu import menu_rows, recommendation_context, settings, visit
from app.services.orders import batch_items, bill_total, current_draft
from app.services.tastes import catalog, groups_for_ids, named_groups

SLOT_LABEL = {"MEAT":"荤菜", "VEGETABLE":"素菜", "SOUP":"汤"}
SPICY_TASTES = {"麻辣","微辣","鲜辣","酸辣","香辣"}
LIGHT_TASTES = {"清淡","清鲜"}


def taste_score(row, preferred, avoid_spicy, requested=()):
    tastes = row["tastes"]
    groups = named_groups(tastes)
    score = len(set(groups).intersection(requested)) if requested else sum(t["id"] in preferred for t in tastes)
    if avoid_spicy and "香辣" in groups:
        score -= 2
    return score - bool(row.get("diet_matches"))


def prefer_mild(dishes, context):
    selected={t["name"] for row in dishes for t in row["tastes"] if t["id"] in context["taste_ids"]}
    return context["avoid_spicy"] or (bool(selected & LIGHT_TASTES) and not selected & SPICY_TASTES)


def template(people):
    if people == 1:
        return {"MEAT":1, "VEGETABLE":0, "SOUP":0}
    return {"MEAT":max(1,people//2), "VEGETABLE":max(1,people//2), "SOUP":1}


def solve(candidates, counts, fixed, remaining, preferred, keep, deadline, minimize_total=False,
          avoid_spicy=False, requested=()):
    left = deadline-monotonic()
    if left <= 0:
        return "UNKNOWN", []
    model = cp_model.CpModel()
    variables = {r["id"]:model.new_bool_var(f"dish_{r['id']}") for r in candidates}
    extras = []
    for r in candidates:
        quantity = fixed.get(r["id"],1)
        if r["id"] in fixed:
            model.add(variables[r["id"]]==1)
        if r["meal_slot"]=="EXTRA" and r["id"] not in fixed:
            model.add(variables[r["id"]]==0)
        extras.append(r["price_fen"]*quantity*variables[r["id"]])
    for slot, count in counts.items():
        model.add(sum(variables[r["id"]] for r in candidates if r["meal_slot"]==slot)==count)
    if remaining is not None:
        model.add(sum(extras)<=remaining)
    objective=[]
    for rank,r in enumerate(candidates):
        taste=taste_score(r,preferred,avoid_spicy,requested)
        score=500000 if r["id"] in keep else 0
        score+=taste*5000
        score+=min(r["portion_score"] or 1,15)*250 + 150 - rank
        objective.append(variables[r["id"]]*(score*50-r["price_fen"]))
    if len(requested)>1:
        for group in requested:
            matches=[variables[r["id"]] for r in candidates if group in named_groups(r["tastes"])]
            if matches:
                covered=model.new_bool_var("taste_"+group)
                model.add_max_equality(covered,matches)
                objective.append(covered*800_000)
    if minimize_total:
        model.minimize(sum(extras))
    else:
        model.maximize(sum(objective))
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=left
    solver.parameters.num_workers=1
    status=solver.solve(model)
    if status not in (cp_model.FEASIBLE,cp_model.OPTIMAL):
        return solver.status_name(status), []
    result=[]
    for row in candidates:
        if solver.value(variables[row["id"]]):
            result.append({k:row[k] for k in ["id","name","price_fen","image_path","meal_slot"]}
                          | {"dish_id":row["id"],"quantity":fixed.get(row["id"],1)})
    return solver.status_name(status),result


def diverse(rows, requested):
    if len(requested)<2:
        return rows
    front=[]
    covered=set()
    for group in requested:
        if group in covered:
            continue
        match=next((row for row in rows if group in row["taste_groups"]),None)
        if not match and group=="清淡":
            match=next((row for row in rows if "咸鲜" in row["taste_groups"] and "香辣" not in row["taste_groups"]),None)
        if match:
            front.append(match)
            covered.update(match["taste_groups"])
    return front+[row for row in rows if row not in front]


def taste_coverage(rows,requested):
    covered={group for row in rows for group in row["taste_groups"]}
    return {"requested":requested,"picked":[g for g in requested if g in covered],
            "missing":[g for g in requested if g not in covered]}


def item_conflicts(row, session, relaxed_cuisine=None):
    warnings = []
    if row.get("allergy_matches"):
        warnings.append("含过敏原声明：" + "、".join(row["allergy_matches"]))
    if row.get("diet_matches"):
        warnings.append("含本桌忌口：" + "、".join(row["diet_matches"]))
    if session.get("avoid_spicy") and (
        "香辣" in row.get("taste_groups", ()) or any(t["name"] in SPICY_TASTES for t in row.get("tastes", ()))
    ):
        warnings.append("含香辣风味（本桌此前偏好少辣）")
    if relaxed_cuisine and row.get("cuisine") != relaxed_cuisine:
        warnings.append(f"跨菜系推荐（原设 {relaxed_cuisine}）")
    return warnings


def recommend(db, sid, returned_batch_id=None, force_dish_id=None, previous_options=(), prefer_dishes=False,
              query_cuisines=None, query_tastes=None, relax_restrictions=False, exclude_cuisines=None):
    session=visit(db,sid)
    context=recommendation_context(session,settings(db,sid))
    preferences=set(context["taste_ids"])
    all_groups=catalog(db)
    requested=list(dict.fromkeys(query_tastes)) if query_tastes else groups_for_ids(all_groups,preferences)
    if query_tastes:
        override_ids={tid for g in all_groups if g["name"] in query_tastes for tid in g["taste_ids"]}
        preferences=override_ids
    target_cuisines=set(query_cuisines) if query_cuisines else ({context["cuisine"]} if context["cuisine"] else set())
    excluded=set(exclude_cuisines or ())
    if excluded and target_cuisines:
        target_cuisines-=excluded
    confirmed=int(bill_total(db,sid))
    budget=session["budget_fen"]
    remaining=None if budget is None else gross_budget_limit(session,budget)-confirmed
    draft=current_draft(db,sid)
    reference=draft["items"]
    if returned_batch_id:
        batch=one(db,"SELECT id FROM order_batch WHERE id=%s AND session_id=%s AND status='RETURNED'",(returned_batch_id,sid))
        if not batch:
            fail(404,"ORDER_NOT_FOUND","没有找到本桌退回批次")
        reference=batch_items(db,returned_batch_id)
    dishes=menu_rows(db,session["business_date"],sid)
    avoid_spicy=False if (query_tastes and "香辣" in query_tastes) else (False if relax_restrictions else prefer_mild(dishes,context))
    draft_ids={r["dish_id"] for r in draft["items"]}
    def in_cuisine_scope(r):
        if excluded and r["cuisine"] in excluded:
            return False
        if not target_cuisines:
            return True
        return r["cuisine"] in target_cuisines
    def issue_allowed(r):
        if not r["issue"]:
            return True
        return relax_restrictions and r["issue"]=="EXCLUSION_CONFLICT"
    eligible=[r for r in dishes if issue_allowed(r) and (in_cuisine_scope(r) or r["id"] in draft_ids)]
    cuisine_label="、".join(sorted(target_cuisines)) if target_cuisines else None
    by_id={r["id"]:r for r in eligible}
    locked={r["dish_id"]:r["quantity"] for r in draft["items"] if r["dish_id"] in by_id
            and r["quantity"]<=by_id[r["dish_id"]]["available_qty"]}
    keep={r["dish_id"] for r in reference if r["dish_id"] in by_id}
    if force_dish_id:
        if force_dish_id not in by_id:
            fail(409,"DISH_UNAVAILABLE","这道菜当前不能加入搭配")
        locked.setdefault(force_dish_id,1)
    served_slots=all_rows(db,"""SELECT DISTINCT d.id,d.meal_slot FROM order_item i
        JOIN order_batch b ON b.id=i.batch_id JOIN dish d ON d.id=i.dish_id
        WHERE b.session_id=%s AND b.status='CONFIRMED' AND i.kitchen_state NOT IN ('CANCELLED','ABORTED')""",(sid,))
    counted=Counter(r["meal_slot"] for r in served_slots)
    counts={slot:max(0,count-counted[slot]) for slot,count in template(session["guest_count"]).items()}
    for slot,count in Counter(by_id[i]["meal_slot"] for i in locked).items():
        if slot in counts:
            counts[slot]=max(counts[slot],count)
    def rank(r):
        return (r["id"] not in locked, r["id"] not in keep,
                -taste_score(r,preferences,avoid_spicy,requested),r["price_fen"],r["id"])
    def variety(rows):
        return diverse(sorted(rows,key=lambda r:r["id"] in previous_options),requested)
    candidates=sorted(eligible,key=rank)
    if len(candidates)>40:
        needed=[r for slot in (*SLOT_LABEL,"EXTRA")
                for r in diverse([x for x in candidates if x["meal_slot"]==slot],requested)[:8]]
        must={r["id"] for r in needed}|set(locked)|keep
        candidates=sorted(candidates,key=lambda r:(r["id"] not in must,rank(r)))[:40]
    deadline=monotonic()+1
    # Off-scope rows already in the cart may be retained, but never proposed as new picks.
    candidates=[r for r in candidates if in_cuisine_scope(r) or r["id"] in locked]
    status,items=solve(candidates,counts,locked,remaining,preferences,keep,deadline,
                      avoid_spicy=avoid_spicy,requested=requested)
    if status=="INFEASIBLE" and remaining is not None:
        status,items=solve(candidates,counts,locked,None,preferences,keep,deadline,minimize_total=True,
                          avoid_spicy=avoid_spicy,requested=requested)
    next_slot=next((slot for slot,n in counts.items() if n>sum(by_id[i]["meal_slot"]==slot for i in locked)),"EXTRA")
    options=[]
    if items and next_slot!="EXTRA":
        options_ids=[r["id"] for r in variety([r for r in candidates if r["meal_slot"]==next_slot and r["id"] not in locked])]
        for identity in options_ids:
            if len(options)>=3 or monotonic()>=deadline:
                break
            alternative_budget=remaining
            if remaining is not None:
                alternative_budget=max(remaining,sum(i["price_fen"]*i["quantity"] for i in items))
            fixed=locked|{identity:1}
            _,alternative=solve(candidates,counts,fixed,alternative_budget,preferences,keep,deadline,
                                avoid_spicy=avoid_spicy,requested=requested)
            if not alternative and alternative_budget is not None:
                _,alternative=solve(candidates,counts,fixed,None,preferences,keep,deadline,minimize_total=True,
                                    avoid_spicy=avoid_spicy,requested=requested)
            if alternative:
                amount=confirmed+sum(i["price_fen"]*i["quantity"] for i in alternative)
                bill=bill_summary(session,amount)
                options.append(by_id[identity] | {"completion":alternative,
                    "estimated_bill":bill,
                    "over_budget_fen":max(0,bill["payable_fen"]-budget) if budget is not None else 0})
    if status in {"FEASIBLE","OPTIMAL"} and next_slot=="EXTRA":
        total=sum(x["price_fen"]*x["quantity"] for x in items)
        extras=[r for r in candidates if r["meal_slot"]=="EXTRA" and r["id"] not in locked]
        extras.sort(key=lambda r: (max(0,total+r["price_fen"]-remaining) if remaining is not None else 0,rank(r)))
        within=[r for r in extras if remaining is None or total+r["price_fen"]<=remaining]
        extras=within or extras[:3]
        options=[r for category in ("DESSERT","SNACK","DRINK")
                 if (r:=next((x for x in extras if x["menu_category"]==category),None)) is not None]
        if len(options)<3:
            if staple:=next((x for x in extras if x["menu_category"]=="STAPLE" and x not in options),None):
                options.append(staple)
        options.extend(r for r in extras if r not in options)
        options=[r | {"estimated_bill":bill_summary(session,confirmed+total+r["price_fen"])} for r in options[:3]]
    individual_options=not items and not options and next_slot!="EXTRA"
    if individual_options:
        options=variety([r for r in candidates if r["id"] not in locked and r["meal_slot"]!="EXTRA"])[:3]
    missing_requested=bool(requested and len(taste_coverage(options,requested)["picked"])<min(len(requested),3))
    additive=prefer_dishes and bool(requested) and (next_slot=="EXTRA" or len(requested)>1)
    if additive or (len(requested)>1 and missing_requested and next_slot!="EXTRA"):
        previously_served={row["id"] for row in served_slots}
        pool=[r for r in candidates if r["id"] not in locked and r["id"] not in previously_served
              and r["meal_slot"]!="EXTRA"]
        if not pool:
            pool=[r for r in candidates if r["id"] not in locked and r["meal_slot"]!="EXTRA"]
        new_choices=variety(pool)[:3]
        if len(taste_coverage(new_choices,requested)["picked"])>len(taste_coverage(options,requested)["picked"]):
            options=new_choices
            if next_slot=="EXTRA":
                items=[]
        else:
            additive=False
    subtotal=sum(i["price_fen"]*i["quantity"] for i in items)
    before=sum(i["price_fen"]*i["quantity"] for i in reference)
    prior={i["dish_id"]:i for i in reference}
    after={i["dish_id"]:i for i in items}
    changes=[]
    for identity in prior.keys()|after.keys():
        a,b=prior.get(identity),after.get(identity)
        if a and b and (a["price_fen"],a["quantity"])==(b["price_fen"],b["quantity"]):
            continue
        changes.append({"dish_id":identity,"before":a,"after":b})
    relaxed_origin=context["cuisine"] if (relax_restrictions and not query_cuisines) else None
    options=[r | {"conflict_warnings":item_conflicts(r,session,relaxed_origin)} for r in options]
    reminders=list(dict.fromkeys(w for r in options for w in r.get("conflict_warnings",())))
    if additive:
        summary="原餐单已保留。这里按本桌口味挑了几道可以再加的菜。"
    elif individual_options and cuisine_label:
        available_slots=Counter(r["meal_slot"] for r in eligible)
        missing="、".join(label for slot,label in SLOT_LABEL.items() if counts[slot]>available_slots[slot])
        if options:
            shortage=f"还缺合适的{missing}" if missing else "暂时凑不齐整桌"
            summary=f"{cuisine_label}{shortage}。可以先从以下{cuisine_label}里选，也可以告诉我「换个菜系」或「不限菜系」，再一起搭配。"
        else:
            summary=f"目前没有其他符合本桌条件的{cuisine_label}可选。你可以告诉我「换个菜系」或「不限菜系」，查看更多选择。"
    elif individual_options and options:
        summary="目前凑不齐整桌，先帮你挑了几道有货的菜，可以逐道加进餐单。"
    elif options and next_slot=="EXTRA":
        summary="还可以搭配以下甜品、小吃、主食或饮品。" if len(options)==3 else "当前条件下可搭配的餐后品不足三项。"
    elif items:
        summary="可按本餐条件完成搭配。" if len(options)>=3 else "合格候选不足三项，可选已校验结果或继续手点。"
    elif status in {"FEASIBLE","OPTIMAL"}:
        summary="主餐份量已达到本餐模板。当前没有合适的餐后品。"
    elif status=="INFEASIBLE":
        summary="当前余量和过敏条件下暂时凑不齐整桌，可调整人数或手动选菜。"
    else:
        summary="暂时未生成组合，可继续手动点餐。"
    estimated_bill=bill_summary(session,confirmed+subtotal)
    over=max(0,estimated_bill["payable_fen"]-budget) if budget is not None else 0
    if over:
        summary+=f" 预计超过预算 ¥{over/100:g}。"
    if avoid_spicy and any("香辣" in r["taste_groups"] or any(t["name"] in SPICY_TASTES for t in r["tastes"]) for r in options):
        summary+=" 部分候选带辣，口味见菜卡标签。"
    if reminders:
        summary=f"⚠ 提醒：以下菜品涉及本桌限制（{'；'.join(reminders)}），已按您的需要照常为您推荐。"+summary
    coverage=taste_coverage(options,requested)
    if len(requested)>1 and coverage["picked"]:
        summary+=" 这组候选照顾到"+"、".join(coverage["picked"])+"。"
    if coverage["missing"] and options and len(requested)>1:
        summary+=" 这轮候选暂缺"+"、".join(coverage["missing"])+"，可以继续换一批或指定想要的菜类。"
    adoptable=not additive and all(r["dish_id"] in locked for r in draft["items"])
    if items and not adoptable and not additive:
        summary+=" 本桌已有未纳入这次推荐的菜，请单独选择要加或要换的菜。"
    return {"status":status,"items":items,"over_budget_fen":over,"estimated_bill":estimated_bill,"options":options,"next_slot":next_slot,"counts":counts,
            "confirmed_total_fen":confirmed,"suggested_total_fen":subtotal,"difference_fen":subtotal-before,
            "changes":changes if items else [],"draft_id":draft["id"],"draft_version":draft["draft_version"],
            "context":context,"adoptable":adoptable,"taste_coverage":coverage,"reminders":reminders,
            "qa_override":bool(relax_restrictions),"message":summary}
