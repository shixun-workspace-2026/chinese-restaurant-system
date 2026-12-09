import json
import re
from datetime import date
from decimal import Decimal

from app.services.tastes import GROUPS, SPOKEN

NUMBERS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "俩": 2,
    "三": 3,
    "仨": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


def number(value):
    token = (value or "").strip()
    if token.isascii() and token.isdigit():
        return int(token)
    return NUMBERS.get(token, 0)


CUISINE_ALIASES = {
    "江西": "赣菜",
    "赣味": "赣菜",
    "山东": "鲁菜",
    "四川": "川菜",
    "广东": "粤菜",
    "广式": "粤菜",
    "江苏": "苏菜",
    "浙江": "浙菜",
    "福建": "闽菜",
    "湖南": "湘菜",
    "安徽": "徽菜",
}
DISH_ALIASES = {
    "五常米饭": "五常丝苗米饭",
    "丝苗米饭": "五常丝苗米饭",
    "白米饭": "五常丝苗米饭",
    "米饭": "五常丝苗米饭",
    "蛋炒饭": "扬州蛋炒饭",
    "扬州炒饭": "扬州蛋炒饭",
    "炒饭": "扬州蛋炒饭",
    "葱油拌面": "招牌葱油拌面",
    "葱油面": "招牌葱油拌面",
    "鲜肉小笼": "鲜肉小笼包",
    "小笼包": "鲜肉小笼包",
    "酸梅汤": "桂花酸梅汤",
    "乌龙茶": "无糖乌龙茶",
    "双皮奶": "顺德双皮奶",
    "臭豆腐": "长沙臭豆腐",
}
MODIFIER_ALIASES = (
    ("大份加量", "大份加量"),
    ("加大分量", "加大分量"),
    ("加配时蔬双拼", "加配时蔬双拼"),
    ("少油轻盐烹制", "少油轻盐烹制"),
    ("陈皮柠檬增香", "陈皮柠檬增香"),
    ("热饮温润", "热饮温润"),
    ("少冰爽口", "少冰爽口"),
    ("大份", "大份加量"),
    ("标准份", "标准份"),
    ("双拼", "加配时蔬双拼"),
    ("加时蔬", "加配时蔬双拼"),
    ("加煎蛋", "加煎蛋"),
    ("煎蛋", "加煎蛋"),
    ("加大", "加大分量"),
    ("陈皮柠檬", "陈皮柠檬增香"),
    ("热饮", "热饮温润"),
    ("温热", "热饮温润"),
    ("常温", "常温"),
    ("少冰", "少冰爽口"),
    ("去冰", "常温"),
)
UNIT_RE = r"[份杯例碗笼道个]"
QTY_NUM_RE = r"([一二两俩三仨四五六七八九十0-9]+)"
GROUP_WORDS = "|".join(sorted(GROUPS, key=len, reverse=True))
TASTE_PATTERN = re.compile("|".join(sorted(SPOKEN, key=len, reverse=True)))
ORDINAL = re.compile(r"第([一二两三四五六七八九十1-9])(?:道|个|张|杯|款|份|碗|盘|笼)?")
TAIL_ORDINAL = re.compile(r"最后(?:一)?[道个张杯款份碗盘笼]")
COMPOUND_ORDINAL_GROUP = re.compile(r"第([一二两三四五六七八九十1-9](?:[、,，和与跟][一二两三四五六七八九十1-9])+)(?:道|个|张|杯|款|份|碗|盘|笼)?")
PERSON_NOUN_RE = r"(?:(?:个|位|名)\s*(?:人|位|同事|朋友|伙伴|同学|客人|家人|大人|小孩|孩子|小朋友|宝宝)|(?:个)?[人位]|同事|朋友|伙伴|同学|客人|家人|小孩|孩子|小朋友)"
ARRIVAL = re.compile(rf"(?:又|刚刚?|后来|再|多)(?:来|到|加)(?:了)?\s*([\d一二两俩三仨四五六七八九十]+)\s*{PERSON_NOUN_RE}")
SET_PEOPLE = re.compile(
    rf"(?:人数?(?:改|调|设|变)?(?:成|为|回)|只剩|仅剩|改为|变成|一共(?:有)?|现在(?:是)?|其实(?:我们)?(?:就|只有|是)?|就(?:我们|剩下)?)\s*([\d一二两俩三仨四五六七八九十]+)\s*{PERSON_NOUN_RE}"
)
ADULT_CHILD_PEOPLE = re.compile(r"([一二两俩三仨四五六七八九十0-9]+)\s*大(?:人)?(?:[一二两俩三仨四五六七八九十0-9]+|半)?.*?([一二两俩三仨四五六七八九十0-9]+)\s*(?:小(?:孩|朋?友|宝宝)?|儿童|娃)")
SOLO_PEOPLE = re.compile(r"(?:就|只有)我一个(?:人)?")
ALL_RECOMMENDED = re.compile(r"(?:这|推荐的?|以上|前面)?(?:[一二三两123]道|几道|三道)?(?:全|都|一起)(?:要|点|加|放进)")
CLEAR_EXCLUSION = re.compile(
    r"(?:不忌口了|没有忌口了|不再忌口|取消全部(?:忌口|过敏)|清除(?:全部)?(?:忌口|过敏)|全部(?:忌口|过敏)(?:都)?(?:取消|清空)|(?:过敏|忌口)(?:都|全部)(?:取消|清空|不用避)|不用再?避(?:开|忌)(?:过敏|忌口)?了)"
)
REVERT_PREF = re.compile(
    r"(?:撤销|撤回|恢复|退回|回到)(?:刚才|上一步|原来|之前)(?:的)?(?:口味|偏好|条件|设置)|(?:撤销|撤回)(?:刚才)?(?:的)?(?:口味|偏好)"
)
DRAFT_UNDO_PHRASE = re.compile(
    r"撤销(?:刚才)?(?:的)?(?:加菜|减菜|操作|调整|那道)?|撤回(?:刚才)?(?:的)?(?:加菜|减菜|操作|调整|那道)?|退回上一步|刚才点错了|点错了(?:，|,)?"
)
REMOVAL_PATTERNS = (
    re.compile(rf"(?:去掉|去除|取消|删除|减去|不用|撤掉)(?:那个|这个)?({GROUP_WORDS})"),
    re.compile(rf"把(?:那个|这个)?({GROUP_WORDS})(?:口味|标签|偏好)?(?:去掉|去除|取消|删除|拿掉|撤掉)"),
    re.compile(r"(?:不要|不吃|别要|吃腻了)(?:那个|这个)?(清淡|咸鲜|酸甜|酱香|甜口|清香)(?:口味|标签|偏好)?"),
    re.compile(r"(?:不要|别要|吃腻了)(?:那个|这个)?(香辣)(?:口味|标签|偏好)?了"),
)
REMOVAL_PHRASE = re.compile(
    rf"去掉|撤掉|移除|删掉|不点|退菜|退掉|不要了|不要(?!香菜|葱|蒜|姜|花椒|麻|辣|糖|冰|油|盐|醋|花生)|取消(?!过敏|忌口)|减[少去点掉]?|少[点要来](?!辣|油|盐|糖|冰|葱|蒜)|少{QTY_NUM_RE}\s*{UNIT_RE}"
)
DECREMENT_PHRASE = re.compile(rf"减[少去点掉]?|少[点要来](?!辣|油|盐|糖|冰|葱|蒜)|少{QTY_NUM_RE}\s*{UNIT_RE}")
SET_QTY_SUFFIX_RE = re.compile(rf"(?:只要|只点|只留|仅留|改成|改为|调成|调为|变成|变为|加到|减到)\s*{QTY_NUM_RE}\s*{UNIT_RE}")
NOTE_CUE_RE = re.compile(
    r"(?:少油|少盐|少辣|微辣|免辣|不放辣|不要辣|重辣|特辣|少麻|免葱|不要葱|免蒜|不要蒜|免香菜|不要香菜|免花生|不要花生|单独盛放|分开盛放|分开烹制|热饮|温热|常温|去冰|少冰|少糖|无糖)"
)
EXPLICIT_NOTE_TAIL_RE = re.compile(r"(?:备注|要求|写法|做法)[：:\s]*([^，。！？；\n]{2,40})")


