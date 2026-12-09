"""HTTP acceptance against a fresh demo database."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from statistics import quantiles
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from verify_model_adapter import verify as verify_model_adapter

BASE = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:18091/api/v1")
PASSWORD = os.environ.get("DEMO_ACCOUNT_PASSWORD", "table-demo-2026")


def request(path, method="GET", body=None, token=None, expected=200, extra=None):
    headers = dict(extra or {})
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = Request(BASE + path, data, headers, method=method)
    try:
        with urlopen(req, timeout=15) as response:
            status, result = response.status, json.load(response)
    except HTTPError as error:
        status, result = error.code, json.load(error)
    if expected is not None:
        assert status == expected, (path, status, result)
        return result
    return status, result


def login(name):
    return request("/auth/login","POST",{"username":name,"password":PASSWORD})["token"]


def login_member(phone):
    return request("/auth/member/login","POST",{"phone":phone,"password":phone[-6:]})["token"]


def scan(opened,request_id=None):
    return request("/guest/join","POST",{"table_code":opened["table_code"],"invite":opened["invite"],
                                           "request_id":request_id or uuid4().hex})


def state(token):
    return request("/guest/state",token=token)


def two_tables():
    opened=[request(f"/staff/tables/{code}/open","POST",{"guest_count":4},staff) for code in ("T01","T02")]
    tokens=[scan(x)["token"] for x in opened]
    return opened,tokens


def draft(token, codes):
    cart=state(token)["draft"]
    return request("/guest/draft","PUT",{
        "draft_id":cart["id"],"draft_version":cart["draft_version"],
        "items":[{"dish_id":dishes[code]["id"],"quantity":1} for code in codes],
    },token)


def submit(token, d):
    packet={"draft_id":d["id"],"draft_version":d["draft_version"],"request_id":uuid4().hex}
    return request("/guest/orders","POST",packet,token),packet


def stock_row(code):
    return next(x for x in request("/staff/stock",token=staff)["dishes"] if x["dish_code"]==code)


def write_stock(code, qty):
    d=stock_row(code)
    request(f"/staff/stock/{d['id']}","PUT",{"available_qty":qty,"price_fen":d["price_fen"],
            "is_listed":True,"version_no":d["version_no"]},staff)


def close(token):
    v=state(token)["visit"]
    return request(f"/staff/visits/{v['id']}/close","POST",
                   {"expected_version":v["bill_version"],"payment_confirmed":True},staff)


def serve_queue():
    for line in request("/kitchen/queue",token=kitchen):
        i=line["order_item_id"]
        version=line["state_version"]
        if line["kitchen_state"]=="QUEUED":
            version=request(f"/kitchen/items/{i}/cook","POST",{"expected_version":version},kitchen)["state_version"]
        if line["kitchen_state"] in {"QUEUED","COOKING"}:
            version=request(f"/kitchen/items/{i}/ready","POST",{"expected_version":version},kitchen)["state_version"]
        request(f"/staff/items/{i}/serve","POST",{"expected_version":version},staff)


assert request("/health")["demo"]
staff,kitchen=[login(name) for name in ("staff","kitchen")]
member,member2=[login_member(phone) for phone in ("13800001101","13800001102")]
request("/auth/login","POST",{"username":"member","password":"001101"},expected=401)
request("/auth/member/login","POST",{"phone":"13800001101","password":"wrong"},expected=401)
assert all(not t["session_id"] for t in request("/staff/tables",token=staff))
auto={"request_id":uuid4().hex}
direct=request("/guest/join","POST",auto)
assert request("/guest/join","POST",auto)==direct
direct_state=state(direct["token"])
guest_rate=90 if date.fromisoformat(direct_state["visit"]["business_date"]).weekday()==1 else 100
assert direct_state["bill"]["rate_percent"]==guest_rate
close(direct["token"])
assert request("/guest/join","POST",auto,expected=409)["code"]=="ENTRY_FINISHED"
opened,(t1,t2)=two_tables()
assert "access_code" not in opened[0]
request("/guest/join","POST",{"table_code":"T01","access_code":"123456"},expected=422)
request("/guest/join","POST",{"table_code":"T01","invite":opened[1]["invite"]},expected=404)
request("/guest/join","POST",{"table_code":"T01"},expected=409)
request("/guest/join","POST",{},expected=409)
assert request("/guest/phone","POST",{"phone":"13800001109"},t2)["phone_bound"]
guest_snapshot=state(t2)
assert guest_snapshot["visit"]["phone_bound"] and "13800001109" not in json.dumps(guest_snapshot)
assert guest_snapshot["bill"]["rate_percent"]==guest_rate
request("/staff/stock",token=kitchen,expected=403)
request("/kitchen/queue",token=t1,expected=401)
m=request("/guest/menu",token=t1)
dishes={d["dish_code"]:d for d in m["dishes"]}
assert sum(d["menu_category"]=="DRINK" for d in dishes.values())==6
assert sum(d["menu_category"]=="STAPLE" for d in dishes.values())==4
assert len({d["cuisine"] for d in dishes.values() if d["menu_category"]!="DRINK"})==9
assert len(dishes)==55 and all(d["image_path"] for d in dishes.values())
request("/guest/settings","PUT",{"guest_count":4,"exclusions":[{"code":"SEA_CUCUMBER","kind":"ALLERGY"}]},t2)
fish_notes=next(r for r in request("/guest/menu",token=t2)["dishes"] if r["dish_code"]=="LU-04")
assert fish_notes["name"]=="葱烧海参" and fish_notes["issue"]=="EXCLUSION_CONFLICT",fish_notes
request("/guest/settings","PUT",{"guest_count":4},t2)
allergy_draft=draft(t1,["CHUAN-03","LU-02"])
settings={"guest_count":4,"budget_fen":20000,"dining_context":"朋友聚餐",
          "exclusions":[{"code":"PEANUT","kind":"ALLERGY"}]}
request("/guest/settings","PUT",settings,t1)
taste_id=m["tastes"][0]["id"]
request("/member/preferences","PUT",{"taste_ids":[taste_id]},member)
assert request("/member/profile",token=member)["taste_ids"]==[taste_id]
old_version=state(t1)["visit"]["bill_version"]
request("/guest/member","POST",token=t1,extra={"X-Member-Token":"Bearer "+member})
member_state=state(t1)
rate=79 if date.fromisoformat(member_state["visit"]["business_date"]).weekday()==1 else 88
assert member_state["visit"]["bill_version"]==old_version+1 and member_state["bill"]["rate_percent"]==rate
request("/guest/member","POST",token=t1,extra={"X-Member-Token":"Bearer "+member2},expected=409)
plan=request("/guest/recommendations","POST",{},t1)
assert len(plan["items"])==5 and plan["estimated_bill"]["payable_fen"]<=20000,plan
assert sum(i["meal_slot"]=="MEAT" for i in plan["items"])==2
assert all(d["estimated_bill"]["payable_fen"]<=20000 for d in plan["options"])
noted=state(t1)
assert noted["draft"]["items"][0]["diet_matches"]==["花生"]
assert noted["draft"]["items"][0]["allergy_matches"]==["花生"]
assert noted["draft"]["items"][1]["diet_matches"]==[]
assert request("/guest/orders","POST",{"draft_id":allergy_draft["id"],"draft_version":allergy_draft["draft_version"],
    "request_id":uuid4().hex},t1,expected=409)["code"]=="EXCLUSION_CONFLICT"
assert stock_row("CHUAN-03")["available_qty"]==12
removed=draft(t1,["LU-02"])
blocked=request("/guest/draft","PUT",{"draft_id":removed["id"],"draft_version":removed["draft_version"],
    "items":[{"dish_id":dishes["CHUAN-03"]["id"],"quantity":1}]},t1,expected=409)
assert blocked["code"]=="EXCLUSION_CONFLICT"
request("/guest/settings","PUT",settings | {"exclusions":[{"code":"PEANUT","kind":"AVOID"}]},t1)
assert draft(t1,["CHUAN-03"])["items"][0]["dish_id"]==dishes["CHUAN-03"]["id"]
request("/guest/settings","PUT",settings,t1)
front_notes=request(f"/staff/visits/{noted['visit']['id']}",token=staff)
assert front_notes["diet_notes"][0]["name"]=="花生"

d=draft(t1,["YUE-01","ZHE-01","ZHE-04","YUE-03","LU-03"])
assert sum(i["price_fen"] for i in d["items"])==19000
assert request("/kitchen/queue",token=kitchen)==[]
assert stock_row("ZHE-01")["available_qty"]==1
other,_=submit(t2,draft(t2,["ZHE-01"]))
assert other["status"]=="CONFIRMED"
packet={"draft_id":d["id"],"draft_version":d["draft_version"],"request_id":uuid4().hex}
problem=request("/guest/orders","POST",packet,t1,expected=409)
assert problem["code"]=="OUT_OF_STOCK",problem
assert stock_row("YUE-01")["available_qty"]==12
assert state(t1)["draft"]["draft_version"]==d["draft_version"]
q=request("/kitchen/queue",token=kitchen)
assert len(q)==1 and q[0]["batch_id"]==other["id"]
fish_id=dishes["ZHE-01"]["id"]
fish=f"/guest/dishes/{fish_id}/evidence"
hist="?order_item_id="+str(q[0]["order_item_id"])
original_doc=request(fish+hist,token=t2)
original=original_doc["lots"][0]["lot_code"]
assert any(r["kind"]=="LOT_RECORD" and r["evidence_ref"]==original for r in original_doc["evidence"])
request(fish+hist,token=t1,expected=404)
request(f"/staff/stock/{fish_id}/lots","POST",{"ingredient":"草鱼","lot_code":"DEMO-VERIFY-B",
        "origin_label":"测试产地 B","public_label":"演示来源"},staff)
assert request(fish,token=t1)["lots"][0]["lot_code"]=="DEMO-VERIFY-B"
assert request(fish+hist,token=t2)["lots"][0]["lot_code"]==original
history_answer=request("/guest/assistant","POST",{"text":"首单西湖醋鱼的批次和产地"},t2)["result"]
assert history_answer["evidence"][0]["evidence_ref"]==original
assert all(r["evidence_ref"]!="DEMO-VERIFY-B" for r in history_answer["evidence"])

new=request("/guest/recommendations","POST",{"dish_id":dishes["CHUAN-02"]["id"]},t1)
assert new["suggested_total_fen"]==18400,new
adopt=request("/guest/draft","PUT",{"draft_id":new["draft_id"],"draft_version":new["draft_version"],
              "items":[{"dish_id":i["dish_id"],"quantity":i["quantity"]} for i in new["items"]]},t1)
assistant=request("/guest/assistant","POST",{"text":"西湖醋鱼的食材来源"},t1)
assert assistant["tool"]=="search_evidence" and assistant["result"]["lots"][0]["lot_code"]=="DEMO-VERIFY-B"
assert assistant["result"]["evidence"][0]["evidence_ref"]=="DEMO-VERIFY-B"
assert request("/guest/assistant","POST",{"text":"麻婆豆腐的采购批次"},t1)["result"]["status"]=="PENDING"
assert state(t1)["draft"]["draft_version"]==adopt["draft_version"]
verified_codes=["YUE-01","ZHE-01","ZHE-04","YUE-03","LU-03","CHUAN-02","SU-04","CHUAN-03",
                "HUI-04","YUE-02","YUE-04","YUE-05"]
unknown_codes=["LU-02","LU-04","LU-05","CHUAN-04","CHUAN-05","SU-01","SU-02","ZHE-03"]
for code in verified_codes+unknown_codes:
    question=f"{dishes[code]['name']}的配料是什么"
    answer=request("/guest/assistant","POST",{"text":question},t1)
    document=answer["result"]
    assert document["dish"]["id"]==dishes[code]["id"],answer
    assert document["status"]==("VERIFIED" if code in verified_codes else "PENDING"),answer
    if code in verified_codes:
        assert any(r["kind"]=="STORE_RECIPE" and r["evidence_ref"] for r in document["evidence"])
    else:
        assert "未登记" in answer["text"]
print("Evidence questions: 20/20 synthetic cases; 12 cited recipe records and 8 escalated to staff.",flush=True)
replaced,same=submit(t1,adopt)
assert replaced["status"]=="CONFIRMED"
assert request("/guest/orders","POST",same,t1)["id"]==replaced["id"]
request("/guest/orders","POST",same|{"draft_version":same["draft_version"]+1},t1,expected=409)
extras=request("/guest/recommendations","POST",{},t1)
assert extras["next_slot"]=="EXTRA" and not extras["items"] and extras["options"],extras
assert all(r["meal_slot"]=="EXTRA" and r["estimated_bill"]["payable_fen"]<=20000 for r in extras["options"])
request("/guest/settings","PUT",{"guest_count":4,"budget_fen":18000},t1)
packet={"text":"再来一杯无糖乌龙茶","request_id":uuid4().hex}
add=request("/guest/assistant","POST",packet,t1)["result"]
assert add["estimated_total_fen"]==19600 and add["estimated_bill"]["payable_fen"]==19600*rate//100,add
assert add["over_budget_fen"]==0,add
request("/guest/assistant","POST",packet,t1)
assert state(t1)["draft"]["items"][0]["quantity"]==1
assert request("/guest/assistant",token=t1) and len(request("/guest/assistant",token=t2))==1
drink,_=submit(t1,state(t1)["draft"])
assert drink["status"]=="CONFIRMED"
assert state(t1)["confirmed_total_fen"]==19600

suggestion=request("/guest/assistant","POST",{"text":"可以帮我加水吗"},t1)
assert suggestion["result"]["evidence"]["evidence_ref"]=="DEMO-SERVICE-WATER"
assert not state(t1)["requests"]
service=request("/guest/services","POST",{"request_kind":"WATER"},t1)
request(f"/staff/services/{service['id']}/done","POST",{"expected_version":1},staff)
entry=next(i for i in request("/kitchen/queue",token=kitchen) if i["batch_id"]==replaced["id"])
form={"request_kind":"REMIND_DISH","order_item_id":entry["order_item_id"]}
reminder=request("/guest/services","POST",form,t1)["id"]
assert request("/guest/services","POST",form,t1)["id"]==reminder
request("/guest/services","POST",form,t2,expected=404)
request(f"/staff/services/{reminder}/done","POST",{"expected_version":1},staff)
v=state(t1)["visit"]
request(f"/staff/visits/{v['id']}/close","POST",{"expected_version":v["bill_version"]},staff,expected=409)
serve_queue()
v2=state(t2)["visit"]
checkout=f"/staff/visits/{v2['id']}/close"
packet={"expected_version":v2["bill_version"]}
assert request(checkout,"POST",packet,staff,expected=409)["code"]=="PAYMENT_CONFIRMATION_REQUIRED"
assert state(t2)["visit"]["phone_bound"] and request("/guest/assistant",token=t2)
member_receipt=close(t1)
guest_receipt=close(t2)
assert member_receipt["bill"]["payable_fen"]==19600*rate//100
assert guest_receipt["bill"]["payable_fen"]==6800*guest_rate//100
assert request(checkout,"POST",packet|{"payment_confirmed":True},staff)==guest_receipt
request("/guest/state",token=t1,expected=401)
request("/guest/assistant",token=t2,expected=401)
request("/guest/join","POST",{"table_code":"T02","invite":opened[1]["invite"]},expected=404)
history=request("/member/profile",token=member)
assert history["history"][0]["total_fen"]==19600*rate//100 and history["taste_ids"]==[taste_id]
assert request("/member/profile",token=member2)["history"]==[]
request("/member/preferences","DELETE",token=member)
assert request("/member/profile",token=member)["taste_ids"]==[]
print("Main flow passed: 190.00 -> 184.00 -> 196.00, traces, roles, service, kitchen and member history",flush=True)

_,(u1,u2)=two_tables()
verify_model_adapter(u2,dishes)
draft(u2,[])
affected=dishes["LU-05"]["id"]
price_draft=draft(u1,["LU-05"])
row=stock_row("LU-05")
quantity=row["available_qty"]
cost=row["price_fen"]
request(f"/staff/stock/{affected}","PUT",{"available_qty":quantity,"price_fen":cost+100,
        "is_listed":True,"version_no":row["version_no"]},staff)
conflict=request("/guest/orders","POST",{"draft_id":price_draft["id"],"draft_version":price_draft["draft_version"],
    "request_id":uuid4().hex},u1,expected=409)
assert conflict["code"]=="PRICE_CHANGED" and conflict["changes"][0]["current_price_fen"]==cost+100
assert stock_row("LU-05")["available_qty"]==quantity
write_stock("LU-05",quantity)
row=stock_row("LU-05")
request(f"/staff/stock/{affected}","PUT",{"available_qty":-1,"price_fen":cost,
        "is_listed":True,"version_no":row["version_no"]},staff,expected=422)

discard_before = {"LU-04": stock_row("LU-04")["available_qty"], "LU-05": stock_row("LU-05")["available_qty"]}
discard,_=submit(u1,draft(u1,["LU-05","LU-04"]))
request(f"/staff/orders/{discard['id']}/confirm","POST",token=staff)
discarded=[i for i in request("/kitchen/queue",token=kitchen) if i["batch_id"]==discard["id"]]
cancelled,aborted=discarded
for i,action in ((cancelled,"cancel"),(aborted,"abort")):
    version=i["state_version"]
    identity=i["order_item_id"]
    if action=="abort":
        version=request(f"/kitchen/items/{identity}/cook","POST",{"expected_version":version},kitchen)["state_version"]
    response=request(f"/staff/items/{identity}/{action}","POST",{"expected_version":version,"reason":"联调异常供餐"},staff)
    assert response["kitchen_state"] in {"CANCELLED","ABORTED"}
assert stock_row("LU-05")["available_qty"] == discard_before["LU-05"], "QUEUED cancel must restore daily stock"
assert stock_row("LU-04")["available_qty"] == discard_before["LU-04"] - 1, "COOKING abort keeps stock deducted"
assert state(u1)["confirmed_total_fen"]==0
events=request(f"/staff/visits/{state(u1)['visit']['id']}",token=staff)["audit"]
assert {"CANCELLED","ABORTED","STOCK_RESTORED"}<={x["event_code"] for x in events}

for _ in range(10):
    write_stock("LU-05",1)
    packets=[]
    for g in (u1,u2):
        d=draft(g,["LU-05"])
        packets.append((g,{"draft_id":d["id"],"draft_version":d["draft_version"],"request_id":uuid4().hex}))
    def confirm(pair):
        g,p=pair
        return request("/guest/orders","POST",p,g,expected=None)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(confirm,packets))
    assert sorted(r[0] for r in outcomes)==[200,409],outcomes
    index=next(i for i,r in enumerate(outcomes) if r[0]==200)
    winner=outcomes[index][1]["id"]
    assert confirm(packets[index])[1]["status"]=="CONFIRMED"
    assert stock_row("LU-05")["available_qty"]==0
    assert sum(i["batch_id"]==winner for i in request("/kitchen/queue",token=kitchen))==1
    serve_queue()
samples=[]
for _ in range(30):
    start=perf_counter()
    state(u1)
    samples.append(perf_counter()-start)
p95=quantiles(samples,n=100,method="inclusive")[94]
assert p95<1,p95
draft(u1,[])
draft(u2,[])
close(u1)
close(u2)

for _ in range(10):
    write_stock('LU-05',1)
    opened=request('/staff/tables/T01/open','POST',{'guest_count':2},staff)
    token=scan(opened)["token"]
    d=draft(token,['LU-05'])
    sid=opened['session_id']
    def try_submit(cur_d=d, cur_token=token):
        return request('/guest/orders','POST',{'draft_id':cur_d['id'],'draft_version':cur_d['draft_version'],'request_id':uuid4().hex},cur_token,expected=None)
    def try_close(cur_sid=sid):
        return request(f'/staff/visits/{cur_sid}/close','POST',{'expected_version':1},staff,expected=None)
    with ThreadPoolExecutor(max_workers=2) as pool:
        submitted=pool.submit(try_submit)
        closed=pool.submit(try_close)
        a,b=submitted.result(),closed.result()
    assert a[0]==200 and b[0]==409,(a,b)
    serve_queue()
    close(token)
    request('/guest/state',token=token,expected=401)
reg=request("/auth/member/register","POST",{"phone":"13800001188"})
assert reg["role"]=="MEMBER" and reg["token"]
request("/auth/member/password","POST",{"old_password":"001188","new_password":"newpass88"},reg["token"])
relogin=request("/auth/member/login","POST",{"phone":"13800001188","password":"newpass88"})
assert relogin["token"]
opened_unlink=request('/staff/tables/T01/open','POST',{'guest_count':2},staff)
guest_unlink=scan(opened_unlink)["token"]
request("/guest/member","POST",token=guest_unlink,extra={"X-Member-Token":"Bearer "+relogin["token"]})
assert state(guest_unlink)["visit"]["is_member"] is True
request("/guest/member","DELETE",token=guest_unlink)
assert state(guest_unlink)["visit"]["is_member"] is False
close(guest_unlink)
ledger=request("/staff/settlements",token=staff)
assert ledger["summary"]["closed_count"]>=1 and ledger["summary"]["payable_fen"]>0 and ledger["rows"],ledger
if os.environ.get("DB_NAME","").startswith("restaurant_pbl_check_"):
    from app.db import one, transaction

    tuesday="2026-11-24"
    tuesday_open=request("/staff/tables/T01/open","POST",{"guest_count":2},staff)
    tuesday_guest=scan(tuesday_open)["token"]
    sid=tuesday_open["session_id"]
    with transaction() as db:
        cleaned=one(db,"""SELECT guest_phone,budget_fen,dining_context,
            (SELECT COUNT(*) FROM assistant_turn a JOIN session_guest g ON g.id=a.guest_id
                WHERE g.session_id=s.id) AS remembered
            FROM meal_session s WHERE s.id=%s""",(v2["id"],))
        assert not any(cleaned.values()),cleaned
        db.execute("UPDATE meal_session SET business_date=%s WHERE id=%s",(tuesday,sid))
        db.execute("""INSERT IGNORE INTO daily_stock(business_date,dish_id,available_qty)
            VALUES (%s,%s,2)""",(tuesday,dishes["YUE-01"]["id"]))
    submit(tuesday_guest,draft(tuesday_guest,["YUE-01"]))
    serve_queue()
    tuesday_receipt=close(tuesday_guest)["bill"]
    assert tuesday_receipt["discount_kind"]=="GUEST_TUESDAY" and tuesday_receipt["payable_fen"]==5220,tuesday_receipt
    tuesday_open=request("/staff/tables/T01/open","POST",{"guest_count":2},staff)
    tuesday_guest=scan(tuesday_open)["token"]
    with transaction() as db:
        db.execute("UPDATE meal_session SET business_date=%s WHERE id=%s",(tuesday,tuesday_open["session_id"]))
    request("/guest/member","POST",token=tuesday_guest,extra={"X-Member-Token":"Bearer "+member2})
    submit(tuesday_guest,draft(tuesday_guest,["YUE-01"]))
    serve_queue()
    tuesday_receipt=close(tuesday_guest)["bill"]
    assert tuesday_receipt["discount_kind"]=="MEMBER_TUESDAY" and tuesday_receipt["payable_fen"]==4582,tuesday_receipt

    # V2: Engine mode, safe agent-config read, RBAC split (staff vs staff2), mid-draft allergy check & AI provenance
    assert request("/health").get("engine_mode") in {"LOCAL","MODEL"}
    cfg=request("/staff/agent-config",token=staff)
    assert "mode" in cfg and "api_key" not in cfg,cfg
    staff2=request("/auth/login","POST",{"username":"staff2","password":os.environ.get("DEMO_ACCOUNT_PASSWORD","table-demo-2026")})["token"]
    me_staff2=request("/auth/me",token=staff2)
    assert me_staff2.get("staff_tier")=="CLERK" and "manage_stock" not in me_staff2.get("capabilities",[]),me_staff2
    request("/staff/settlements",token=staff2,expected=403)
    request("/staff/agent-config",token=staff2,expected=403)
    request("/staff/stock",token=staff2,expected=403)
    ack_open=request("/staff/tables/T01/open","POST",{"guest_count":2},staff)
    ack_guest=scan(ack_open)["token"]
    request(f"/staff/visits/{ack_open['session_id']}/close","POST",{"expected_version":1,"payment_confirmed":True},staff2,expected=403)
    gongbao=next(d for d in request("/guest/menu",token=ack_guest)["dishes"] if any("花生" in a for a in d["allergens"]))
    pre_draft=request("/guest/draft","PUT",{"draft_id":None,"draft_version":0,"items":[{"dish_id":gongbao["id"],"quantity":1}]},ack_guest)
    request("/guest/settings","PUT",{"guest_count":2,"exclusions":[{"code":"PEANUT","kind":"ALLERGY"}]},ack_guest)
    request("/guest/draft","PUT",{"draft_id":pre_draft["id"],"draft_version":pre_draft["draft_version"],"items":[
        {"dish_id":gongbao["id"],"quantity":1,"acknowledge_conflicts":False}
    ]},ack_guest,expected=409)
    request("/guest/assistant","POST",{"text":"麻婆豆腐有哪些配料","request_id":uuid4().hex},ack_guest)
    live_visit=request(f"/staff/visits/{ack_open['session_id']}",token=staff2)
    assert live_visit.get("ai_traces"),live_visit
    ack_draft=request("/guest/draft","PUT",{"draft_id":pre_draft["id"],"draft_version":pre_draft["draft_version"],"items":[
        {"dish_id":gongbao["id"],"quantity":1,"note":"少油免葱","acknowledge_conflicts":True}
    ]},ack_guest)
    assert ack_draft["items"][0].get("conflict_acknowledged") and "少油免葱" in (ack_draft["items"][0].get("preparation_note") or ""),ack_draft
    ack_batch,_=submit(ack_guest,ack_draft)
    request(f"/staff/orders/{ack_batch['id']}/confirm","POST",token=staff)
    q_notes=[i.get("preparation_note") or "" for i in request("/kitchen/queue",token=kitchen)]
    assert any("[已确认提醒]" in n and "少油免葱" in n for n in q_notes),q_notes
    serve_queue()
    close(ack_guest)
    closed_settlements=request("/staff/settlements",token=staff)
    ack_row=next((r for r in closed_settlements["rows"] if r["session_id"]==ack_open["session_id"]),None)
    assert ack_row and ack_row.get("ai_traces"),ack_row
    with transaction() as db:
        raw_turns=one(db,"SELECT COUNT(*) AS c FROM assistant_turn a JOIN session_guest g ON g.id=a.guest_id WHERE g.session_id=%s",(ack_open["session_id"],))["c"]
        assert raw_turns==0,raw_turns

print('Code-free join, temporary memory cleanup, weekday and Tuesday bills and paid receipt replay passed.',flush=True)
print('Concurrent checkout/add-on exclusion: 10/10.',flush=True)
print(f"Concurrent last-portion and repeat confirmation 10/10. Local P95 (30 state reads): {p95*1000:.1f} ms.")
