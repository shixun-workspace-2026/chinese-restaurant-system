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
    "口味重": "酱香", "重口": "酱香", "甜一点": "甜口", "甜一些": "甜口", "甜的": "甜口",
    "清口": "清淡", "淡一点": "清淡", "淡一些": "清淡", "不油腻": "清淡",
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