CLEAR_DRAFT_INTENT_RE = re.compile(r"清空(?:草稿|餐单|点餐|购物|全部)?|清除(?:草稿|餐单)|重置(?:草稿|餐单)")
CLEAR_CONFIRM_EXPLICIT_RE = re.compile(
    r"(?:确认|确定|是的|真的|立即|执行|马上).{0,4}(?:清空|清除|重置)(?:草稿|餐单|全部)?|(?:清空|清除|重置)(?:草稿|餐单).{0,4}(?:确认|确定)"
)
UNRECORDED_STORE_INFO_RE = re.compile(
    r"停车(?:费|场|位)?|泊车|Wi-?Fi|wifi|无线网|包[间厢](?:费|低消)?|最低消费|店在哪|地址|位置在哪|怎么走|地铁|公交|"
    r"支付宝|微信(?:支付|付款)|团购|代金券|优惠券|插座|充电宝|无障碍|宠物|带狗|带猫|外带酒水|自带酒水|开瓶费|外卖|送餐|刷卡|POS|宝宝餐具|婴儿车"
)
OUT_OF_SCOPE_RE = re.compile(
    r"天气|气温|下雨|几度|股票|基金|大盘|彩票|写代码|Python|Java|SQL|编程|写作文|写诗|翻译|英语|英文|新闻|热搜|总统|"
    r"高数|微积分|方程|机票|火车票|酒店攻略|讲个?笑话|脑筋急转弯|电影|电视剧|小说|游戏|王者荣耀|原神|唱歌|星座|算命|旅游|考驾照|考研|买房"
)


