from collections import defaultdict

from app.db import all_rows

GROUPS = {
    "清淡": ("清淡", "清鲜"),
    "咸鲜": ("咸鲜", "咸香", "咸甜", "腊香"),
    "香辣": ("香辣", "微辣", "麻辣", "鲜辣", "酸辣"),
    "酸甜": ("酸甜",),
    "酱香": ("酱香", "葱香", "蒜香", "发酵香"),
    "甜口": ("甜口", "奶香"),
    "清香": ("茶香", "果香", "笋香", "糟香"),
}
LABELS = {name: group for group, names in GROUPS.items() for name in (group, *names)}
SPOKEN = LABELS | {
    "吃辣": "香辣", "带辣": "香辣", "辣一点": "香辣", "辣一些": "香辣", "辣的": "香辣",
    "偏辣": "香辣", "辣菜": "香辣", "加辣": "香辣", "辛辣": "香辣", "重辣": "香辣",
    "微辣点": "香辣", "有点辣": "香辣", "爱吃辣": "香辣", "辣口味": "香辣",
    "口味重": "酱香", "重口": "酱香", "重口味": "酱香", "浓油赤酱": "酱香", "酱味": "酱香", "醇厚": "酱香",
    "甜一点": "甜口", "甜一些": "甜口", "甜的": "甜口", "甜味": "甜口", "甘甜": "甜口", "偏甜": "甜口", "奶味": "甜口",
    "酸甜口": "酸甜", "酸甜味": "酸甜", "开胃": "酸甜",
    "咸鲜口": "咸鲜", "咸口": "咸鲜", "鲜美": "咸鲜", "鲜香": "咸鲜", "鲜味": "咸鲜",
    "清口": "清淡", "淡一点": "清淡", "淡一些": "清淡", "淡口": "清淡", "不油腻": "清淡",
    "清爽": "清淡", "不腻": "清淡", "清淡点": "清淡", "清润": "清淡", "原味": "清淡", "本味": "清淡",
    "清甜": "清香", "花香": "清香",
}


def catalog(db):
    rows = all_rows(db, "SELECT id,name FROM taste_tag ORDER BY id")
    by_group = defaultdict(list)
    for row in rows:
        if group := LABELS.get(row["name"]):
            by_group[group].append(row["id"])
    return [
        {"id": next((r["id"] for r in rows if r["name"] == name), ids[0]), "name": name, "taste_ids": ids}
        for name in GROUPS if (ids := by_group[name])
    ]


def groups_for_ids(groups, ids):
    picked = set(ids)
    return [group["name"] for group in groups if picked.intersection(group["taste_ids"])]


def named_groups(tags):
    return list(dict.fromkeys(LABELS[t["name"]] for t in tags if t.get("name") in LABELS))
