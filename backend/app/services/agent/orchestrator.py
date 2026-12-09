import json
import logging
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.security import fail
from app.db import all_rows, one, transaction
from app.schemas.contracts import VisitSettings
from app.services import events as live_events
from app.services.menu import evidence_topic, menu_rows, recommendation_context, settings, update_settings, visit
from app.services.orders import audit as audit_log
from app.services.orders import visit_state
from app.services.tastes import SPOKEN, catalog, groups_for_ids

from .config import provider as _default_provider
from .llm_client import model_request as _default_model_request
from .nlu_zh import (
    ALL_RECOMMENDED,
    ARRIVAL,
    CLEAR_CONFIRM_EXPLICIT_RE,
    CLEAR_DRAFT_INTENT_RE,
    CLEAR_EXCLUSION,
    CUISINE_ALIASES,
    DECREMENT_PHRASE,
    DRAFT_UNDO_PHRASE,
    NOTE_CUE_RE,
    ORDINAL,
    REMOVAL_PATTERNS,
    REMOVAL_PHRASE,
    REVERT_PREF,
    SET_PEOPLE,
    TAIL_ORDINAL,
    TASTE_PATTERN,
    asks_extra,
    boundary_reply,
    encode,
    extract_dish_changes,
    extract_modifier_cues,
    faq_reply,
    find_dish_mentions,
    load_json,
    number,
    parse_budget_yuan,
    parse_party_size,
    parse_removed_exclusions,
    requested_actions,
    requested_category,
    resolve_ordinal_positions,
)
from .retrieval import (
    check_prompt_injection,
    detect_ambiguous_dish_query,
    retrieve_relevant_menu,
    summarize_menu_overview,
)
from .tools import PROMPT, TOOLS, Preferences, confirmed_dish_notice, execute, extract_cuisines, food_aliases, preferences

logger = logging.getLogger(__name__)
conversation_locks = [Lock() for _ in range(64)]
stream_workers = ThreadPoolExecutor(max_workers=8)


def _facade():
    return sys.modules.get("app.services.agent")


def history(identity):
    with transaction() as db:
        visit(db, identity["id"])
        rows = all_rows(
            db,
            """SELECT user_text,response_json FROM assistant_turn WHERE guest_id=%s
               AND response_json IS NOT NULL ORDER BY turn_id DESC LIMIT 48""",
            (identity["guest_id"],),
        )
        return [{"text": r["user_text"], "reply": load_json(r["response_json"], {})} for r in reversed(rows)]


def offered(response, context):
    for effect in response.get("effects", []):
        result = effect.get("result")
        if effect["tool"] == "recommend_table" and result and result.get("context") == context:
            return result["options"]
        if effect["tool"] == "search_menu" and result and effect.get("context") == context:
            return result
        if effect["tool"] == "clarify_selection" and result and result.get("options"):
            return result["options"]
    return []


def last_plan(prior, context):
    for turn in reversed(prior):
        for effect in turn["reply"].get("effects", []):
            result = effect.get("result")
            if effect["tool"] == "recommend_table" and result and result.get("context") == context:
                return result
    return None


def snapshot_preferences(db, sid):
    session = visit(db, sid)
    current = settings(db, sid)
    return {
        "guest_count": session["guest_count"],
        "budget_fen": session["budget_fen"],
        "dining_context": session["dining_context"] or "",
        "preferred_cuisine": session["preferred_cuisine"],
        "avoid_spicy": bool(session["avoid_spicy"]),
        "taste_ids": current["taste_ids"],
        "exclusions": current["exclusions"],
    }


