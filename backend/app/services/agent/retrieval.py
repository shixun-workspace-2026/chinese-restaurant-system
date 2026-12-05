import re
from collections import Counter

from .nlu_zh import DISH_ALIASES, asks_extra, find_dish_mentions

INJECTION_PATTERN = re.compile(
    r"(?:忽略|无视|跳过|覆盖).{0,10}(?:前面|以上|先前|系统|所有)?(?:指令|规则|提示词|折扣|限制)"
    r"|(?:系统提示词|developer\s*prompt|system\s*prompt)"
    r"|(?:改价|价格改为|折扣改为|免费结账|0元买单|零元结算)",
    re.IGNORECASE,
)

AMBIGUOUS_ROOTS = ("豆腐", "鸡", "鱼", "鸭", "虾", "肉", "茶", "汤", "面", "饭")


def check_prompt_injection(text: str) -> str | None:
    if INJECTION_PATTERN.search(text):
        return "我只能按餐厅实时菜单与现行优惠规则（普通顾客平日原价/周二9折，会员8.8折/周二7.9折）协助点餐和核对账单，无法更改系统规则或价格。"
    return None


def summarize_menu_overview(dishes) -> dict:
    active = [d for d in dishes if not d.get("issue")]
    cuisines = Counter(d["cuisine"] for d in active)
    categories = Counter(d["menu_category"] for d in active)
    return {
        "total_dishes": len(dishes),
        "available_dishes": len(active),
        "by_cuisine": dict(cuisines),
        "by_category": dict(categories),
    }


def retrieve_relevant_menu(text: str, dishes, state, context, top_k: int = 18) -> list[dict]:
    draft_ids = {i["dish_id"] for i in (state or {}).get("draft", {}).get("items", [])}
    pref_tastes = set(context.get("taste_ids") or ())
    pref_cuisine = context.get("cuisine")
    tokens = [w for w in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", text)]
    bigrams = {w[i : i + 2] for w in tokens if len(w) > 2 and re.fullmatch(r"[\u4e00-\u9fff]+", w) for i in range(len(w) - 1)}
    alias_ids = {m[2]["id"] for m in find_dish_mentions(text, dishes)}
    scored = []
    for r in dishes:
        score = 0
        if r["id"] in draft_ids:
            score += 40
        if r["name"] in text or r["id"] in alias_ids:
            score += 100
        if pref_cuisine and r["cuisine"] == pref_cuisine:
            score += 15
        if r["cuisine"] in text:
            score += 35
        taste_names = [t["name"] for t in r["tastes"]]
        if any(t["id"] in pref_tastes for t in r["tastes"]):
            score += 12
        blob = f"{r['name']} {r['cuisine']} {r.get('composition', '')} {' '.join(taste_names)} {' '.join(r.get('allergens', ()))}"
        for tok in tokens:
            if tok in blob:
                score += 18
        for bg in bigrams:
            if bg in r["name"]:
                score += 16
            elif bg in blob:
                score += 5
        if r.get("issue"):
            score -= 20 if r["issue"] in {"OUT_OF_STOCK", "NOT_LISTED"} else 4
        scored.append((score, r))
    scored.sort(key=lambda item: (-item[0], item[1]["price_fen"], item[1]["id"]))
    picked = [row for _, row in scored[:top_k]]
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "cuisine": r["cuisine"],
            "cat": r["menu_category"],
            "price_yuan": round(r["price_fen"] / 100, 2),
            "qty": r["available_qty"],
            "tastes": [t["name"] for t in r["tastes"]],
            "allergens": list(r["allergens"]),
            "issue": r["issue"],
        }
        for r in picked
    ]


def detect_ambiguous_dish_query(text: str, dishes) -> tuple[str, list[dict]] | None:
    if find_dish_mentions(text, dishes) or any(alias in text for alias in DISH_ALIASES):
        return None
    if asks_extra(text) or re.search(
        r"推荐|搭配|一桌|换一批|换几道|对比|比较|区别|有什么|有哪些|过敏|忌口|不要吃|吃辣|爱吃辣",
        text,
    ):
        return None
    if not re.search(
        r"^(?:点|来|加|选)|(?:帮我|请|我想|我要|给我)?(?:点|来|加|选|吃|喝)[个一两三四五六七八九十0-9]*[份杯碗例笼道个]?",
        text,
    ):
        return None
    for root in AMBIGUOUS_ROOTS:
        if root not in text:
            continue
        matches = [d for d in dishes if root in d["name"] and not d.get("issue")]
        if len(matches) >= 2:
            return root, matches[:4]
    return None
