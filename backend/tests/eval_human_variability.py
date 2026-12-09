"""Human-variability & ordering convenience multi-turn evaluation suite."""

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
    req = Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=35) as resp:
            code, payload = resp.status, json.load(resp)
    except HTTPError as resp:
        code, payload = resp.code, json.load(resp)
    assert code == status, (method, path, code, payload)
    return payload


def ask(guest, text, request_id=None):
    reply = api("/guest/assistant", "POST", token=guest, data={"text": text, "request_id": request_id or uuid4().hex})
    assert reply["text"].strip(), (text, reply)
    return reply


def open_clean_table(staff, guest_count=4):
    tables = api("/staff/tables", token=staff)
    table_code = next(t["table_code"] for t in tables if not t["session_id"])
    opened = api(f"/staff/tables/{table_code}/open", "POST", data={"guest_count": guest_count}, token=staff)
    guest = api("/guest/join", "POST", data={"table_code": table_code, "invite": opened["invite"], "request_id": uuid4().hex})["token"]
    return table_code, guest


def close_table_cleanly(staff, kitchen, guest):
    st = api("/guest/state", token=guest)
    if st["draft"]["items"]:
        ask(guest, "清空草稿")
        ask(guest, "确认清空草稿")
    for item in api("/kitchen/queue", token=kitchen):
        if item["table_code"] == st["visit"]["table_code"]:
            iid, ver = item["order_item_id"], item["state_version"]
            if item["kitchen_state"] == "QUEUED":
                ver = api(f"/kitchen/items/{iid}/cook", "POST", token=kitchen, data={"expected_version": ver})["state_version"]
            if item["kitchen_state"] in {"QUEUED", "COOKING"}:
                ver = api(f"/kitchen/items/{iid}/ready", "POST", token=kitchen, data={"expected_version": ver})["state_version"]
            api(f"/staff/items/{iid}/serve", "POST", token=staff, data={"expected_version": ver})
    visit_info = api("/guest/state", token=guest)["visit"]
    api(f"/staff/visits/{visit_info['id']}/close", "POST", token=staff, data={"expected_version": visit_info["bill_version"], "payment_confirmed": True})