def encode(value):
    def _default(item):
        if isinstance(item, date):
            return item.isoformat()
        if isinstance(item, Decimal):
            if item.is_finite():
                return int(item) if item == item.to_integral_value() else float(item)
            return str(item)
        return str(item)

    return json.dumps(value, ensure_ascii=False, default=_default)


def boundary_reply(text, has_dish_mentions=False):
    """Return deterministic (event_code, reason_code, reply_text) for out-of-scope or unrecorded store questions."""
    if has_dish_mentions or asks_extra(text) or requested_actions(text) or faq_reply(text, None):
        return None
    if UNRECORDED_STORE_INFO_RE.search(text):
        return (
            "AI_ESCALATION",
            "STORE_INFO_UNRECORDED",
            "抱歉，门店目前暂未向系统录入该项补充规则或现场设施信息（如停车收费、Wi-Fi、包间低消、外带酒水或宠物规定等），"
            "建议联系前厅工作人员或点击「呼叫服务员」现场核实。您也可以继续问我今日菜品推荐、配料来源或本桌账单。",
        )
    if OUT_OF_SCOPE_RE.search(text) and not re.search(r"菜|吃|喝|辣|鲜|甜|淡|汤|面|饭|点餐|下单|结账|买单|菜单", text):
        return (
            "AI_REFUSAL",
            "OUT_OF_SCOPE",
            "抱歉，我是一桌好菜的点餐助手，超出门店点餐与餐饮服务范围的问题（如天气查询、编写代码或生活百科）暂无法处理。"
            "您可以让我帮您按人数与口味搭配一桌菜、查询菜品价格余量与配料溯源、调整草稿备注，或核对餐单与发起结账/加水催菜。",
        )
    return None


def load_json(value, default):
    return json.loads(value) if isinstance(value, str) else value or default


def parse_party_size(text):
    """Extract explicit total party size from colloquial Chinese phrasing."""
    if SOLO_PEOPLE.search(text):
        return 1
    if m := re.search(r"([一二两俩三仨四五六七八九十0-9]+)\s*大(?:人)?(?:[一二两俩三仨四五六七八九十0-9]*)[、，,和跟与]?\s*([一二两俩三仨四五六七八九十0-9]+)\s*(?:小(?:孩|朋?友|宝宝)?|儿童|娃)", text):
        total = number(m[1]) + number(m[2])
        if 1 <= total <= 20:
            return total
    if m := SET_PEOPLE.search(text):
        val = number(m[1])
        if 1 <= val <= 20:
            return val
    if m := re.search(r"([\d一二两俩三仨四五六七八九十]+)\s*(?:个)?[人位]", text):
        val = number(m[1])
        if 1 <= val <= 20:
            return val
    return None


def parse_removed_exclusions(text, aliases):
    removed = set()
    for clause in re.split(r"[，。！？；,!;]", text):
        if re.search(r"吗|\?|会不会|有没有|含|有.*吗", clause):
            continue
        if not (re.search(r"取消|去掉|去除|移除|解除|不再|没有|不用避|可以吃|不过敏|不忌口", clause) and re.search(r"过敏|忌口|可以吃", clause)):
            continue
        for label in aliases | {"海鲜": ""}:
            if label not in clause:
                continue
            codes = ("MARINE_FISH", "CRUSTACEAN", "MOLLUSC", "SEA_CUCUMBER") if label == "海鲜" else (aliases[label],)
            removed.update(code for code in codes if code)
    return removed