def apply_current_request(db, sid, text, dishes):
    if REVERT_PREF.search(text):
        previous_pref = None
        rows = all_rows(
            db,
            """SELECT effects_json FROM assistant_turn t JOIN session_guest g ON g.id=t.guest_id
               WHERE g.session_id=%s AND t.effects_json IS NOT NULL ORDER BY t.turn_id DESC LIMIT 30""",
            (sid,),
        )
        skips = 0
        for r in rows:
            for item in load_json(r["effects_json"], []):
                if item.get("tool") != "_input_checkpoint":
                    continue
                if item.get("is_pref_revert"):
                    skips += 1
                elif item.get("before_settings"):
                    if skips > 0:
                        skips -= 1
                    else:
                        previous_pref = item["before_settings"]
                        break
            if previous_pref:
                break
        if previous_pref:
            db.execute("UPDATE meal_session SET preferred_cuisine=%s WHERE id=%s", (previous_pref["preferred_cuisine"], sid))
            update_settings(
                db,
                sid,
                VisitSettings(
                    guest_count=previous_pref["guest_count"],
                    budget_fen=previous_pref["budget_fen"],
                    dining_context=previous_pref["dining_context"],
                    taste_ids=previous_pref["taste_ids"],
                    avoid_spicy=previous_pref["avoid_spicy"],
                    exclusions=previous_pref["exclusions"],
                ),
            )
            return True

    has_named_dish = bool(find_dish_mentions(text, dishes))
    is_meta_question = bool(re.search(r"为什么|啥意思|什么意思|几折|多少钱", text))
    qa_inquiry = bool(
        re.search(
            r"什么区别|对比|比较|介绍|讲讲|讲解|说说|怎么[做吃选搭配]|适合.*吗|能不能|可以吗|可不可以|还能|能吃吗|含.*吗|有哪些.*(?:含|可|不)|照常|哪怕|即使|虽然.*(?:但是|还是|不过)|就算|除了.*还有|先看看|看一眼",
            text,
        )
    )
    wants_food = bool(re.search(r"口味|偏好|喜欢|想|要|推荐|搭配|换|改|来|给我|看看|有什么|有哪些|加|多一点|配点|吃什么|随意|随便", text))
    clear_cuisine = bool(re.search(r"(?:不限|不限制|不用限定|不挑|随便|任意|所有)菜系|菜系(?:不限|随便)|(?:跨|混搭)菜系", text))
    cuisines = {r["name"]: r["name"] for r in all_rows(db, "SELECT name FROM cuisine WHERE cuisine_code<>'DRINK'")}
    cuisines.update(CUISINE_ALIASES)
    included_cuisines, _ = extract_cuisines(db, text)
    multi_cuisine = len(included_cuisines) >= 2 or bool(re.search(r"混搭|跨菜系|多菜系|搭配.{0,4}菜系|两.{0,2}菜系", text))
    cuisine = included_cuisines[-1] if len(included_cuisines) == 1 else None
    pure_question_about_cuisine = bool(re.search(r"(?:有什么|有哪些|怎么|对比|区别|介绍|讲讲|能吃吗|辣吗)\s*[?？]?$", text)) and not re.search(
        r"我要吃|想吃|换成|改成|改吃|就要|就点", text
    )
    cuisine_updated = clear_cuisine or multi_cuisine or (
        cuisine is not None and not has_named_dish and not pure_question_about_cuisine and (wants_food or text.strip("。！ ") in cuisines)
    )

    adding = bool(re.search(r"朋友|家人|对象|同事|有人|客人|宝宝|小孩|儿童|老人|也想|也要|加上|加个|保留|兼顾|两种|分别|顺便", text))
    replacing = not adding and bool(re.search(r"改成|换成|改吃|都改|全桌|现在只|只想|只要|吃腻了|算了|重选|改点|改看|之前.*(?:现在|这次)", text))
    pivot_split = re.split(r"(?:现在|这次|改成|换成|改吃|这回|吃腻了|算了|改点|改看|不过|但是|但|可是|其实)(?=.*?(?:清淡|咸鲜|香辣|酸甜|酱香|甜口|清香|辣|淡|鲜|甜))", text)
    taste_text = pivot_split[-1] if (replacing or len(pivot_split) > 1) else text
    spice_check_text = text if adding else taste_text
    less_spicy = bool(
        re.search(
            r"(?:不喜欢|不爱|不能|不敢|不想|不|不要|别|少|尽量不|不太)(?:太|很|放太多)?吃?辣|不(?:要|吃)(?:麻辣|鲜辣|微辣|酸辣|香辣)|一点辣都(?:不|别)|(?:小孩|宝宝|老人|儿童).*?(?:别太辣|少辣|清淡)",
            spice_check_text,
        )
    )
    neg_prefix = r"(?:不喜欢吃?|不爱吃?|不敢吃?|不能吃?|不想吃?|不吃|不要|少吃?|别放?|别|不是|去掉|去除|删除|取消|不用|免|尽可能不|尽量不|不太|吃腻了)$"
    mentioned = {SPOKEN[m[0]] for m in TASTE_PATTERN.finditer(taste_text) if not re.search(neg_prefix, taste_text[: m.start()])}
    clear_taste = bool(re.search(r"不限口味|不挑口味|随便什么口味|口味(?:都行|随便|不限)|清空口味", text))
    extra_removals = {m[1] for m in re.finditer(r"(清淡|咸鲜|酸甜|酱香|甜口|清香|香辣)(?:口味|标签|菜)?(?:都|也)?吃腻了", text)}
    removed_tastes = {m[1] for pattern in REMOVAL_PATTERNS for m in pattern.finditer(text)} | extra_removals
    if re.search(r"(?:去掉|去除|取消|删除)(?:那个|这个)?(?:辣|辣的|辣味)|把辣的?去掉", text):
        removed_tastes.add("香辣")
    taste_updated = (not has_named_dish or adding) and not is_meta_question and (
        clear_taste or less_spicy or bool(removed_tastes) or (bool(mentioned) and (wants_food or len(mentioned) >= 1 and not ORDINAL.search(text) and not evidence_topic(text)))
    )
    if cuisine_updated:
        new_cuisine = None if (clear_cuisine or multi_cuisine) else cuisine
        db.execute("UPDATE meal_session SET preferred_cuisine=%s WHERE id=%s", (new_cuisine, sid))
    arrival = ARRIVAL.search(text)
    people_added = number(arrival[1]) if arrival else 0
    people_target = parse_party_size(text) if not arrival else None
    people_changed = False
    if people_added:
        session = visit(db, sid)
        if session["guest_count"] + people_added <= 20:
            db.execute("UPDATE meal_session SET guest_count=guest_count+%s WHERE id=%s", (people_added, sid))
            people_changed = True
    elif people_target:
        session = visit(db, sid)
        if 1 <= people_target <= 20 and people_target != session["guest_count"]:
            db.execute("UPDATE meal_session SET guest_count=%s WHERE id=%s", (people_target, sid))
            people_changed = True
    budget_updated = False
    if not is_meta_question and not re.search(r"多少钱|买单|结账|几折", text):
        parsed_budget = parse_budget_yuan(text, visit(db, sid)["guest_count"])
        if parsed_budget is not None and 1 <= parsed_budget <= 10000:
            new_budget_fen = parsed_budget * 100
            if visit(db, sid)["budget_fen"] != new_budget_fen:
                db.execute("UPDATE meal_session SET budget_fen=%s WHERE id=%s", (new_budget_fen, sid))
                budget_updated = True
    if taste_updated:
        groups = catalog(db)
        current = set(groups_for_ids(groups, settings(db, sid)["taste_ids"]))
        session = visit(db, sid)
        spicy_avoid = bool(session["avoid_spicy"])
        if clear_taste:
            chosen, spicy_avoid = set(), False
        elif removed_tastes and not mentioned and not replacing:
            chosen = current - removed_tastes
            if "清淡" in removed_tastes:
                spicy_avoid = False
            if "香辣" in removed_tastes and "清淡" in chosen:
                spicy_avoid = True
        else:
            chosen = (mentioned - removed_tastes) if replacing else (current | mentioned) - removed_tastes
            if less_spicy:
                chosen.add("清淡")
                if not adding and "香辣" not in mentioned:
                    chosen.discard("香辣")
                    spicy_avoid = True
            if "香辣" in chosen:
                spicy_avoid = False
        db.execute("DELETE FROM meal_taste WHERE session_id=%s", (sid,))
        for group in groups:
            if group["name"] in chosen:
                db.execute("INSERT INTO meal_taste VALUES (%s,%s)", (sid, group["id"]))
        db.execute("UPDATE meal_session SET avoid_spicy=%s WHERE id=%s", (spicy_avoid, sid))
    exclusion_cleared = False
    if CLEAR_EXCLUSION.search(text):
        if one(db, "SELECT 1 FROM meal_food_exclusion WHERE session_id=%s LIMIT 1", (sid,)):
            db.execute("DELETE FROM meal_food_exclusion WHERE session_id=%s", (sid,))
            exclusion_cleared = True
    elif removed_codes := parse_removed_exclusions(text, food_aliases(db)):
        placeholders = ",".join(["%s"] * len(removed_codes))
        db.execute(
            f"DELETE e FROM meal_food_exclusion e JOIN food_flag f ON f.id=e.food_flag_id WHERE e.session_id=%s AND f.flag_code IN ({placeholders})",
            (sid, *sorted(removed_codes)),
        )
        exclusion_cleared = db.rowcount > 0
    declared = False
    all_aliases = food_aliases(db)
    for clause in re.split(r"[，。！？；,!;]", text):
        if re.search(r"过敏原|过敏吗|会不会|不过敏|不再|取消|去掉|去除|移除|解除|可以吃|会过敏吗|有没有|有.*吗|照常|哪怕|确认提醒", clause):
            continue
        is_allergy = "过敏" in clause
        is_avoid = not is_allergy and bool(re.search(r"忌口|不能吃|不吃|少吃|不要(?!了)", clause))
        if not is_allergy and not is_avoid:
            continue
        matched_labels = set()
        for label in all_aliases | {"海鲜": ""}:
            if label not in clause:
                continue
            if is_avoid and label in {"豆腐", "豆腐皮", "豆豉", "鸡蛋"}:
                continue
            if is_avoid and any(d["name"] in clause and label in d["name"] for d in dishes) and "忌口" not in clause:
                continue
            matched_labels.add(label)
        if matched_labels:
            if is_allergy:
                preferences(db, sid, Preferences(allergies=sorted(matched_labels)[:12]), False)
            else:
                preferences(db, sid, Preferences(avoids=sorted(matched_labels)[:12]), False)
            declared = True
    changes_guidance = (
        cuisine_updated or taste_updated or declared or exclusion_cleared or people_added or people_changed or budget_updated
    )
    relax_request = bool(re.search(r"照常|哪怕|即使|不管|不限制|放宽|确认(?:知晓)?提醒", text))
    return bool(
        changes_guidance
        and not asks_extra(text)
        and not has_named_dish
        and not qa_inquiry
        and not relax_request
        and not multi_cuisine
        and not requested_actions(text)
        and (declared or exclusion_cleared or not evidence_topic(text))
        and not (ORDINAL.search(text) or TAIL_ORDINAL.search(text) or re.search(r"这道|那道", text))
    )


