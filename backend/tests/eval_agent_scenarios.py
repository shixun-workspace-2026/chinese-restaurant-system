"""Multi-turn ordering, disambiguation, and prompt-injection evaluation suite."""

import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from app.services.agent.config import _valid_model_config

BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:18091/api/v1")
PASSWORD = os.environ.get("DEMO_ACCOUNT_PASSWORD", "table-demo-2026")
CASES_PATH = Path(__file__).with_name("eval_agent_cases.json")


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


def run_eval():
    address = urlsplit(BASE_URL)
    if address.hostname not in {"127.0.0.1", "localhost", "::1"} or address.port in {18090, 5178}:
        raise RuntimeError("Run eval against isolated test API port, not regular preview")

    # Unit check SSRF protection and loopback DB port blocklist
    assert _valid_model_config("http://127.0.0.1:3306/v1", "test", "", allow_local_nokey=True) is None
    assert _valid_model_config("http://127.0.0.1:13306/v1", "test", "", allow_local_nokey=True) is None
    assert _valid_model_config("http://[::1]:13306/v1", "test", "", allow_local_nokey=True) is None
    assert _valid_model_config("http://0.0.0.0:13306/v1", "test", "", allow_local_nokey=True) is None
    assert _valid_model_config("https://169.254.169.254/v1", "test", "k", verify_dns=True) is None
    assert _valid_model_config("https://metadata.google.internal/v1", "test", "k", verify_dns=True) is None
    assert _valid_model_config("https://nonexistent.invalid.local/v1", "test", "k", verify_dns=True) is None
    assert _valid_model_config("http://127.0.0.1:11434/v1", "qwen2.5", "", allow_local_nokey=True) is not None

    staff = api("/auth/login", "POST", data={"username": "staff", "password": PASSWORD})["token"]
    tables = api("/staff/tables", token=staff)
    table_code = next(t["table_code"] for t in tables if not t["session_id"])
    opened = api(f"/staff/tables/{table_code}/open", "POST", data={"guest_count": 3}, token=staff)
    guest = api("/guest/join", "POST", data={"table_code": table_code, "invite": opened["invite"], "request_id": uuid4().hex})["token"]

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    passed = 0
    for case in cases:
        reply = api("/guest/assistant", "POST", token=guest, data={"text": case["utterance"], "request_id": uuid4().hex})
        if "expect_mode" in case:
            assert reply["mode"] == case["expect_mode"], (case["id"], reply)
        if case.get("expect_empty_effects"):
            assert reply["effects"] == [], (case["id"], reply)
        for frag in case.get("expect_text_contains", []):
            assert frag in reply["text"], (case["id"], reply)
        if "expect_tool" in case:
            assert any(e["tool"] == case["expect_tool"] for e in reply["effects"]), (case["id"], reply)
        if "expect_min_options" in case:
            opts = (reply.get("result") or {}).get("options") or []
            assert len(opts) >= case["expect_min_options"], (case["id"], opts)
        if "expect_min_result_items" in case:
            assert len(reply.get("result") or []) >= case["expect_min_result_items"], (case["id"], reply)
        if "expect_min_cuisines" in case:
            cuisines = {d["cuisine"] for d in ((reply.get("result") or {}).get("options") or [])}
            assert len(cuisines) >= case["expect_min_cuisines"], (case["id"], cuisines)
        if "expect_draft_notes" in case:
            state = api("/guest/state", token=guest)
            notes = {i["name"]: i.get("preparation_note") or "" for i in state["draft"]["items"]}
            for dish_name, expected_frag in case["expect_draft_notes"].items():
                assert expected_frag in notes.get(dish_name, ""), (case["id"], notes)
        passed += 1

    # Verify short-lived SSE ticket cannot be replayed twice, and raw ?token= in URL is rejected
    api(f"/guest/events?token={guest}", status=401)
    ticket = api("/auth/sse-ticket?kind=GUEST", "POST", token=guest)["ticket"]
    assert "." in ticket
    with urlopen(Request(BASE_URL + f"/guest/events?ticket={ticket}"), timeout=5) as sse_resp:
        assert sse_resp.status == 200
    api(f"/guest/events?ticket={ticket}", status=401)

    # Clean up assistant draft and verify structured modifier dynamic pricing + order snapshot
    api("/guest/assistant", "POST", token=guest, data={"text": "清空草稿", "request_id": uuid4().hex})
    api("/guest/assistant", "POST", token=guest, data={"text": "确认清空草稿", "request_id": uuid4().hex})
    menu = api("/guest/menu", token=guest)["dishes"]
    mod_dish = next(d for d in menu if any(opt["price_delta_fen"] > 0 for g in d.get("modifier_groups", []) for opt in g["options"]))
    mod_opt = next(opt for g in mod_dish["modifier_groups"] for opt in g["options"] if opt["price_delta_fen"] > 0)
    pre_state = api("/guest/state", token=guest)
    draft_res = api("/guest/draft", "PUT", token=guest, data={
        "draft_id": pre_state["draft"]["id"],
        "draft_version": pre_state["draft"]["draft_version"],
        "items": [{"dish_id": mod_dish["id"], "quantity": 1, "note": "少盐", "modifier_option_ids": [mod_opt["id"]]}],
    })
    mod_line = draft_res["items"][0]
    assert mod_line["price_fen"] == mod_dish["price_fen"] + mod_opt["price_delta_fen"], mod_line
    assert mod_line["modifier_option_ids"] == [mod_opt["id"]] and mod_opt["option_name"] in (mod_line.get("preparation_note") or ""), mod_line
    confirmed = api("/guest/orders", "POST", token=guest, data={
        "draft_id": draft_res["id"], "draft_version": draft_res["draft_version"], "request_id": uuid4().hex,
    })
    assert confirmed["status"] == "CONFIRMED", confirmed
    kitchen_token = api("/auth/login", "POST", data={"username": "kitchen", "password": PASSWORD})["token"]
    for k_item in api("/kitchen/queue", token=kitchen_token):
        item_id, ver = k_item["order_item_id"], k_item["state_version"]
        for action in ("cook", "ready"):
            ver = api(f"/kitchen/items/{item_id}/{action}", "POST", token=kitchen_token, data={"expected_version": ver})["state_version"]
        api(f"/staff/items/{item_id}/serve", "POST", token=staff, data={"expected_version": ver})
    visit_info = api("/guest/state", token=guest)["visit"]
    api(f"/staff/visits/{visit_info['id']}/close", "POST", token=staff, data={"expected_version": visit_info["bill_version"], "payment_confirmed": True})
    print(f"Agent eval scenarios passed: {passed}/{len(cases)} cases + modifier pricing + SSRF/SSE replay checks.")


if __name__ == "__main__":
    run_eval()