def parse_budget_yuan(text, people_count=None):
    per_person = re.search(r"人均\s*([0-9]+)\s*[元块]?", text)
    if per_person:
        return int(per_person[1]) * max(1, people_count or 1)
    direct = (
        re.search(r"([0-9]+)\s*[元块]", text)
        or re.search(r"(?:预算(?:约|大概|大约|控制在|提到|调到|改成|设为)?|不超过|控制在|最多(?:花)?|别超)\s*([0-9]+)", text)
        or re.search(r"([0-9]+)\s*(?:以内|以下|封顶)", text)
    )
    if direct:
        return int(direct[1])
    cn = re.search(r"([一二两三四五六七八九])\s*百(?:\s*([一二三四五六七八九]))?\s*[元块以内]?", text)
    if cn:
        return number(cn[1]) * 100 + (number(cn[2]) * 10 if cn[2] else 0)
    return None


def requested_category(text):
    if re.search(r"整桌|搭配一桌|荤素搭配|[一二两俩三仨四五六七八九十\d]+菜[一二两三四五六七八九十\d]+汤", text):
        return ""
    for pattern, category in (
        (r"饮品|饮料|喝什么|喝点|喝的|茶饮|果汁", "DRINK"),
        (r"甜品|甜点|饭后甜", "DESSERT"),
        (r"小吃|点心", "SNACK"),
        (r"主食|米饭|炒饭|面食|拌面|面条|小笼包", "STAPLE"),
        (r"汤羹|汤品|来(?:一|碗)?[个道碗]?汤|什么汤|推荐.{0,6}汤|配.{0,3}汤", "SOUP"),
        (r"凉菜|冷菜|下酒凉菜", "COLD"),
        (r"(?<!荤)素菜|青菜|时蔬", "VEGETABLE"),
        (r"荤菜|硬菜|招牌菜", "MAIN"),
    ):
        if re.search(pattern, text):
            return category
    return ""


def asks_extra(text):
    return bool(requested_category(text))


def requested_actions(text):
    actions = []
    if re.search(r"采用(?:这|该)|按(?:这套|这份|这个|刚才的|推荐的).{0,8}(?:搭配|方案|来|[。！]?$)|整桌.{0,4}(?:加入|放进)", text):
        actions.append("apply_plan")
    if re.search(r"(?:下单|送厨|提交订单)(?:了[吗没]|没有|成功了吗)", text):
        actions.append("meal_status")
    elif (
        re.search(
            r"下单|送厨|确认餐单|核对.{0,4}餐单|确认订单|提交订单|(?:看|查|核对).{0,6}草稿|(?:看看|查查|查看|看下|看一眼).{0,4}(?:当前|本桌)?餐单|(?:已选|点了|选了).{0,3}(?:哪些|什么|几道)",
            text,
        )
        and not re.search(r"(?:不|不要|不用|先别|别急着|未|没有|还没)(?:急着|先)?(?:下单|送厨|提交订单)|上菜|进度|做好|上了", text)
    ):
        actions.append("review_order")
    if (
        re.search(
            r"买单|结账|账单|统一结算|合并结账|一起结|去结算|这桌.{0,8}多少钱|(?:现在|总共|一共).{0,6}多少钱|(?:人均|每[个位]?人|AA|aa).{0,8}(?:多少|怎么算|分摊)",
            text,
        )
        and not re.search(r"(?:不|先别|取消|不用|暂停)(?:急着)?(?:买单|结账|结算)", text)
    ):
        actions.append("review_checkout")
    return actions


def find_dish_mentions(text, dishes):
    """Find exact dish names first, then unambiguous short aliases on untouched spans."""
    taken, found = [], []
    by_name = {r["name"]: r for r in dishes}
    for row in sorted(dishes, key=lambda r: -len(r["name"])):
        name = row["name"]
        start = 0
        while (pos := text.find(name, start)) != -1:
            end = pos + len(name)
            if not any(s < end and pos < e for s, e in taken):
                taken.append((pos, end))
                found.append((pos, end, row))
            start = end
    for alias in sorted(DISH_ALIASES, key=len, reverse=True):
        row = by_name.get(DISH_ALIASES[alias])
        if not row:
            continue
        start = 0
        while (pos := text.find(alias, start)) != -1:
            end = pos + len(alias)
            if not any(s < end and pos < e for s, e in taken):
                taken.append((pos, end))
                found.append((pos, end, row))
            start = end
    found.sort(key=lambda item: item[0])
    return found