def _clarify_selection(root, matches, effects):
    """Emit structured clarify_selection options and return the prompt message."""
    if effects is not None:
        effects.append({"tool": "clarify_selection", "result": {"query": root, "options": matches}})
    names = "、".join(m["name"] for m in matches)
    return f"菜单里有几道「{root}」风味菜品（{names}），您更想点哪一道？可直接点击下方菜卡加入餐单，或说「选第1道」。"


def _resolve_evidence_dish(text, ev_clause, dishes, candidates, state, active_plan=None, exclude_dish_id=None):
    """Resolve the dish referenced by an evidence/recipe/stock question across mentions, draft, active plan, or candidates."""
    by_id = {d["id"]: d for d in dishes}
    clause_mentions = [m[2] for m in find_dish_mentions(ev_clause, dishes)]
    if clause_mentions:
        return next((d for d in clause_mentions if d["id"] != exclude_dish_id), clause_mentions[0])
    if "汤" in ev_clause:
        soup_pools = [
            *(d for i in (state or {}).get("draft", {}).get("items", []) if (d := by_id.get(i["dish_id"]))),
            *(d for i in (active_plan or {}).get("items", []) if (d := by_id.get(i.get("dish_id")))),
            *candidates,
        ]
        soup_dish = next(
            (d for d in soup_pools if d["id"] != exclude_dish_id and (d.get("menu_category") == "SOUP" or d.get("meal_slot") == "SOUP" or "汤" in d["name"])),
            None,
        )
        if soup_dish:
            return soup_dish
    ev_positions = resolve_ordinal_positions(ev_clause, len(candidates))
    if ev_positions and len(ev_positions) == 1:
        return candidates[ev_positions[0] - 1]
    if len(candidates) == 1 and any(w in ev_clause for w in ("这道", "刚才")):
        return candidates[0]
    all_mentions = [m[2] for m in find_dish_mentions(text, dishes)]
    if all_mentions and ev_clause == text:
        return next((d for d in all_mentions if d["id"] != exclude_dish_id), all_mentions[0])
    return None


def _record_ai_audit(db, sid, mode, effects, extra_notes=()):
    """Record anonymized AI tool & evidence invocation traces into audit_event without customer chat PII."""
    logged = False
    for effect in effects:
        tool = effect.get("tool")
        if not tool or tool == "_input_checkpoint":
            continue
        res = effect.get("result")
        object_kind, object_id, reason = "meal_session", sid, mode[:40]
        if tool == "search_evidence" and isinstance(res, dict):
            object_kind = "dish"
            object_id = int((res.get("dish") or {}).get("id") or sid)
            ev_list = res.get("evidence") or []
            ref = next((item.get("evidence_ref") for item in ev_list if isinstance(item, dict) and item.get("evidence_ref")), None)
            reason = str(ref or res.get("status") or mode)[:40]
        elif tool == "search_menu":
            rows = res if isinstance(res, list) else []
            if rows and isinstance(rows[0], dict) and rows[0].get("id"):
                object_kind = "dish"
                object_id = int(rows[0]["id"])
            reason = f"{len(rows)}items:{mode}"[:40]
        elif tool == "recommend_table" and isinstance(res, dict):
            reason = f"{res.get('status', 'OK')}:{mode}"[:40]
        elif tool == "suggest_service" and isinstance(res, dict):
            reason = str(res.get("request_kind") or mode)[:40]
        elif tool == "confirm_action" and isinstance(res, dict):
            reason = str(res.get("action") or mode)[:40]
        audit_log(db, sid, None, f"AI_{tool.upper()}"[:48], object_kind, object_id, reason)
        logged = True
    for ev_code, obj_kind, obj_id, reason in extra_notes:
        audit_log(db, sid, None, ev_code[:48], obj_kind, int(obj_id or sid), str(reason)[:40])
        logged = True
    return logged


