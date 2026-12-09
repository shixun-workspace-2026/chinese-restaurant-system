"""Walk through a customer's agent-led meal in an isolated demo database."""

import json
import os
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:18091/api/v1")
PASSWORD = os.environ.get("DEMO_ACCOUNT_PASSWORD", "table-demo-2026")


def api(path, method="GET", *, token=None, data=None, status=200):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = "application/json"
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    request = Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            code, result = response.status, json.load(response)
    except HTTPError as response:
        code, result = response.code, json.load(response)
    assert code == status, (method, path, code, result)
    return result


def login(account):
    return api("/auth/login", "POST", data={"username": account, "password": PASSWORD})["token"]


def ask(guest, text, request_id=None):
    response = api("/guest/assistant", "POST", token=guest,
                   data={"text": text, "request_id": request_id or uuid4().hex})
    assert response["mode"] != "MODEL", "Run this scenario with the model disabled"
    assert response["text"].strip() and isinstance(response["effects"], list), response
    return response


def effect(response, tool):
    matches = [item["result"] for item in response["effects"] if item["tool"] == tool]
    assert len(matches) == 1, (tool, response)
    return matches[0]


def plan(guest, text):
    response = ask(guest, text)
    result = effect(response, "recommend_table")
    options = result["options"]
    assert 1 <= len(options) <= 3
    assert len({option["id"] for option in options}) == len(options)
    assert all(option["image_path"] and not option["issue"] for option in options)
    return result


def state(guest):
    return api("/guest/state", token=guest)


def candidate_cards(plan):
    return [(row["id"], row["price_fen"], row["image_path"], row["taste_groups"]) for row in plan["options"]]