def extract_modifier_cues(segment):
    """Extract canonical modifier option names hinted in natural Chinese text."""
    hits = []
    for cue, option_name in MODIFIER_ALIASES:
        if cue in segment and option_name not in hits:
            hits.append(option_name)
    return hits


def resolve_ordinal_positions(text, cand_count):
    """Resolve explicit ordinals like 第一、三道 or 最后一道 against candidate list length."""
    if not cand_count:
        return []
    positions = []
    for match in COMPOUND_ORDINAL_GROUP.finditer(text):
        for raw_num in re.findall(r"[一二两三四五六七八九十1-9]", match[1]):
            pos = number(raw_num)
            if 1 <= pos <= cand_count and pos not in positions:
                positions.append(pos)
    if positions:
        return positions
    for match in ORDINAL.finditer(text):
        pos = number(match[1])
        if 1 <= pos <= cand_count and pos not in positions:
            positions.append(pos)
    if not positions and TAIL_ORDINAL.search(text):
        positions.append(cand_count)
    return positions


def extract_note_and_ack(text):
    ack = bool(
        re.search(
            r"确认(?:知晓)?(?:提醒|过敏|忌口)|仍然?(?:加|点|要|放)|照常?(?:加|点|要|放)|照样(?:加|点|要|放)|不怕.*(?:加|点)|分开(?:盛放|做|烹)",
            text,
        )
    )
    note = ""
    if explicit := EXPLICIT_NOTE_TAIL_RE.search(text):
        note = explicit[1].strip()
    if not note:
        cues = NOTE_CUE_RE.findall(text)
        note = "、".join(dict.fromkeys(cues))[:120]
    return note, ack