def fallback(text, dishes, candidates, call, state=None, effects=None, active_plan=None, clear_intent=False, clear_confirmed=False, audit_notes=None):
    mentions = find_dish_mentions(text, dishes)
    dish = mentions[0][2] if mentions else None
    positions = resolve_ordinal_positions(text, len(candidates))
    ordinal = ORDINAL.search(text)
    if positions and len(positions) == 1:
        dish = candidates[positions[0] - 1]
    elif not dish and len(candidates) == 1 and any(word in text for word in ("这道", "刚才")):
        dish = candidates[0]
    service = next(
        (
            label
            for pat, label in (
                (r"加水|加[点些]?水|倒[点些]?水|添[点些]?水|来壶水|加热水|加温水", "加水"),
                (r"公筷", "公筷"),
                (r"儿童椅|宝宝椅", "儿童椅"),
                (r"催菜|催一下", "催菜"),
            )
            if re.search(pat, text)
        ),
        None,
    )
    if service:
        return call("suggest_service", {"service": service})["text"]
    if any(w in text for w in ("上菜了", "进度", "做好了吗", "上了吗", "上了哪些", "还有什么没上")):
        return call("meal_status", {})["text"]

    draft_items = (state or {}).get("draft", {}).get("items", [])
    draft_quantities = {i["dish_id"]: i["quantity"] for i in draft_items}
    by_id = {d["id"]: d for d in dishes}
    has_swap = bool("换" in text and not re.search(r"换一批|换几道|再换|换(?:成|成大|小)份|换(?:成)?(?:热饮|常温|少冰)", text))
    ev_clauses = [
        c.strip()
        for c in re.split(r"[，。！？；,!;]+", text)
        if c.strip() and (evidence_topic(c) or re.search(r"含.*吗|用什么汤底|什么汤底", c))
    ]
    if not ev_clauses and (evidence_topic(text) or (dish and re.search(r"含|有.*吗", text))):
        ev_clauses = [text]

    if has_swap and (dish or positions):
        swap_target = dish
        if positions and len(positions) == 1:
            pos_idx = positions[0] - 1
            if (not swap_target or swap_target["id"] not in draft_quantities) and 0 <= pos_idx < len(draft_items):
                swap_target = by_id.get(draft_items[pos_idx]["dish_id"]) or swap_target
            elif not swap_target and 0 <= pos_idx < len(candidates):
                swap_target = candidates[pos_idx]
        swap_text = ""
        if swap_target and swap_target["id"] in draft_quantities:
            replacement = None
            if target := re.search(r"换(?:成|为)(.*?)(?:[，。！？；]|$)", text):
                before_m = find_dish_mentions(text[: target.start()], dishes)
                after_m = find_dish_mentions(target[1], dishes)
                old = before_m[0][2] if before_m else None
                new = after_m[0][2] if after_m else None
                if old and old["id"] in draft_quantities:
                    swap_target = old
                replacement = new["id"] if new else None
            swap_text = call(
                "edit_draft",
                {
                    "changes": [
                        {
                            "action": "replace",
                            "dish_id": swap_target["id"],
                            "quantity": 1,
                            "replacement_id": replacement,
                            "prefer_light": any(w in text for w in ("淡", "不辣")),
                        }
                    ]
                },
            )["text"]
        elif swap_target:
            alt_search = call("search_menu", {"category": swap_target.get("menu_category", ""), "taste": "清淡" if any(w in text for w in ("淡", "不辣")) else "", "limit": 6})
            alts = [r for r in (alt_search.get("result") or []) if r["id"] != swap_target["id"]]
            alt = alts[0] if alts else None
            swap_text = (
                f"「{swap_target['name']}」暂未加入草稿；同菜位为您找到偏清淡的「{alt['name']}」（¥{alt['price_fen']/100:g}/{alt['serving_unit']}，余量 {alt['available_qty']}），可在下方卡片直接加菜。"
                if alt
                else "请先将要替换的菜品加入草稿，或让我为您按口味重新推荐。"
            )
        if ev_clauses:
            ev_clause = ev_clauses[0]
            ev_dish = _resolve_evidence_dish(text, ev_clause, dishes, candidates, state, active_plan, exclude_dish_id=swap_target["id"] if swap_target else None)
            if ev_dish:
                ev_text = call("search_evidence", {"dish_id": ev_dish["id"], "question": ev_clause[:160]})["text"]
                return f"{swap_text}\n\n{ev_text}" if swap_text else ev_text
            if swap_text:
                return f"{swap_text}\n\n想查哪道汤或菜品的配料/汤底？请输入完整菜名。"
        if swap_text:
            return swap_text

    if ev_clauses and not re.search(r"能点吗|可以点吗|还能|照常|提醒|备注|确认|对比|比较|区别", text):
        ev_clause = ev_clauses[0]
        ev_dish = _resolve_evidence_dish(text, ev_clause, dishes, candidates, state, active_plan) or dish
        if not ev_dish:
            if re.search(r"鱼|虾|蟹|鸡|鸭|鹅|猪|牛|羊|肉|豆腐|汤|面|饭|菜|蛋", text):
                return "今日在售菜单暂未收录您询问的菜品，暂无对应配方或溯源记录；如想查菜单中其他菜品，请输入完整菜名或联系前厅工作人员核实。"
            return "想查哪道菜的配料或来源？可以输入完整菜名。"
        return call("search_evidence", {"dish_id": ev_dish["id"], "question": ev_clause[:160]})["text"]

    if REVERT_PREF.search(text):
        return "当前还没有可撤回的口味或偏好修改。"

    has_clear = clear_intent or (bool(CLEAR_DRAFT_INTENT_RE.search(text)) and not re.search(r"口味|忌口|过敏", text))
    is_clear_confirmed = clear_confirmed or bool(CLEAR_CONFIRM_EXPLICIT_RE.search(text))
    if has_clear:
        if is_clear_confirmed:
            return call("edit_draft", {"changes": [{"action": "clear"}]})["text"]
        if not draft_items:
            return "当前待下单草稿还是空的，无需清空。"
        total_qty = sum(i["quantity"] for i in draft_items)
        names = "、".join(i["name"] for i in draft_items[:4]) + (" 等" if len(draft_items) > 4 else "")
        if effects is not None:
            effects.append({
                "tool": "confirm_action",
                "result": {"action": "clear_draft", "count": total_qty, "names": [i["name"] for i in draft_items[:4]]},
            })
        return f"本桌待下单草稿现有 {total_qty} 份菜品（{names}），清空后将移除未下单菜品（仍可通过「撤销」恢复上一步）。请点击「确认清空草稿」或回复「确认清空草稿」执行。"

    if DRAFT_UNDO_PHRASE.search(text):
        return call("edit_draft", {"changes": [{"action": "undo"}]})["text"]
    last_draft_dish_id = draft_items[-1]["dish_id"] if draft_items else None
    removal_trigger = bool(REMOVAL_PHRASE.search(text))
    if batched := extract_dish_changes(text, dishes, candidates, draft_quantities, last_draft_dish_id=last_draft_dish_id):
        if len(batched) == 1 and batched[0]["action"] == "remove" and state and batched[0]["dish_id"] not in draft_quantities:
            target_dish = next((d for d in dishes if d["id"] == batched[0]["dish_id"]), dish)
            if target_dish:
                if msg := confirmed_dish_notice(state, target_dish["id"], target_dish["name"]):
                    return msg
        edit_outcome = call("edit_draft", {"changes": batched})
        edited_ids = {c["dish_id"] for c in batched if c.get("dish_id")}
        qa_mentions = [m[2] for m in mentions if m[2]["id"] not in edited_ids]
        if qa_mentions and re.search(r"哪个|哪道|辣|区别|对比|比较|含.*吗|介绍|多少钱|怎么样", text):
            search_out = call("search_menu", {"names": [d["name"] for d in qa_mentions[:4]], "include_restricted": True, "limit": 6})
            rows = search_out.get("result") or []
            if rows:
                qa_lines = [
                    f"{r['name']}（{'/'.join(t['name'] for t in r['tastes']) or '鲜醇'}，¥{r['price_fen']/100:g}/{r['serving_unit']}）"
                    for r in rows
                ]
                return f"{edit_outcome['text']} 另附对比参考：{'；'.join(qa_lines)}。"
        return edit_outcome["text"]
    if not dish and not ordinal and not TAIL_ORDINAL.search(text):
        if ambiguous := detect_ambiguous_dish_query(text, dishes):
            return _clarify_selection(ambiguous[0], ambiguous[1], effects)
    qty = re.search(r"([一二两俩三仨四五六七八九十0-9]+)\s*[份杯例碗笼道个]", text[ordinal.end() :] if ordinal else text)
    quantity = number(qty[1]) if qty else 1
    direct_selection = bool(positions) and any(w in text for w in ("点", "要", "选", "来", "减", "删", "去掉", "不要"))
    if dish and (
        direct_selection
        or removal_trigger
        or any(w in text for w in ("加", "放进", "再来", "来一", "点一", "两份", "两杯", "选第", "就第"))
        or re.search(r"[点加来选要][一二两俩三仨四五六七八九十\d]+\s*[份杯例碗笼道个]", text)
    ):
        action = "remove" if removal_trigger else "add"
        if action == "remove" and not qty and not DECREMENT_PHRASE.search(text) and dish["id"] in draft_quantities:
            quantity = min(20, draft_quantities[dish["id"]])
        if action == "remove" and state and dish["id"] not in draft_quantities:
            if msg := confirmed_dish_notice(state, dish["id"], dish["name"]):
                return msg
        mod_cues = extract_modifier_cues(text)
        return call("edit_draft", {"changes": [{"action": action, "dish_id": dish["id"], "quantity": quantity, "modifier_labels": mod_cues}]})["text"]
    if actions := requested_actions(text):
        return call(actions[0], {})["text"]
    if len(mentions) >= 2 and not removal_trigger:
        outcome = call("search_menu", {"names": [m[2]["name"] for m in mentions[:4]], "include_restricted": True, "limit": 6})
        rows = outcome.get("result") or []
        if rows:
            lines = [
                f"• {r['name']}（{r['cuisine']}，¥{r['price_fen']/100:g}/{r['serving_unit']}，口味：{'/'.join(t['name'] for t in r['tastes']) or '鲜醇'}"
                + (f"，⚠️ {r['conflict_warnings'][0]}" if r.get("conflict_warnings") else "")
                + "）"
                for r in rows
            ]
            prefix = "⚠️ 检测到部分菜品与本桌限制存在提醒（见标注），仍照常为您对比并支持确认后点单：\n" if any(r.get("conflict_warnings") for r in rows) else "为您对比这几道菜：\n"
            return prefix + "；".join(lines) + "。可在下方卡片直接查看详情或加入餐单。"
    if dish or asks_extra(text):
        outcome = call("search_menu", {"name": dish["name"] if dish else "", "category": "" if dish else requested_category(text), "include_restricted": True})
        if dish:
            rows = outcome.get("result") or []
            row = next((r for r in rows if r["id"] == dish["id"]), dish)
            tastes = "/".join(t["name"] for t in row.get("tastes", [])) or "家常适口"
            warnings = row.get("conflict_warnings") or []
            note_tip = " ⚠️ 提醒：" + "；".join(str(w) for w in warnings) + "，已照常为您保留展示；若同行确认食用，可点击下方「确认提醒并加入」或备注分开盛放。" if warnings else ""
            return f"「{row['name']}」属于{row['cuisine']}，¥{row['price_fen']/100:g}/{row['serving_unit']}，口味偏{tastes}（今日余量 {row['available_qty']}）。{note_tip}"
        return outcome["text"]
    ingredient_q = re.search(r"(?:含|有什么|哪些|吃点?|来点?|找点?|推荐.{0,6})(海鲜|甲鱼|花生|牛奶|牛乳|豆制品)", text)
    if ingredient_q and re.search(r"有哪些|推荐|看看|什么菜|菜品|想吃", text):
        return call("search_menu", {"ingredient": ingredient_q[1], "include_restricted": True, "limit": 6})["text"]
    people_num = parse_party_size(text)
    budget_yuan = parse_budget_yuan(text, people_num or (state or {}).get("visit", {}).get("guest_count"))
    relax_flag = bool(re.search(r"照常|哪怕|即使|不管|不限制|放宽|含.*(?:推荐|看)|虽然.*(?:还是|仍|也)", text))
    has_cuisine_cue = bool(re.search(r"(?:赣|川|粤|湘|苏|浙|鲁|闽|徽|江西|四川|广东|广式|湖南|江苏|浙江|福建|山东|安徽)菜?|混搭|跨菜系", text))
    if (
        any(w in text for w in ("推荐", "搭配", "一桌", "清淡", "香辣", "酸甜", "咸鲜", "酱香", "甜口", "清香", "过敏", "换一批", "换几道", "再看看", "辣", "下饭", "下酒", "招牌", "实惠", "随便", "便宜"))
        or people_num
        or budget_yuan
        or has_cuisine_cue
        or relax_flag
    ):
        avoids = [r for r in ("海鲜", "花生", "牛乳", "牛奶", "豆制品", "甲鱼", "芒果", "菠萝", "凤梨", "花粉") if r in text and any(w in text for w in ("不吃", "不要", "忌", "过敏")) and not relax_flag]
        if people_num or budget_yuan or avoids:
            call("set_preferences", {"people": people_num, "budget_yuan": budget_yuan, "allergies": avoids if "过敏" in text else [], "avoids": avoids if "过敏" not in text else []})
        return call("recommend_table", {"relax_restrictions": relax_flag})["text"]
    if answer := faq_reply(text, state):
        return answer
    if bound := boundary_reply(text, bool(mentions)):
        ev_code, reason_code, reply_msg = bound
        if audit_notes is not None:
            audit_notes.append((ev_code, "meal_session", (state or {}).get("visit", {}).get("id") or 0, reason_code))
        return reply_msg
    return "你好，今天想吃点什么？说说人数和喜欢的口味，也可以直接告诉我想点哪道菜。"


