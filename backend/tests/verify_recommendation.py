"""Reproducible CP-SAT / greedy evaluation on synthetic menus."""
import json
import os
import sys
from collections import Counter
from itertools import combinations, product
from random import Random
from statistics import mean
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from app.services.agent import RejectRedirects
from app.services.recommend import solve

RNG=Random(20261120)
COUNTS={"MEAT":2,"VEGETABLE":2,"SOUP":1}
PREFS={1}


def menus():
    result=[]
    for slot,size in (("MEAT",7),("VEGETABLE",6),("SOUP",4)):
        for n in range(size):
            identity=len(result)+1
            result.append({"id":identity,"name":f"{slot}{n}","meal_slot":slot,
                           "price_fen":RNG.randint(17,70)*100,"image_path":None,
                           "portion_score":1,"tastes":[{"id":1+n%2}]})
    return result


def feasible(rows,budget):
    parts=[[r for r in rows if r["meal_slot"]==slot] for slot in COUNTS]
    return any(sum(r["price_fen"] for group in candidate for r in group)<=budget
               for candidate in product(*(combinations(p,n) for p,n in zip(parts,COUNTS.values(),strict=True))))


def greedy(rows,budget):
    sorted_rows=sorted(rows,key=lambda r:(not any(t["id"] in PREFS for t in r["tastes"]),r["price_fen"],r["id"]))
    picked=[]
    for slot,count in COUNTS.items():
        items=[r for r in sorted_rows if r["meal_slot"]==slot][:count]
        if len(items)!=count:
            return []
        picked.extend(items)
    return picked if sum(r["price_fen"] for r in picked)<=budget else []


def check_plan(rows, budget, ids):
    by_id={r["id"]:r for r in rows}
    if not isinstance(ids,list) or any(type(i) is not int or i not in by_id for i in ids):
        return False, len(COUNTS)
    picked=[by_id[i] for i in ids]
    counts=Counter(r["meal_slot"] for r in picked)
    missing=sum(max(0,n-counts.get(slot,0)) for slot,n in COUNTS.items())
    valid=len(ids)==len(set(ids)) and counts==COUNTS and sum(r["price_fen"] for r in picked)<=budget
    return valid, missing


def model_plan(all_rows, eligible, budget):
    base=os.environ.get("MODEL_BASE_URL","").rstrip("/")
    model=os.environ.get("MODEL_NAME","")
    key=os.environ.get("MODEL_API_KEY","")
    parsed=urlsplit(base)
    if not (model and key and (parsed.scheme=="https" or
            parsed.scheme=="http" and parsed.hostname in {"localhost","127.0.0.1"})):
        raise SystemExit("Set MODEL_BASE_URL, MODEL_NAME and MODEL_API_KEY to run --model.")
    allowed={r["id"] for r in eligible}
    snapshot={"budget_fen":budget,"required_slots":COUNTS,"preferred_taste_id":1,"menu":[
        {"dish_id":r["id"],"meal_slot":r["meal_slot"],"price_fen":r["price_fen"],
         "selectable":r["id"] in allowed,"taste_ids":[t["id"] for t in r["tastes"]]} for r in all_rows]}
    prompt="Select distinct selectable dishes matching each required slot count and budget. Return JSON only: {\"dish_ids\": [1,2]}. If infeasible return an empty array."
    body={"model":model,"messages":[{"role":"system","content":prompt},
        {"role":"user","content":json.dumps(snapshot)}]}
    outbound=Request(base+"/chat/completions",json.dumps(body).encode(),headers={
        "Content-Type":"application/json","Authorization":"Bearer "+key})
    opener=build_opener(RejectRedirects())
    with opener.open(outbound,timeout=12) as response:
        raw=json.load(response)["choices"][0]["message"]["content"].strip()
    if raw.startswith("```") and raw.endswith("```"):
        raw=raw.split("\n",1)[1].rsplit("```",1)[0]
    return json.loads(raw)["dish_ids"]


truth=Counter()
live="--model" in sys.argv
timings=[]
cases=[("ordinary",12),("tight",8),("exclusion",6),("impossible",4)]
for kind,number in cases:
    for _ in range(number):
        all_rows=menus()
        rows=all_rows
        budget=40000
        if kind=="tight":
            budget=sum(sum(sorted(r["price_fen"] for r in rows if r["meal_slot"]==slot)[:number])
                       for slot,number in COUNTS.items())+600
        if kind=="exclusion":
            rows=[r for r in rows if r["id"] not in {2,4,8,14}]
        if kind=="impossible":
            rows=[r for r in rows if r["meal_slot"]!="SOUP"]
        expected=feasible(rows,budget)
        truth["expected"]+=expected
        truth["greedy"]+=bool(greedy(rows,budget))
        status,found=solve(rows,COUNTS,{},budget,PREFS,set(),monotonic()+1)
        truth["solver"]+=bool(found)
        assert expected==bool(found),(kind,expected,status)
        if found:
            assert Counter(r["meal_slot"] for r in found)==COUNTS
            assert sum(r["quantity"]*r["price_fen"] for r in found)<=budget
        if live:
            started=monotonic()
            try:
                ids=model_plan(all_rows,rows,budget)
                valid,missing=check_plan(rows,budget,ids)
                truth["model_valid"]+=valid
                truth["model_invalid"]+=not valid and ids!=[]
                truth["model_missing_slots"]+=missing if ids!=[] else 0
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                truth["model_errors"]+=1
            timings.append((monotonic()-started)*1000)
print(f"30 synthetic snapshots. Feasible: {truth['expected']}; greedy: {truth['greedy']}; CP-SAT: {truth['solver']}. No hard-constraint violations.")
baseline=[]
retained=[]
for _ in range(10):
    rows=menus()
    _,original=solve(rows,COUNTS,{},40000,PREFS,set(),monotonic()+1)
    old={r["id"] for r in original}
    sold_out=original[0]["id"]
    revised=[r for r in rows if r["id"]!=sold_out]
    for row in revised:
        if row["id"] in old:
            row["price_fen"]+=1400
    _,full=solve(revised,COUNTS,{},40000,PREFS,set(),monotonic()+1)
    _,local=solve(revised,COUNTS,{},40000,PREFS,old,monotonic()+1)
    assert full and local
    baseline.append(len(old-{r["id"] for r in full}))
    retained.append(len(old-{r["id"] for r in local}))
    assert retained[-1] <= baseline[-1]
print(f"10 synthetic stock/price changes. Mean removed original lines: full={mean(baseline):.1f}, preserve={mean(retained):.1f}.")
if live:
    print(f"Direct model: {truth['model_valid']}/{truth['expected']} feasible snapshots, "
          f"invalid proposals={truth['model_invalid']}, missing slots in proposals={truth['model_missing_slots']}, "
          f"model/API errors={truth['model_errors']}, mean latency={mean(timings):.1f} ms.")
else:
    print("Direct model was skipped. Run --model with MODEL_BASE_URL, MODEL_NAME and MODEL_API_KEY.")