def extract_dish_changes(text, dishes, candidates, draft_quantities, last_draft_dish_id=None):
    removal_words = ("去掉", "撤掉", "移除", "删掉", "不点", "退菜", "退掉", "不要了")
    has_removal = bool(REMOVAL_PHRASE.search(text))
    add_words = ("点", "选", "来", "加", "放进", "再来", "来一", "点一", "各来", "各点", "各要", "都要")
    qa_question = bool(
        re.search(r"特点|对比|比较|区别|哪个好|怎么选|选哪个|能吃吗|可以吃吗|多少钱|什么价|贵不贵|介绍|了解|先看看|有什么|含有|含.*吗|过敏吗", text)
    )
    set_qty_anywhere = bool(SET_QTY_SUFFIX_RE.search(text))
    explicit_add_intent = bool(
        re.search(
            rf"(?:帮我|请)?(?:点|选|来|加|放进|再来|各[来要加点])[一二两俩三仨四五六七八九十0-9]*{UNIT_RE}?|(?:加入|添加到?)草稿|都(?:要|点|加)|(?:我要|给我|想吃|想要)(?!了解|查|问|看|推荐|对比|比较)",
            text,
        )
    )
    note_or_mod_intent = bool(EXPLICIT_NOTE_TAIL_RE.search(text) or NOTE_CUE_RE.search(text) or extract_modifier_cues(text))
    note, ack = extract_note_and_ack(text)

    if qa_question and not explicit_add_intent and not has_removal and not set_qty_anywhere:
        return []

    each_qty_match = re.search(rf"各[来要加点]?\s*{QTY_NUM_RE}\s*{UNIT_RE}?", text)
    shared_qty = number(each_qty_match[1]) if each_qty_match else None

    if candidates and ALL_RECOMMENDED.search(text) and not has_removal:
        qty = shared_qty or 1
        return [
            {
                "action": "add",
                "dish_id": cand["id"],
                "quantity": min(20, qty),
                "note": note,
                "acknowledge_conflicts": ack,
                "modifier_labels": extract_modifier_cues(text),
            }
            for cand in candidates[:6]
        ]

    ordinals = list(ORDINAL.finditer(text))
    positions = resolve_ordinal_positions(text, len(candidates))
    if positions and not find_dish_mentions(text, dishes) and (
        any(w in text for w in add_words) or has_removal or shared_qty or set_qty_anywhere or note_or_mod_intent
    ):
        changes, seen = [], set()
        for idx, pos in enumerate(positions):
            cand = candidates[pos - 1]
            tail = text
            if idx < len(ordinals):
                next_start = ordinals[idx + 1].start() if idx + 1 < len(ordinals) else len(text)
                tail = text[ordinals[idx].end() : next_start]
            set_m = SET_QTY_SUFFIX_RE.search(tail)
            qty_m = re.search(rf"{QTY_NUM_RE}\s*{UNIT_RE}", tail)
            local_mods = extract_modifier_cues(tail if len(positions) > 1 else text)
            tail_note = NOTE_CUE_RE.findall(tail if len(positions) > 1 else text)
            local_note = "、".join(dict.fromkeys(tail_note))[:120] if tail_note else note
            in_draft = cand["id"] in draft_quantities
            if set_m:
                action = "set"
                qty = number(set_m[1])
            elif not (has_removal or any(w in tail for w in add_words) or qty_m or shared_qty) and in_draft and (local_note or local_mods):
                action = "note"
                qty = draft_quantities[cand["id"]]
            elif REMOVAL_PHRASE.search(tail) or has_removal:
                action = "remove"
                qty = number(qty_m[1]) if qty_m else (1 if DECREMENT_PHRASE.search(tail) else draft_quantities.get(cand["id"], 1))
            elif any(w in text for w in add_words) or qty_m or shared_qty:
                action = "add"
                qty = number(qty_m[1]) if qty_m else (shared_qty or 1)
            else:
                continue
            if (cand["id"], action) not in seen:
                seen.add((cand["id"], action))
                changes.append(
                    {
                        "action": action,
                        "dish_id": cand["id"],
                        "quantity": max(0 if action == "set" else 1, min(20, qty)),
                        "note": local_note,
                        "acknowledge_conflicts": ack,
                        "modifier_labels": local_mods,
                    }
                )
        if changes:
            return changes[:6]

    mentions = find_dish_mentions(text, dishes)
    if not mentions and not positions and last_draft_dish_id and last_draft_dish_id in draft_quantities:
        if re.search(r"(?:刚(?:才|刚)?(?:加|点)的|最后(?:加|点)的)(?:那道|那个)?(?:菜)?(?:不要了|去掉|撤掉|删掉|算了)", text):
            return [{"action": "remove", "dish_id": last_draft_dish_id, "quantity": draft_quantities[last_draft_dish_id], "note": "", "acknowledge_conflicts": False}]

    clause_bounds: list[tuple[int, int]] = []
    pos = 0
    for sep in re.finditer(r"[，。！？；,!;]+|(?:另外|顺便)", text):
        if sep.start() > pos:
            clause_bounds.append((pos, sep.start()))
        pos = sep.end() if sep.group(0)[0] in "，。！？；,!;" else sep.start()
    if pos < len(text):
        clause_bounds.append((pos, len(text)))
    if not clause_bounds:
        clause_bounds = [(0, len(text))]

    clause_question_re = re.compile(
        r"(?:哪个(?:不辣|更|好)|哪道(?:不辣|更|好)|辣不辣|辣吗|什么区别|有什么区别|对比|比较|含有?.*吗|过敏吗|能吃吗|可以吃吗|多少钱|什么价|贵不贵|怎么样|好不好|介绍一下|讲讲)"
    )
    clause_order_re = re.compile(
        rf"放进|加入|再来|来[一二两俩三仨四五六七八九十0-9]*{UNIT_RE}|点[一二两俩三仨四五六七八九十0-9]*{UNIT_RE}|各[来要加点]|都要"
        r"|(?:^|[，。！？；,!;]\s*|先|再|顺便|另外|也|还)(?:帮我|请)?(?:点|加|来|选|要)(?!了解|查|问|看|推荐|对比|比较)"
        r"|(?:我要|给我|想吃|想要)(?!了解|查|问|看|推荐|对比|比较)"
    )

    merged_bounds: list[tuple[int, int]] = []
    for cs, ce in clause_bounds:
        seg = text[cs:ce]
        is_note_cont = (
            bool(merged_bounds)
            and not any(cs <= ms < ce for ms, _, _ in mentions)
            and not clause_order_re.search(seg)
            and not re.search(rf"{QTY_NUM_RE}\s*{UNIT_RE}", seg)
            and not REMOVAL_PHRASE.search(seg)
            and not clause_question_re.search(seg)
            and not seg.rstrip().endswith(("？", "?"))
            and bool(EXPLICIT_NOTE_TAIL_RE.search(seg) or NOTE_CUE_RE.search(seg) or extract_modifier_cues(seg))
        )
        if is_note_cont:
            prev_cs, _ = merged_bounds[-1]
            merged_bounds[-1] = (prev_cs, ce)
        else:
            merged_bounds.append((cs, ce))
    clause_bounds = merged_bounds

    def _clause_for_span(span_start: int) -> tuple[int, int, str]:
        for cs, ce in clause_bounds:
            if cs <= span_start < ce:
                return cs, ce, text[cs:ce]
        return 0, len(text), text

    if len(mentions) >= 1:
        changes, merged = [], {}
        for idx, (start, end, dish) in enumerate(mentions):
            c_start, c_end, clause_text = _clause_for_span(start)
            prev_end = max(c_start, mentions[idx - 1][1] if idx > 0 else 0)
            next_start = min(c_end, mentions[idx + 1][0] if idx + 1 < len(mentions) else len(text))
            prefix, suffix = text[prev_end:start], text[end:next_start]
            local_prefix = re.split(r"[，。！？；,!;]|(?:和|与|以及|再来|还有|再加|外加)", prefix)[-1]
            local_suffix = re.split(
                r"[，。！？；,!;]\s*(?:再|还有|另外|外加|来|点|加)|(?:和|与|以及|再来|还有|再加|外加)", suffix
            )[0]
            clause_rm = bool(REMOVAL_PHRASE.search(clause_text))
            local_rm = bool(REMOVAL_PHRASE.search(local_prefix) or REMOVAL_PHRASE.search(local_suffix))
            swap_out = bool(
                re.search(r"换(?:成|为)|改换", local_suffix)
                and idx + 1 < len(mentions)
                and mentions[idx + 1][0] < c_end
            )
            swap_in = bool(
                re.search(r"换(?:成|为)|改换", local_prefix)
                and idx > 0
                and mentions[idx - 1][0] >= c_start
            )
            set_m = SET_QTY_SUFFIX_RE.search(local_suffix)
            clause_qty_unit = bool(re.search(rf"{QTY_NUM_RE}\s*{UNIT_RE}", clause_text))
            clause_has_order = bool(
                any(w in clause_text for w in removal_words)
                or clause_rm
                or swap_out
                or swap_in
                or set_m
                or clause_qty_unit
                or clause_order_re.search(clause_text)
            )
            clause_is_pure_qa = bool(
                (clause_question_re.search(clause_text) or clause_text.rstrip().endswith(("？", "?")))
                and not clause_has_order
                and not clause_qty_unit
            )
            in_draft = dish["id"] in draft_quantities
            clause_mentions_count = sum(1 for ms, _, _ in mentions if c_start <= ms < c_end)
            clause_note_cues = NOTE_CUE_RE.findall(clause_text)
            clause_explicit_note = EXPLICIT_NOTE_TAIL_RE.search(clause_text)
            clause_has_note = bool(clause_note_cues or clause_explicit_note or extract_modifier_cues(clause_text))
            if clause_is_pure_qa:
                continue
            if not clause_has_order and not (clause_has_note and in_draft):
                continue

            local_add = any(w in local_prefix or w in local_suffix for w in ("点", "加", "来", "放进", "加入", "都要"))
            local_cues = NOTE_CUE_RE.findall(local_prefix + " " + local_suffix)
            local_mods = extract_modifier_cues(local_prefix + " " + local_suffix)
            explicit_clause_note = EXPLICIT_NOTE_TAIL_RE.search(local_suffix)
            item_note = (
                explicit_clause_note[1].strip()[:120]
                if explicit_clause_note
                else (
                    "、".join(dict.fromkeys(local_cues))[:120]
                    if local_cues
                    else (
                        clause_explicit_note[1].strip()[:120]
                        if (clause_explicit_note and clause_mentions_count == 1)
                        else ("、".join(dict.fromkeys(clause_note_cues))[:120] if (clause_note_cues and clause_mentions_count == 1) else "")
                    )
                )
            )

            if set_m:
                action = "set"
                qty = number(set_m[1])
            elif not (local_rm or local_add or swap_out or swap_in or clause_rm or clause_order_re.search(clause_text) or clause_qty_unit) and in_draft and (item_note or local_mods):
                action = "note"
                qty = draft_quantities[dish["id"]]
            elif swap_out:
                action = "remove"
                qty = draft_quantities.get(dish["id"], 1)
            elif local_rm or (clause_rm and not swap_in and not local_add and not re.search(rf"{QTY_NUM_RE}\s*{UNIT_RE}", local_prefix + local_suffix)):
                action = "remove"
                qty_suffix = re.search(rf"{QTY_NUM_RE}\s*{UNIT_RE}", local_suffix)
                qty_prefixes = re.findall(rf"{QTY_NUM_RE}\s*{UNIT_RE}", local_prefix)
                qty = (
                    number(qty_suffix[1])
                    if qty_suffix
                    else (number(qty_prefixes[-1]) if qty_prefixes else (1 if DECREMENT_PHRASE.search(local_prefix + local_suffix) else draft_quantities.get(dish["id"], 1)))
                )
            elif swap_in or local_add or clause_has_order or clause_qty_unit:
                action = "add"
                qty_suffix = re.search(rf"{QTY_NUM_RE}\s*{UNIT_RE}", local_suffix)
                qty_prefixes = re.findall(rf"{QTY_NUM_RE}\s*{UNIT_RE}", local_prefix)
                qty = number(qty_suffix[1]) if qty_suffix else (number(qty_prefixes[-1]) if qty_prefixes else (shared_qty or 1))
            else:
                continue

            key = (dish["id"], action)
            if key in merged:
                if action in {"add", "remove"}:
                    merged[key]["quantity"] = min(20, merged[key]["quantity"] + max(1, qty))
                if item_note and not merged[key]["note"]:
                    merged[key]["note"] = item_note
                for mod_label in local_mods:
                    if mod_label not in merged[key]["modifier_labels"]:
                        merged[key]["modifier_labels"].append(mod_label)
            else:
                merged[key] = {
                    "action": action,
                    "dish_id": dish["id"],
                    "quantity": max(0 if action == "set" else 1, min(20, qty)),
                    "note": item_note,
                    "acknowledge_conflicts": ack,
                    "modifier_labels": local_mods,
                }
                changes.append(merged[key])
        return changes[:6]
    return []