def respond(identity, body, emit=lambda *_: None):
    guest, sid = identity["guest_id"], identity["id"]
    text = body.text.strip()
    if not text:
        fail(422, "EMPTY_MESSAGE", "请输入想问的内容")
    request_id = body.request_id or uuid4().hex
    key = (guest, request_id)
    with conversation_locks[guest % len(conversation_locks)]:
        with transaction() as db:
            session = visit(db, sid, lock=True)
            db.execute("INSERT IGNORE INTO assistant_turn(guest_id,request_id,user_text) VALUES (%s,%s,%s)", (*key, text))
            row = one(db, "SELECT * FROM assistant_turn WHERE guest_id=%s AND request_id=%s", key)
            if row["user_text"] != text:
                fail(409, "REQUEST_REUSED", "该消息编号已用于其他内容")
            if row["response_json"]:
                return load_json(row["response_json"], {})
            if blocked_reply := check_prompt_injection(text):
                reply = {"text": blocked_reply, "mode": "GUARD", "effects": []}
                db.execute("UPDATE assistant_turn SET response_json=%s WHERE guest_id=%s AND request_id=%s", (encode(reply), *key))
                audit_log(db, sid, None, "AI_GUARD", "meal_session", sid, "PROMPT_GUARD")
                return reply
            dishes = menu_rows(db, session["business_date"], sid)
            saved_effects = load_json(row["effects_json"], [])
            marker = next((e for e in saved_effects if e["tool"] == "_input_checkpoint"), None)
            if marker is None:
                before_settings = snapshot_preferences(db, sid)
                reverted = bool(REVERT_PREF.search(text))
                guided = apply_current_request(db, sid, text, dishes) or bool(re.search(r"按.{0,12}本餐偏好.{0,6}推荐", text))
                after_settings = snapshot_preferences(db, sid)
                marker = {"tool": "_input_checkpoint", "guided": guided, "is_pref_revert": reverted and after_settings != before_settings}
                if after_settings != before_settings and not reverted:
                    marker["before_settings"] = before_settings
                db.execute("UPDATE assistant_turn SET effects_json=%s WHERE guest_id=%s AND request_id=%s", (encode([marker, *saved_effects]), *key))
            guided = marker["guided"]
            state = visit_state(db, sid)
            context = recommendation_context(visit(db, sid), state["visit"])
            dishes = menu_rows(db, session["business_date"], sid)
            taste_names = {r["id"]: r["name"] for r in all_rows(db, "SELECT id,name FROM taste_tag")}
        prior = history(identity)
        effects = [e for e in saved_effects if e["tool"] != "_input_checkpoint"]
        audit_notes = []
        candidates = next(
            (offered(row["reply"], context) for row in reversed(prior) if any(e["tool"] in {"recommend_table", "search_menu", "clarify_selection"} for e in row["reply"].get("effects", []))),
            [],
        )
        draft_stack = []
        for row in prior:
            for e in row["reply"].get("effects", []):
                if e["tool"] in {"edit_draft", "apply_plan"} and e.get("result"):
                    if e["result"].get("is_undo"):
                        if draft_stack:
                            draft_stack.pop()
                    else:
                        draft_stack.append(e["result"])
        previous = draft_stack[-1] if draft_stack else None
        active_plan = last_plan(prior, context)
        actions = requested_actions(text)
        pending_clear_confirm = bool(
            prior
            and any(
                e.get("tool") == "confirm_action" and (e.get("result") or {}).get("action") == "clear_draft"
                for e in prior[-1]["reply"].get("effects", [])
            )
        )
        short_yes = bool(re.fullmatch(r"(?:确认|确定|是的|对|好|好的|好吧|嗯|行|清空|清空吧|清了吧)[。！! ]*", text))
        clear_intent = bool(not actions and ((CLEAR_DRAFT_INTENT_RE.search(text) and not re.search(r"口味|忌口|过敏", text)) or (pending_clear_confirm and short_yes)))
        clear_confirmed = bool(CLEAR_CONFIRM_EXPLICIT_RE.search(text) or (pending_clear_confirm and short_yes))
        more_options = bool(re.search(r"推荐|搭配|还有什么|有什么可选|对比|比较|介绍|照常", text))
        qa_turn = bool(re.search(r"特点|对比|比较|区别|哪个好|哪个不辣|哪道不辣|辣不辣|辣吗|什么味道|偏辣|怎么选|选哪个|能吃吗|可以吃吗|还能|含.*吗|在不在|还有吗|有没有|介绍|了解|先看看|多少钱|什么价|贵不贵", text))
        mentioned_dishes = find_dish_mentions(text, dishes)
        has_dish_qty = bool(mentioned_dishes) and bool(re.search(r"[一二两俩三仨四五六七八九十0-9]+\s*[份杯例碗笼道个]", text))
        draft_dish_ids = {i["dish_id"] for i in state["draft"]["items"]}
        note_mod_edit = bool(
            mentioned_dishes
            and any(m[2]["id"] in draft_dish_ids for m in mentioned_dishes)
            and ("备注" in text or "要求" in text or NOTE_CUE_RE.search(text) or extract_modifier_cues(text))
        )
        explicit_select_cmd = bool(
            has_dish_qty
            or note_mod_edit
            or re.search(
                r"(?:放进|加入|加到|撤销|撤回|点错了|删掉|移除|去掉|换成|换为|改换|换掉|退掉|退菜|不要了|清空|各[来要加点])|(?:帮我|请)?(?:来|点|加|减)[一二两俩三仨四五六七八九十0-9]*[份杯碗例笼道个]",
                text,
            )
        )
        ordinal = ORDINAL.search(text)
        ordinal_positions = resolve_ordinal_positions(text, len(candidates))
        has_pos_ref = bool(ordinal or TAIL_ORDINAL.search(text))
        ambiguous_query = detect_ambiguous_dish_query(text, dishes)
        resolved_pick_ref = bool(mentioned_dishes) or bool(candidates and (has_pos_ref or ALL_RECOMMENDED.search(text)))
        selecting = not guided and not ambiguous_query and not (qa_turn and not explicit_select_cmd) and bool(
            (explicit_select_cmd and resolved_pick_ref)
            or (has_pos_ref and candidates and re.search(r"点|加|选|要|换|去掉|不要|减|删|[份杯碗例笼]|都要|只要|改成", text))
            or (candidates and ALL_RECOMMENDED.search(text))
            or DRAFT_UNDO_PHRASE.search(text)
            or clear_intent
            or re.search(r"刚刚加的|上一道|最后一道", text)
        )
        missing_reference = bool(
            ((ordinal and number(ordinal[1]) > len(candidates)) or (TAIL_ORDINAL.search(text) and not candidates))
            and not find_dish_mentions(text, dishes)
        )
        tool_error = None

        def call(name, raw):
            nonlocal tool_error
            if name not in TOOLS or len(effects) >= 8:
                return {"text": "本次无法调用该工具。"}
            if name in {"set_preferences", "edit_draft", "apply_plan", "review_order", "review_checkout"}:
                saved = next((effect for effect in effects if effect["tool"] == name), None)
                if saved:
                    return saved
            if name in {"apply_plan", "review_order", "review_checkout"} and name not in actions:
                return {"text": "顾客本轮没有请求这项操作。"}
            if guided and name == "search_menu":
                name, raw = "recommend_table", {}
            if guided and name == "edit_draft":
                return {"text": "已更新搭配方向。请指明需要增减哪道菜。"}
            if missing_reference and name == "edit_draft":
                return {"text": "请说出要选的菜名，或让我按当前偏好重新推荐。"}
            if selecting and not guided and not more_options and not ambiguous_query and resolved_pick_ref and name == "recommend_table":
                return {"text": "请沿用最近的候选，直接修改草稿。"}
            try:
                args = TOOLS[name][0].model_validate(raw)
                new_taste = not guided and bool(re.search(r"口味.*(?:换|改|想要)|偏爱|想吃.{1,8}一点|喜欢吃", text))
                if name == "set_preferences":
                    if (ARRIVAL.search(text) or not re.search(r"(?:[\d一二两三四五六七八九十]+\s*(?:个)?(?:人|位)|人数)", text)) and not SET_PEOPLE.search(text):
                        args.people = None
                    if not re.search(r"预算|人均", text) and (selecting or not re.search(r"\d+\s*(?:元|块)", text)):
                        args.budget_yuan = None
                    if args.scene and args.scene not in text:
                        args.scene = None
                    if "过敏" not in text or re.search(r"过敏原|过敏吗|不过敏|不再|取消", text):
                        args.allergies = []
                    if not re.search(r"忌口|不吃|不要|不想吃|不喜欢|不能吃|别放", text):
                        args.avoids = []
                    if not new_taste:
                        args.tastes = []
                    if not CLEAR_EXCLUSION.search(text):
                        args.clear_exclusions = False
                    if not any(args.model_dump().values()):
                        return {"text": "本轮未提供新条件，沿用当前设置。"}
                if name == "edit_draft":
                    has_edit_cue = (
                        any(
                            w in text
                            for w in (
                                "点", "加", "放进", "换", "去掉", "不要", "撤销", "撤回", "来", "份", "杯", "碗", "笼",
                                "改", "删", "减", "少点", "清空", "清除", "重置", "退", "都要", "备注", "要求", "只要",
                                "确认", "确定", "仍要", "单独", "分开",
                            )
                        )
                        or bool(NOTE_CUE_RE.search(text))
                        or bool(extract_modifier_cues(text))
                    )
                    if not has_edit_cue:
                        return {"text": "请顾客明确要修改哪道菜。"}
                    if any(change.action == "clear" for change in args.changes) and not clear_confirmed:
                        return {"text": "敏感操作拦截：清空整份草稿需顾客二次确认，请先说明草稿现有菜品数并请顾客回复「确认清空草稿」。"}
                    removal_only = bool(REMOVAL_PHRASE.search(text)) and not re.search(
                        r"加|再[点来要]|换成|改为|改点|顺便|多要|只要", text
                    )
                    if removal_only and any(change.action == "add" for change in args.changes):
                        return {"text": "顾客本轮只是撤下菜品，禁止向草稿新增其他菜品；若目标菜已在后厨确认，请引导联系前厅工作人员处理。"}
                    explicit_ack = bool(
                        re.search(
                            r"确认(?:知晓|食用|加入|继续)?提醒|照常(?:点|加|要|加入)|仍要|还是要|知道.{0,8}(?:过敏|忌口).{0,8}(?:仍|还是|照样|继续)|(?:同伴|家人|朋友|别人)(?:可|可以|能)吃",
                            text,
                        )
                    )
                    for change in args.changes:
                        if not explicit_ack:
                            change.acknowledge_conflicts = False
                        elif change.action in {"add", "set", "replace"}:
                            change.acknowledge_conflicts = True
                if name == "edit_draft" and ordinal_positions and not find_dish_mentions(text, dishes):
                    expected_ids = {candidates[pos - 1]["id"] for pos in ordinal_positions}
                    if any(change.action not in {"undo", "clear"} and change.dish_id not in expected_ids for change in args.changes):
                        return {"text": "菜品应与本轮展示的序号一致，请检查后重试。"}
                if name == "recommend_table":
                    emit("status", "正在为本桌搭配推荐…")
                elif name in {"edit_draft", "apply_plan"}:
                    emit("status", "正在更新餐单草稿…")
                elif name in {"review_order", "review_checkout", "search_menu", "search_evidence"}:
                    emit("status", "正在查询实时餐单与资料…")
                with transaction() as db:
                    visit(db, sid, lock=name in {"set_preferences", "edit_draft", "apply_plan"})
                    effect = execute(db, sid, name, args, text, previous, new_taste, active_plan, candidates) | {"tool": name}
                    effects.append(effect)
                    db.execute("UPDATE assistant_turn SET effects_json=%s WHERE guest_id=%s AND request_id=%s", (encode([marker, *effects]), *key))
                return effect
            except (ValidationError, HTTPException) as error:
                message = error.detail["message"] if isinstance(error, HTTPException) else "工具参数不完整，请确认菜品或份数。"
                if name in {"edit_draft", "apply_plan"}:
                    tool_error = message
                return {"text": message}

        facade = _facade()
        provider_fn = getattr(facade, "provider", _default_provider)
        model_req_fn = getattr(facade, "model_request", None)
        config = provider_fn()
        mode = "MODEL" if config else "NOT_CONFIGURED"
        answer = ""
        attendance = bool(re.search(r"[\d一二两三四五六七八九十]+\s*(?:个)?[人位]|人数", text))
        budget_mentioned = bool(re.search(r"预算|人均|\d+\s*(?:元|块)", text))
        direct_plan = bool((guided and not budget_mentioned and (not attendance or ARRIVAL.search(text) or SET_PEOPLE.search(text))) or (re.search(r"换一批|再换几道", text) and not asks_extra(text)))
        direct_pick = bool(ordinal_positions and selecting and not actions and not re.search(r"同时|然后|以及|顺便", text) and not evidence_topic(text))
        direct_rollback = bool(not actions and (DRAFT_UNDO_PHRASE.search(text) or clear_intent))
        direct_clarify = bool(ambiguous_query and not ordinal_positions and not actions and not qa_turn and not evidence_topic(text))
        direct_category = bool(asks_extra(text) and not selecting and not guided and not actions and not qa_turn and not re.search(r"为什么|区别|对比|比较|怎么[搭配选]|好不好|建议", text) and not any(d["name"] in text for d in dishes) and not evidence_topic(text))
        direct_boundary = bool(boundary_reply(text, bool(mentioned_dishes)))
        direct_service = bool(not guided and re.search(r"加水|加[点些]?水|倒[点些]?水|添[点些]?水|来壶水|加热水|加温水|公筷|儿童椅|宝宝椅|催菜|催一下", text))
        direct_action = bool((actions and not guided and not selecting) or direct_plan or direct_pick or direct_rollback or direct_clarify or direct_category or direct_boundary or direct_service)
        if config and direct_action:
            mode = "TOOL"
        if config and not direct_action:
            emit("status", "正在理解本桌需求…")
            messages = [{"role": "system", "content": PROMPT}]
            for message in prior[-8:]:
                messages.extend([{"role": "user", "content": message["text"]}, {"role": "assistant", "content": message["reply"]["text"]}])
            confirmed_orders = [
                {
                    "dish_id": item["dish_id"],
                    "name": item["name"],
                    "quantity": item["quantity"],
                    "kitchen_state": item["kitchen_state"],
                }
                for batch in state.get("batches", [])
                if batch.get("status") == "CONFIRMED"
                for item in batch.get("items", [])
                if item.get("kitchen_state") not in {"CANCELLED", "ABORTED"}
            ]
            brief = {
                "settings": state["visit"],
                "current_tastes": [SPOKEN.get(taste_names[i], taste_names[i]) for i in state["visit"]["taste_ids"] if i in taste_names],
                "draft": state["draft"],
                "confirmed_orders": confirmed_orders,
                "recent_candidates": [{"position": idx + 1, "id": r["id"], "name": r["name"]} for idx, r in enumerate(candidates)],
                "menu_overview": summarize_menu_overview(dishes),
                "menu_focus": retrieve_relevant_menu(text, dishes, state, context, top_k=18),
            }
            messages.append({"role": "system", "content": "当前餐桌状态与按需召回菜单：" + encode(brief)})
            messages.append({"role": "user", "content": text})
            deadline = monotonic() + 30
            try:
                for _ in range(5):
                    if monotonic() >= deadline:
                        break
                    result = model_req_fn(config, messages, deadline, emit) if model_req_fn else _default_model_request(config, messages, deadline, emit, TOOLS)
                    calls = result.get("tool_calls")
                    if not calls:
                        answer = result.get("content") or ""
                        break
                    messages.append({"role": "assistant", "content": result.get("content"), "tool_calls": calls})
                    for tool in calls:
                        try:
                            args = json.loads(tool["function"]["arguments"])
                            outcome = call(tool["function"]["name"], args)
                        except (ValueError, TypeError, KeyError):
                            outcome = {"text": "参数无法读取。"}
                        messages.append({"role": "tool", "tool_call_id": tool["id"], "content": encode(outcome)})
                    emit("reset", None)
            except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                logger.warning("Restaurant model request failed (%s)", type(error).__name__)
            if not answer:
                mode = "FALLBACK"
                emit("reset", None)
        if missing_reference:
            answer = "请说出要选的菜名，或让我按当前偏好重新推荐。"
            emit("reset", None)
        if not answer and direct_clarify:
            answer = _clarify_selection(ambiguous_query[0], ambiguous_query[1], effects)
        if not answer and direct_rollback:
            answer = fallback(text, dishes, candidates, call, state, effects, active_plan=active_plan, clear_intent=clear_intent, clear_confirmed=clear_confirmed, audit_notes=audit_notes)
        if not answer and direct_plan:
            answer = call("recommend_table", {})["text"]
        if not answer:
            if selecting and not missing_reference and not any(e["tool"] in {"edit_draft", "apply_plan"} for e in effects):
                answer = fallback(text, dishes, candidates, call, state, effects, active_plan=active_plan, clear_intent=clear_intent, clear_confirmed=clear_confirmed, audit_notes=audit_notes)
            else:
                answer = effects[-1]["text"] if effects else fallback(text, dishes, candidates, call, state, effects, active_plan=active_plan, clear_intent=clear_intent, clear_confirmed=clear_confirmed, audit_notes=audit_notes)
        elif selecting and not missing_reference and (not actions or actions == ["review_order"]) and not any(e["tool"] in {"edit_draft", "apply_plan"} for e in effects):
            if ordinal_positions or (candidates and ALL_RECOMMENDED.search(text)) or find_dish_mentions(text, dishes):
                sync_msg = fallback(text, dishes, candidates, call, state, effects, active_plan=active_plan, clear_intent=clear_intent, clear_confirmed=clear_confirmed, audit_notes=audit_notes)
                if mode != "MODEL" or not answer.strip():
                    answer = sync_msg
                elif any(e["tool"] in {"edit_draft", "apply_plan"} for e in effects) and sync_msg:
                    draft_header = next((e["text"] for e in reversed(effects) if e["tool"] in {"edit_draft", "apply_plan"}), sync_msg)
                    if draft_header and draft_header not in answer and "加入" not in answer:
                        answer = f"{draft_header}\n\n{answer}"
        for action in actions:
            completed = next((e for e in effects if e["tool"] == action), None)
            outcome = completed or call(action, {})
            answer = outcome["text"]
        category = requested_category(text)
        if category and not actions and not selecting and not effects:
            answer = call("search_menu", {"category": category})["text"]
        if (
            config
            and mode == "MODEL"
            and answer
            and not any(e["tool"] in {"search_menu", "recommend_table", "edit_draft", "apply_plan"} for e in effects)
            and not actions
            and not guided
            and not selecting
            and mentioned_dishes
            and not evidence_topic(text)
        ):
            call("search_menu", {"names": [m[2]["name"] for m in mentioned_dishes[:6]], "include_restricted": True, "limit": 6})
        if tool_error and not any(e["tool"] in {"edit_draft", "apply_plan"} for e in effects):
            answer = tool_error
        edited_effect = next((e for e in reversed(effects) if e["tool"] == "edit_draft" and e.get("result")), None)
        if mode == "MODEL" and edited_effect and len(mentioned_dishes) == 1 and has_dish_qty and not qa_turn:
            md_id = mentioned_dishes[0][2]["id"]
            actual_row = next((r for r in (edited_effect["result"].get("items") or []) if r["dish_id"] == md_id), None)
            if actual_row:
                qty = int(actual_row["quantity"])
                qty_pat = (
                    rf"(?:×\s*{qty}|{qty}\s*[份杯例碗笼道个]|两\s*[份杯例碗笼道个])"
                    if qty == 2
                    else rf"(?:×\s*{qty}|{qty}\s*[份杯例碗笼道个])"
                )
                if not re.search(qty_pat, answer) and edited_effect.get("text"):
                    answer = edited_effect["text"]
        plan = next((e for e in reversed(effects) if e["tool"] == "recommend_table"), None)
        requires_plan = guided or bool(re.search(r"换一批|再换几道", text)) and not asks_extra(text)
        if (requires_plan and not plan) or (plan and any(e["tool"] == "set_preferences" for e in effects[effects.index(plan) + 1 :])):
            plan = call("recommend_table", {})
        if (not answer or mode == "TOOL") and plan:
            answer = plan["text"]
            if mode != "MODEL":
                emit("reset", None)
        latest_search = next((e for e in reversed(effects) if e["tool"] == "search_menu"), None)
        mentioned_ids = {m[2]["id"] for m in mentioned_dishes}
        search_matches_mention = bool(
            latest_search
            and mentioned_ids
            and not re.search(r"搭配|整桌|一桌|换一批|再换几道", text)
            and any(isinstance(r, dict) and r.get("id") in mentioned_ids for r in (latest_search.get("result") or []))
        )
        primary = latest_search if search_matches_mention else (plan or latest_search)
        effects = [e for e in effects if e["tool"] not in {"search_menu", "recommend_table"} or e is primary]
        if not audit_notes:
            if bound := boundary_reply(text, bool(mentioned_dishes)):
                audit_notes.append((bound[0], "meal_session", sid, bound[1]))
        reply = {"text": answer, "mode": mode, "effects": effects}
        if effects:
            reply |= {"tool": effects[-1]["tool"], "result": effects[-1].get("result")}
        with transaction() as db:
            visit(db, sid, lock=True)
            db.execute("UPDATE assistant_turn SET response_json=%s WHERE guest_id=%s AND request_id=%s", (encode(reply), *key))
            _record_ai_audit(db, sid, mode, effects, audit_notes)
        if marker.get("before_settings") or marker.get("is_pref_revert") or any(e["tool"] in {"set_preferences", "edit_draft", "apply_plan"} for e in effects):
            live_events.publish("visit", sid)
        return reply


def events(identity, body):
    output = Queue()

    def run():
        try:
            output.put(("result", respond(identity, body, lambda name, data: output.put((name, data)))))
        except HTTPException as error:
            output.put(("error", error.detail))
        except Exception:
            logger.exception("Assistant stream failed")
            output.put(("error", {"message": "助手暂时无法回复，请重试或打开菜单。"}))
        finally:
            output.put((None, None))

    stream_workers.submit(run)
    yield 'event: status\ndata: "正在准备回复"\n\n'
    while True:
        try:
            name, data = output.get(timeout=10)
        except Empty:
            yield 'event: status\ndata: "仍在准备回复"\n\n'
            continue
        if name is None:
            return
        yield f"event: {name}\ndata: {encode(data)}\n\n"