def verify():
    address = urlsplit(BASE_URL)
    if address.hostname not in {"127.0.0.1", "localhost", "::1"} or address.port in {18090, 5178}:
        raise RuntimeError("Use a separate localhost demo API, not the regular preview")
    assert api("/health")["demo"]
    staff = login("staff")
    kitchen = login("kitchen")
    tables = api("/staff/tables", token=staff)
    table = next((row for row in tables if row["table_code"] == "T01" and not row["session_id"]), None)
    assert table, "The fixture needs a free T01 in the isolated demo database"
    assert not api("/kitchen/queue", token=kitchen)

    opened = api("/staff/tables/T01/open", "POST", data={"guest_count": 4}, token=staff)
    guest = api("/guest/join", "POST", data={"table_code": "T01", "invite": opened["invite"],
                                          "request_id": uuid4().hex})["token"]
    visit_id = state(guest)["visit"]["id"]
    menu = api("/guest/menu", token=guest)
    groups = menu["taste_groups"]
    assert 6 <= len(groups) <= 8, groups
    assert {"清淡", "香辣"} <= {taste["name"] for taste in groups}

    light = plan(guest, "我们四个人，预算 200 元，想吃清淡的")
    assert set(light["taste_coverage"]["requested"]) == {"清淡"}, light["taste_coverage"]
    first_ids = state(guest)["visit"]["taste_ids"]
    mixed_text = "刚来一个朋友想吃香辣的，也加上香辣一起推荐"
    mixed = plan(guest, mixed_text)
    assert set(mixed["taste_coverage"]["requested"]) == {"清淡", "香辣"}, mixed["taste_coverage"]
    assert set(mixed["taste_coverage"]["picked"]) >= {"清淡", "香辣"}, mixed["taste_coverage"]
    assert not mixed["taste_coverage"]["missing"]
    assert set(first_ids) < set(state(guest)["visit"]["taste_ids"])
    assert {group for row in mixed["options"] for group in row.get("taste_groups", [])} >= {"清淡", "香辣"}

    history = api("/guest/assistant", token=guest)
    stored_mixed = effect(next(row["reply"] for row in history if row["text"] == mixed_text), "recommend_table")
    stored_light = effect(next(row["reply"] for row in history if row["text"].startswith("我们四个人")),
                          "recommend_table")
    assert candidate_cards(stored_mixed) == candidate_cards(mixed)
    assert candidate_cards(stored_light) == candidate_cards(light)

    # Retrying the same message must not add two copies of the selected dish.
    selected = mixed["options"][1]
    request_id = uuid4().hex
    addition = ask(guest, "第二道加两份", request_id)
    effect(addition, "edit_draft")
    after_add = state(guest)["draft"]
    assert [(row["dish_id"], row["quantity"]) for row in after_add["items"]] == [(selected["id"], 2)]
    assert ask(guest, "第二道加两份", request_id) == addition
    assert state(guest)["draft"] == after_add
    effect(ask(guest, "撤销刚才的加菜"), "edit_draft")
    assert not state(guest)["draft"]["items"]
    another = plan(guest, "按同样条件换一批")
    assert not {row["id"] for row in another["options"]} <= {row["id"] for row in mixed["options"]}
    assert set(another["taste_coverage"]["picked"]) >= {"清淡", "香辣"}

    current = plan(guest, "现在口味换成清淡，只要清淡的")
    assert set(current["taste_coverage"]["requested"]) == {"清淡"}
    assert state(guest)["visit"]["taste_ids"] == first_ids
    restricted = plan(guest, "我对甲鱼过敏，想吃赣菜，请推荐")
    assert all(row["cuisine"] == "赣菜" and row["dish_code"] != "GAN-05" for row in restricted["options"])
    ask(guest, "来一份甲鱼粉皮")
    assert not state(guest)["draft"]["items"]
    assert {"code": "SOFTSHELL_TURTLE", "kind": "ALLERGY"} in state(guest)["visit"]["exclusions"]
    front = api(f"/staff/visits/{visit_id}", token=staff)
    assert any(note["name"] == "甲鱼" for note in front["diet_notes"])

    refreshed = plan(guest, "不限菜系，按清淡给我搭配一桌")
    assert refreshed["items"], refreshed
    effect(ask(guest, "就按这套搭配"), "apply_plan")
    draft = state(guest)["draft"]
    assert {(row["dish_id"], row["quantity"]) for row in draft["items"]} == {
        (row["dish_id"], row["quantity"]) for row in refreshed["items"]
    }
    late_mix=plan(guest, "朋友也想吃香辣的，清淡的也保留")
    assert set(late_mix["taste_coverage"]["picked"])=={"清淡","香辣"},late_mix["taste_coverage"]
    assert state(guest)["draft"]==draft
    review = effect(ask(guest, "确认下单"), "review_order")
    assert review["can_submit"] and review["draft_id"] == draft["id"]
    assert review["draft_version"] == draft["draft_version"] and review["items"]
    assert not api("/kitchen/queue", token=kitchen), "Chat review must not submit an order"

    confirmed = api("/guest/orders", "POST", token=guest, data={
        "draft_id": review["draft_id"], "draft_version": review["draft_version"], "request_id": uuid4().hex,
    })
    assert confirmed["status"] == "CONFIRMED"
    queue = api("/kitchen/queue", token=kitchen)
    assert len(queue) == len(draft["items"]) and all(item["batch_id"] == confirmed["id"] for item in queue)
    assert next(batch for batch in api(f"/staff/visits/{visit_id}", token=staff)["batches"]
                if batch["id"] == confirmed["id"])["status"] == "CONFIRMED"
    early_checkout = effect(ask(guest, "现在买单"), "review_checkout")
    assert early_checkout["pending_items"] == len(queue)
    attempt = api(f"/staff/visits/{visit_id}/close", "POST", token=staff, status=409,
                  data={"expected_version": state(guest)["visit"]["bill_version"], "payment_confirmed": True})
    assert attempt["code"] == "UNFINISHED_VISIT"

    service_card = effect(ask(guest, "请加水"), "suggest_service")
    assert service_card["request_kind"] == "WATER" and not state(guest)["requests"]
    service_id = api("/guest/services", "POST", token=guest, data={"request_kind": "WATER"})["id"]
    api(f"/staff/services/{service_id}/done", "POST", token=staff, data={"expected_version": 1})

    for item in queue:
        item_id = item["order_item_id"]
        version = item["state_version"]
        for action in ("cook", "ready"):
            result = api(f"/kitchen/items/{item_id}/{action}", "POST", token=kitchen,
                         data={"expected_version": version})
            version = result["state_version"]
        api(f"/staff/items/{item_id}/serve", "POST", token=staff, data={"expected_version": version})

    checkout = effect(ask(guest, "买单"), "review_checkout")
    assert checkout["can_checkout"] and checkout["items"] and not checkout["pending_items"]
    assert checkout["bill"] == state(guest)["bill"] == review["estimated_bill"]
    payment_request = {"request_kind": "CHECKOUT"}
    requested = api("/guest/services", "POST", token=guest, data=payment_request)
    assert api("/guest/services", "POST", token=guest, data=payment_request) == requested
    assert any(row["id"] == requested["id"] and row["request_kind"] == "CHECKOUT" and row["status"] == "PENDING"
               for row in api(f"/staff/visits/{visit_id}", token=staff)["requests"])
    assert not effect(ask(guest, "前台收到结账请求了吗？"), "review_checkout")["can_checkout"]
    packet = {"expected_version": state(guest)["visit"]["bill_version"], "payment_confirmed": True}
    receipt = api(f"/staff/visits/{visit_id}/close", "POST", token=staff, data=packet)
    assert receipt["bill"] == checkout["bill"]
    assert api("/guest/assistant", token=guest, status=401)
    reopened = api("/staff/tables/T01/open", "POST", data={"guest_count": 4}, token=staff)
    new_guest = api("/guest/join", "POST", data={
        "table_code": "T01", "invite": reopened["invite"], "request_id": uuid4().hex,
    })["token"]
    fresh = state(new_guest)
    assert fresh["visit"]["id"] != visit_id and not fresh["visit"]["taste_ids"]
    assert not fresh["visit"]["exclusions"] and fresh["visit"]["preferred_cuisine"] is None
    assert not api("/guest/assistant", token=new_guest) and not fresh["draft"]["items"]

    # Verify negative spicy phrasing, mid-draft multi-taste recommendation, tag removal, preference undo, and service cancel.
    mild_only = plan(new_guest, "我不喜欢吃辣，想吃清淡的")
    assert set(mild_only["taste_coverage"]["requested"]) == {"清淡"}, mild_only["taste_coverage"]
    assert state(new_guest)["visit"]["avoid_spicy"] is True
    effect(ask(new_guest, "第一道来一份"), "edit_draft")
    mid_mixed = plan(new_guest, "中途又有朋友来说想吃香辣的，加上辣的标签推荐")
    assert set(mid_mixed["taste_coverage"]["requested"]) == {"清淡", "香辣"}, mid_mixed["taste_coverage"]
    assert set(mid_mixed["taste_coverage"]["picked"]) == {"清淡", "香辣"}, mid_mixed["taste_coverage"]
    swapped_mixed = plan(new_guest, "按同样条件换一批")
    assert set(swapped_mixed["taste_coverage"]["picked"]) >= {"清淡", "香辣"}, swapped_mixed["taste_coverage"]
    removed_spicy = plan(new_guest, "去掉香辣")
    assert set(removed_spicy["taste_coverage"]["requested"]) == {"清淡"}, removed_spicy["taste_coverage"]
    restored_pref = plan(new_guest, "撤销刚才的口味")
    assert set(restored_pref["taste_coverage"]["requested"]) == {"清淡", "香辣"}, restored_pref["taste_coverage"]
    ask(new_guest, "清空草稿")
    assert state(new_guest)["draft"]["items"]
    ask(new_guest, "确认清空草稿")
    assert not state(new_guest)["draft"]["items"]
    ask(new_guest, "白切鸡来两份")
    assert any(item["quantity"] == 2 for item in state(new_guest)["draft"]["items"])
    ask(new_guest, "白切鸡不要了")
    assert not state(new_guest)["draft"]["items"]
    ask(new_guest, "撤销刚才的操作")
    assert any(item["quantity"] == 2 for item in state(new_guest)["draft"]["items"])
    ask(new_guest, "清空草稿")
    ask(new_guest, "确认清空草稿")
    staples = effect(ask(new_guest, "今天有哪些主食？"), "search_menu")
    assert staples and all(item["menu_category"] == "STAPLE" for item in staples), staples
    ask(new_guest, "麻婆豆腐和五常丝苗米饭各来两份")
    combo_quantities = {row["name"]: row["quantity"] for row in state(new_guest)["draft"]["items"]}
    assert combo_quantities.get("麻婆豆腐") == 2 and combo_quantities.get("五常丝苗米饭") == 2, combo_quantities
    ask(new_guest, "清空草稿")
    ask(new_guest, "确认清空草稿")
    ask(new_guest, "我对花生过敏，先来点清淡的")
    assert {"code": "PEANUT", "kind": "ALLERGY"} in state(new_guest)["visit"]["exclusions"]
    ask(new_guest, "其实花生可以吃，取消花生过敏")
    assert not any(ex["code"] == "PEANUT" for ex in state(new_guest)["visit"]["exclusions"])
    ask(new_guest, "改成 2 个人用餐")
    assert state(new_guest)["visit"]["guest_count"] == 2
    ask(new_guest, "撤销刚才的偏好")
    assert state(new_guest)["visit"]["guest_count"] == 4
    faq = ask(new_guest, "今天怎么打折？")
    assert "8.8" in faq["text"] and "7.9" in faq["text"], faq
    # V2: Q&A-first + multi-cuisine mix + remind-and-recommend + ack draft note
    ask(new_guest, "我想吃赣菜")
    compare = ask(new_guest, "宫保鸡丁和白切鸡有什么区别，对比看看")
    compared_names = {d["name"] for d in (compare.get("result") or []) if isinstance(d, dict)}
    assert "宫保鸡丁" in compared_names and "白切鸡" in compared_names, compare
    mixed_cuisines = ask(new_guest, "我想川菜和粤菜混搭搭配一桌")
    mc_cuisines = {d["cuisine"] for d in (mixed_cuisines.get("result", {}).get("options") or [])}
    assert len(mc_cuisines) >= 2, (mc_cuisines, mixed_cuisines)
    allergy_qa = ask(new_guest, "我对海鲜过敏，但朋友想看看龙井虾仁还能点吗，提醒我后照常推荐")
    assert "提醒" in allergy_qa["text"] and allergy_qa.get("result"), allergy_qa
    ask(new_guest, "我确认知晓提醒，照常点一份龙井虾仁，备注分开盛放")
    shrimp_line = next((i for i in state(new_guest)["draft"]["items"] if "虾" in i["name"]), None)
    assert shrimp_line and shrimp_line.get("conflict_acknowledged") and "分开盛放" in (shrimp_line.get("preparation_note") or ""), shrimp_line
    ask(new_guest, "清空草稿")
    ask(new_guest, "确认清空草稿")
    # V3: Qwen-style compound ordering with per-dish prep notes + unified checkout ledger
    combo_review = ask(new_guest, "麻婆豆腐两份少油微辣和无糖乌龙茶一杯热饮，帮我核对下单")
    combo_draft = state(new_guest)["draft"]["items"]
    notes_by_name = {i["name"]: i.get("preparation_note") or "" for i in combo_draft}
    assert "少油" in notes_by_name.get("麻婆豆腐", "") and "热饮" in notes_by_name.get("无糖乌龙茶", ""), notes_by_name
    rev = effect(combo_review, "review_order")
    assert rev["can_submit"] and any(i["name"] == "麻婆豆腐" and i["quantity"] == 2 for i in rev["items"]), rev
    d_info = state(new_guest)["draft"]
    confirmed = api("/guest/orders", "POST", token=new_guest, data={
        "draft_id": d_info["id"], "draft_version": d_info["draft_version"], "request_id": uuid4().hex,
    })
    assert confirmed["status"] == "CONFIRMED", confirmed
    settle = effect(ask(new_guest, "统一结算"), "review_checkout")
    assert settle["batches"] and settle["items"] and settle["bill"]["payable_fen"] > 0, settle
    for k_item in api("/kitchen/queue", token=kitchen):
        item_id, ver = k_item["order_item_id"], k_item["state_version"]
        for action in ("cook", "ready"):
            ver = api(f"/kitchen/items/{item_id}/{action}", "POST", token=kitchen, data={"expected_version": ver})["state_version"]
        api(f"/staff/items/{item_id}/serve", "POST", token=staff, data={"expected_version": ver})
    assert effect(ask(new_guest, "统一结算"), "review_checkout")["can_checkout"]
    svc = api("/guest/services", "POST", token=new_guest, data={"request_kind": "WATER"})
    api(f"/guest/services/{svc['id']}/cancel", "POST", token=new_guest)
    assert not state(new_guest)["requests"]
    fresh = state(new_guest)
    api(f"/staff/visits/{fresh['visit']['id']}/close", "POST", token=staff,
        data={"expected_version": fresh["visit"]["bill_version"], "payment_confirmed": True})
    print("Agent meal passed: mixed preferences, history, ordinal retry/undo, allergy, review, service, kitchen, checkout.")


if __name__ == "__main__":
    verify()