def run_suite():
    address = urlsplit(BASE_URL)
    if address.hostname not in {"127.0.0.1", "localhost", "::1"} or address.port in {18090, 5178}:
        raise RuntimeError("Run human variability suite against isolated test API port, not regular preview")

    staff = api("/auth/login", "POST", data={"username": "staff", "password": PASSWORD})["token"]
    kitchen = api("/auth/login", "POST", data={"username": "kitchen", "password": PASSWORD})["token"]

    # Scenario 1: Disambiguation -> Ordinal selection from clarify_selection -> Set quantity down -> Alias -> Undo -> Clear
    _, g1 = open_clean_table(staff, 4)
    ask(g1, "四个人想吃清淡点")
    clarify = ask(g1, "我要吃豆腐")
    clarify_effect = next((e["result"] for e in clarify["effects"] if e["tool"] == "clarify_selection"), None)
    assert clarify_effect and len(clarify_effect["options"]) >= 2, clarify
    first_tofu = clarify_effect["options"][0]
    ask(g1, "第1个来两份")
    st1 = api("/guest/state", token=g1)
    assert any(i["dish_id"] == first_tofu["id"] and i["quantity"] == 2 for i in st1["draft"]["items"]), st1["draft"]

    ask(g1, f"{first_tofu['name']}只要1份，再加两碗白米饭")
    st1 = api("/guest/state", token=g1)
    qty_by_name = {i["name"]: i["quantity"] for i in st1["draft"]["items"]}
    assert qty_by_name.get(first_tofu["name"]) == 1, qty_by_name
    assert qty_by_name.get("五常丝苗米饭") == 2, qty_by_name

    ask(g1, "刚才点错了，撤回")
    st1 = api("/guest/state", token=g1)
    assert [(i["dish_id"], i["quantity"]) for i in st1["draft"]["items"]] == [(first_tofu["id"], 2)], st1["draft"]
    ask(g1, "清空草稿")
    assert api("/guest/state", token=g1)["draft"]["items"]
    ask(g1, "确认清空草稿")
    assert not api("/guest/state", token=g1)["draft"]["items"]
    close_table_cleanly(staff, kitchen, g1)

    # Scenario 2: Avoids vs Allergies declared naturally -> QA still visible -> Safe guard -> Explicit ack + split-serve note
    _, g2 = open_clean_table(staff, 4)
    ask(g2, "我们海鲜忌口，虾和甲鱼过敏，推荐赣菜")
    st2 = api("/guest/state", token=g2)
    exclusions = {(x["code"], x["kind"]) for x in st2["visit"]["exclusions"]}
    assert ("CRUSTACEAN", "ALLERGY") in exclusions and ("SOFTSHELL_TURTLE", "ALLERGY") in exclusions, exclusions
    assert ("MARINE_FISH", "AVOID") in exclusions, exclusions

    qa = ask(g2, "还是想看一眼龙井虾仁，含海鲜也照常介绍")
    qa_dishes = [item["name"] for e in qa["effects"] if e["tool"] == "search_menu" for item in (e.get("result") or [])]
    assert "龙井虾仁" in qa_dishes and ("龙井虾仁" in qa["text"] or "虾" in qa["text"]), qa

    blocked = ask(g2, "来一份龙井虾仁")
    assert "过敏" in blocked["text"], blocked
    assert not api("/guest/state", token=g2)["draft"]["items"]

    ask(g2, "确认提醒，仍要一份龙井虾仁并备注分开盛放")
    st2 = api("/guest/state", token=g2)
    shrimp = next(i for i in st2["draft"]["items"] if i["name"] == "龙井虾仁")
    shrimp_note = shrimp.get("preparation_note") or ""
    assert shrimp["conflict_acknowledged"] and ("分开" in shrimp_note or "单独" in shrimp_note), shrimp
    close_table_cleanly(staff, kitchen, g2)

    # Scenario 3: Colloquial party size changes + budget caps + multi-ordinal pick + AA per-person question
    _, g3 = open_clean_table(staff, 4)
    plan3 = ask(g3, "我们就俩大一小，别太辣，预算150以内")
    st3 = api("/guest/state", token=g3)
    assert st3["visit"]["guest_count"] == 3 and st3["visit"]["budget_fen"] == 15000 and st3["visit"]["avoid_spicy"], (st3["visit"], plan3)

    plan3_add = ask(g3, "刚又到了仨同事要吃香辣的，预算提到350，清淡和香辣一起兼顾")
    st3 = api("/guest/state", token=g3)
    assert st3["visit"]["guest_count"] == 6 and st3["visit"]["budget_fen"] == 35000, st3["visit"]
    rec3 = next(e["result"] for e in plan3_add["effects"] if e["tool"] == "recommend_table")
    assert len(rec3["options"]) >= 3

    ask(g3, "第一、三道各加一份")
    st3 = api("/guest/state", token=g3)
    picked_ids = {i["dish_id"] for i in st3["draft"]["items"]}
    assert {rec3["options"][0]["id"], rec3["options"][2]["id"]} <= picked_ids, st3["draft"]["items"]

    aa = ask(g3, "每个人大概多少钱")
    assert "人均" in aa["text"] or "AA" in aa["text"] or "约" in aa["text"], aa
    close_table_cleanly(staff, kitchen, g3)

    # Scenario 4: Rapid flip-flops across cuisines & tastes
    _, g4 = open_clean_table(staff, 4)
    ask(g4, "想吃江西菜")
    assert api("/guest/state", token=g4)["visit"]["preferred_cuisine"] == "赣菜"
    mix4 = ask(g4, "清淡吃腻了，换成川菜和粤菜混搭")
    st4 = api("/guest/state", token=g4)
    assert st4["visit"]["preferred_cuisine"] is None, st4["visit"]
    cuisines4 = {d["cuisine"] for d in next(e["result"]["options"] for e in mix4["effects"] if e["tool"] == "recommend_table")}
    assert len(cuisines4) >= 2, cuisines4
    ask(g4, "算了不限菜系不限口味随便配一桌")
    st4 = api("/guest/state", token=g4)
    assert st4["visit"]["preferred_cuisine"] is None and not st4["visit"]["taste_ids"], st4["visit"]
    close_table_cleanly(staff, kitchen, g4)

    # Scenario 5: Natural chat modifier selection + in-place note update without qty bump + order confirmation
    _, g5 = open_clean_table(staff, 2)
    mod_reply = ask(g5, "来一份大份糖醋鲤鱼和两杯热饮乌龙茶，再加一笼小笼包加煎蛋")
    st5 = api("/guest/state", token=g5)
    by_name5 = {i["name"]: i for i in st5["draft"]["items"]}
    assert by_name5["糖醋鲤鱼"]["price_fen"] == 8000 and by_name5["糖醋鲤鱼"]["quantity"] == 1, (mod_reply, by_name5)
    assert by_name5["鲜肉小笼包"]["price_fen"] == 3000 and by_name5["鲜肉小笼包"]["quantity"] == 1, (mod_reply, by_name5)
    assert by_name5["无糖乌龙茶"]["quantity"] == 2 and "热饮" in (by_name5["无糖乌龙茶"].get("preparation_note") or ""), by_name5

    ask(g5, "糖醋鲤鱼备注少油少盐")
    st5_after = api("/guest/state", token=g5)
    fish_after = next(i for i in st5_after["draft"]["items"] if i["name"] == "糖醋鲤鱼")
    assert fish_after["quantity"] == 1 and fish_after["price_fen"] == 8000 and "少油少盐" in (fish_after.get("preparation_note") or ""), fish_after

    rev5 = next(e["result"] for e in ask(g5, "确认下单")["effects"] if e["tool"] == "review_order")
    api("/guest/orders", "POST", token=g5, data={"draft_id": rev5["draft_id"], "draft_version": rev5["draft_version"], "request_id": uuid4().hex})
    try_cancel = ask(g5, "糖醋鲤鱼不要了")
    assert (
        ("后厨" in try_cancel["text"] or "已确认" in try_cancel["text"] or "待制作" in try_cancel["text"] or "送厨" in try_cancel["text"])
        and "前厅" in try_cancel["text"]
    ), try_cancel
    close_table_cleanly(staff, kitchen, g5)

    # Scenario 6: Contrastive negation compromise + tail ordinal + last-added remove + FAQ
    _, g6 = open_clean_table(staff, 3)
    rec6 = ask(g6, "我平时不吃辣，但今天陪客人必须有香辣菜，微辣也行")
    st6 = api("/guest/state", token=g6)
    menu6 = api("/guest/menu", token=g6)
    group_names = {g["id"]: g["name"] for g in menu6["taste_groups"]}
    picked_groups = {group_names[tid] for tid in st6["visit"]["taste_ids"] if tid in group_names}
    assert "香辣" in picked_groups and not st6["visit"]["avoid_spicy"], (picked_groups, st6["visit"], rec6)

    opts6 = next(e["result"]["options"] for e in rec6["effects"] if e["tool"] == "recommend_table")
    ask(g6, "最后一道加一份")
    assert any(i["dish_id"] == opts6[-1]["id"] for i in api("/guest/state", token=g6)["draft"]["items"])
    ask(g6, "刚刚加的那个不要了")
    assert not api("/guest/state", token=g6)["draft"]["items"]

    ask(g6, "有什么下饭菜推荐")
    hours = ask(g6, "你们几点关门")
    assert "22:00" in hours["text"], hours
    close_table_cleanly(staff, kitchen, g6)

    # Scenario 7: Mixed ordering + comparison QA in one sentence + cross-clause note isolation
    _, g7 = open_clean_table(staff, 4)
    mix_qa = ask(g7, "点一杯热饮无糖乌龙茶，另外宫保鸡丁和白切鸡哪个不辣？")
    st7 = api("/guest/state", token=g7)
    names7 = [i["name"] for i in st7["draft"]["items"]]
    assert names7 == ["无糖乌龙茶"], (names7, mix_qa)
    assert "白切鸡" in mix_qa["text"] or any(
        d.get("name") == "白切鸡"
        for e in mix_qa.get("effects", [])
        if e.get("tool") == "search_menu"
        for d in (e.get("result") or [])
    ), mix_qa

    cond7 = ask(g7, "我先点两碗白米饭，如果清蒸鲈鱼还在也来一份葱姜分开")
    st7_after = api("/guest/state", token=g7)
    rice = next(i for i in st7_after["draft"]["items"] if i["name"] == "五常丝苗米饭")
    assert rice["quantity"] == 2 and "葱姜" not in (rice.get("preparation_note") or ""), (rice, cond7)
    close_table_cleanly(staff, kitchen, g7)

    print("Human-variability & convenience suite passed: 7 multi-turn scenarios verified.")


if __name__ == "__main__":
    run_suite()