def faq_reply(text, state):
    if re.search(r"(?:人均|每[个位]?人|AA|aa).{0,8}(?:多少|怎么算|分摊)", text) and state:
        gc = max(1, int((state.get("visit") or {}).get("guest_count") or 1))
        bill = state.get("estimated_bill") or state.get("bill") or {}
        payable = bill.get("payable_fen") or 0
        if payable > 0:
            per_yuan = f"{payable / gc / 100:.1f}".removesuffix(".0")
            return f"本桌目前预计应付 ¥{payable/100:g}，按 {gc} 位用餐参考 AA 人均约 ¥{per_yuan}/位。"
        return "目前餐单和已点菜品都还空着，选菜后我随时帮您计算整桌与 AA 人均金额。"
    if re.search(r"打折|折扣|优惠|会员价|会员日|周二.{0,4}折|省.{0,3}钱", text):
        base = "本店普通顾客每周二享 9 折（其余营业日原价），会员每桌享 8.8 折、每周二会员日享 7.9 折。"
        if state and state.get("bill"):
            bill = state["bill"]
            kind = {
                "GUEST_TUESDAY": "周二普通顾客 9 折",
                "GUEST_STANDARD": "普通顾客原价",
                "MEMBER": "会员 8.8 折",
                "MEMBER_TUESDAY": "周二会员日 7.9 折",
            }.get(bill["discount_kind"], "当前优惠")
            est = state.get("estimated_bill") or bill
            if est["subtotal_fen"] > 0:
                return f"{base} 您这桌当前按「{kind}」计算，预计应付 ¥{est['payable_fen']/100:g}（原价 ¥{est['subtotal_fen']/100:g}）。"
            return f"{base} 您这桌当前适用「{kind}」。"
        return base
    if re.search(r"营业时间|几点关门|几点开门|开发票|打包", text):
        return "本店营业时间为每日 10:30–22:00；餐毕如需打包盒或开具发票，可点击或告知呼叫前厅服务员处理。"
    return None
