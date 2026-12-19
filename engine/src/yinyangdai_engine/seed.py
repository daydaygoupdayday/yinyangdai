# -*- coding: utf-8 -*-
"""首次运行时写入一套贴近原程序的演示数据。

数据规模与结构对齐原「阴阳代」本地工作台：角色档案、御魂库存（数千枚）、
式神目录与收藏、游戏资产、阴阳寮、任务清单、评分标准、藏宝阁商品、碎片。
"""
from __future__ import annotations

import random
from typing import Any

from . import __version__
from .storage import MockStore

random.seed(20261115)

# ---------------------------------------------------------------- 式神目录 ----
# 稀有度 -> 式神列表（贴近阴阳师国服命名，用于收藏/碎片/图鉴展示）
SHIKIGAMI_CATALOG: dict[str, list[str]] = {
    "UR": ["天照", "须佐之男"],
    "SP": [
        "黑晴明", "白藏主", "少羽大天狗", "炼狱茨木童子", "御怨般若", "待宵姑获鸟",
        "墨染玉藻前", "神堕八岐大蛇", "龙吟铃鹿御前", "晨晖薰", "纺愿缘结神", "心友犬神",
        "空相面灵气", "禅心云外镜", "龙珧", "灼华桃花妖", "神启荒", "修罗天剑",
        "花合战神", "雪御前", "松虫", "蝎女", "万兵漆", "影鳄", "金福小神",
        "青行灯SP", "不知火SP", "紧那罗", "浮世青行灯", "鬼切SP", "山风SP",
        "大岳丸SP", "两面佛SP", "一目连SP", "荒川之主SP", "花鸟卷SP", "辉夜姬SP",
        "御馔津SP", "妖刀姬SP", "般若SP", "兵俑SP", "镰鼬SP", "山兔SP",
        "座敷童子SP", "八百比丘尼SP", "晴明SP", "神乐SP", "博雅SP", "镜姬SP",
        "追月神SP", "食发鬼SP",
    ],
    "SSR": [
        "玉藻前", "荒", "不知火", "两面佛", "御馔津", "花鸟卷", "辉夜姬", "山风",
        "妖刀姬", "大天狗", "荒川之主", "一目连", "青行灯", "阎魔", "雪女", "茨木童子",
        "酒吞童子", "般若", "兵俑", "镰鼬", "山兔", "座敷童子", "椒图", "吸血姬",
        "鬼使黑", "鬼使白", "判官", "白狼", "犬神", "姑获鸟", "黑童子", "白童子",
        "食梦貘", "凤凰火", "骨女", "管狐", "独眼小僧", "铁鼠", "九命猫", "蝴蝶精",
        "萤草", "桃花妖", "樱花妖", "鲤鱼精", "河童", "童男", "童女", "山童",
        "石距", "年", "贪", "嗔", "痴", "爱", "恶", "仇", "欲", "念",
        "孟婆", "跳跳哥哥", "跳跳妹妹", "丑时之女", "清姬", "以津真天", "鸩", "兵俑",
        "雨女", "雪幽魂", "般若", "饿鬼", "饿女", "天邪鬼赤", "天邪鬼青", "天邪鬼黄",
        "天邪鬼紫", "帚神", "三目童子", "首无", "灯笼鬼", "古笼火", "提灯小僧",
    ],
    "SR": [
        "二口女", "猫掌柜", "海坊主", "青坊主", "赤舌", "水虎", "夜叉", "鬼女红叶",
        "妖狐", "傀儡师", "青蛙瓷器", "惠比寿", "犬神", "饿鬼", "首无", "灯笼鬼",
        "兵俑", "椒图", "山兔", "座敷童子", "雨女", "食发鬼", "铁鼠", "九命猫",
        "蝴蝶精", "萤草", "桃花妖", "鲤鱼精", "河童", "童男", "童女", "山童",
        "孟婆", "丑时之女", "清姬", "以津真天", "鸩", "管狐", "独眼小僧", "凤凰火",
        "骨女", "白狼", "吸血姬", "判官", "鬼使黑", "鬼使白", "黑童子", "白童子",
        "食梦貘", "般若", "雪女", "天邪鬼赤", "天邪鬼青", "天邪鬼黄", "天邪鬼紫",
        "帚神", "三目童子", "古笼火", "提灯小僧", "跳跳哥哥", "跳跳妹妹", "饿女",
        "水灵", "木灵", "火灵", "土灵", "风灵",
    ],
    "R": [
        "天邪鬼赤", "天邪鬼青", "天邪鬼黄", "天邪鬼紫", "帚神", "灯笼鬼", "古笼火",
        "提灯小僧", "食发鬼", "铁鼠", "九命猫", "蝴蝶精", "萤草", "鲤鱼精", "河童",
        "童男", "童女", "山童", "独眼小僧", "管狐", "三目童子", "首无", "饿鬼",
        "跳跳哥哥", "跳跳妹妹", "丑时之女", "水虎", "赤舌", "青蛙瓷器", "兵俑",
        "椒图", "山兔", "座敷童子", "雨女", "孟婆", "般若", "白狼", "吸血姬",
        "判官", "鬼使黑", "鬼使白", "黑童子", "白童子", "食梦貘", "凤凰火", "骨女",
        "犬神", "以津真天", "鸩", "妖狐", "傀儡师", "海坊主", "青坊主", "夜叉",
        "鬼女红叶", "猫掌柜", "二口女", "惠比寿", "饿女", "水灵", "木灵", "火灵",
        "土灵", "风灵", "山鼠", "海鼠", "风鼠", "雨鼠", "雪鼠", "雷鼠", "虹鼠", "云鼠",
    ],
    "联动": [
        "灶门炭治郎", "灶门祢豆子", "我妻善逸", "嘴平伊之助", "富冈义勇", "蝴蝶忍",
        "炼狱杏寿郎", "上弦之叁", "五条悟", "虎杖悠仁", "伏黑惠", "钉崎野蔷薇",
        "夏目", "猫咪老师", "葵", "柴田", "百鬼丸", "多罗罗", "孙悟空", "唐三藏",
        "沙悟净", "猪八戒", "白龙马", "哪吒",
    ],
}

# -------------------------------------------------------------- 御魂套装 ----
SOUL_SETS = [
    "针女", "破势", "心眼", "网切", "三味", "轮入道", "狰", "夜刀神",
    "火灵", "招福猫", "被服", "涅槃", "树妖", "珍珠", "镜姬", "魅妖",
    "魍魉之匣", "雪幽魂", "冰室", "钟灵", "地藏像", "日女巳时", "蚌精",
    "薙魂", "骰子鬼", "木魅", "返魂香", "狂骨", "伤魂鸟", "阴摩罗",
    "青女房", "世阿弥", "暮光", "海月", "樱色妖灵", "猫掌柜",
]

MAIN_ATTRS = ["攻击", "生命", "防御", "速度", "暴击", "暴击伤害", "效果命中", "效果抵抗"]
SUB_ATTRS = [
    "攻击", "攻击加成", "生命", "生命加成", "防御", "防御加成",
    "速度", "暴击", "暴击伤害", "效果命中", "效果抵抗",
]
# 号位 -> 允许主属性
POS_MAIN = {
    1: ["攻击"],
    2: ["攻击", "生命", "防御", "速度"],
    3: ["防御"],
    4: ["攻击", "生命", "防御", "效果命中", "效果抵抗"],
    5: ["生命"],
    6: ["暴击", "暴击伤害", "攻击", "生命", "防御"],
}

# -------------------------------------------------------------- 任务清单 ----
DAILY_TASKS = [
    ("25", "大神·每日福利", "每日签到领取福利"),
    ("01", "祈愿碎片", "祈愿活动领取碎片"),
    ("02", "寮资金领取", "领取当日寮资金"),
    ("03", "商店每日礼包", "购买商店每日礼包"),
    ("05", "好友·吉闻", "与好友互赠吉闻"),
    ("09", "寮三十", "完成寮三十次集体任务"),
]
WEEKLY_TASKS = [
    ("11", "秘卷之战", "每周秘卷挑战"),
    ("12", "地域鬼王", "击败地域鬼王"),
    ("13", "狩猎之证", "完成狩猎任务"),
    ("14", "百鬼夜行", "参与百鬼奕"),
]

# ---------------------------------------------------------- 评分标准预设 ----
SCORE_STANDARDS = [
    {"id": "mid", "name": "中练度标准", "desc": "兼顾输出与生存的主流御魂评分", "builtin": True},
    {"id": "speed", "name": "速度的标准", "desc": "以速度副属性为核心的拉条御魂评分", "builtin": True},
    {"id": "pve", "name": "副本输出标准", "desc": "PVE 输出式神御魂评分", "builtin": True},
    {"id": "boss", "name": "首领御魂标准", "desc": "土蜘蛛/荒骷髅等首领御魂评分", "builtin": True},
]


def _gen_soul(idx: int) -> dict[str, Any]:
    pos = random.choice([1, 2, 3, 4, 5, 6])
    level = random.choices([0, 1, 3, 6, 9, 12, 15], weights=[18, 8, 8, 10, 12, 14, 30])[0]
    main = random.choice(POS_MAIN[pos])
    # 副属性：3~5 条，取值随强化等级增长
    subs = random.sample(SUB_ATTRS, k=random.choice([3, 4, 4, 5]))
    sub_vals: list[list] = []
    for a in subs:
        if a in ("攻击加成", "生命加成", "防御加成", "暴击", "暴击伤害", "效果命中", "效果抵抗"):
            v = round(random.uniform(3.0, 6.0) * (level / 15 + 0.4), 1)
            unit = "%" if a != "暴击伤害" else "%"
            sub_vals.append([a, v, unit])
        elif a == "速度":
            v = round(random.uniform(2.0, 6.0) * (level / 15 + 0.4), 1)
            sub_vals.append([a, v, ""])
        elif a == "攻击":
            v = round(random.uniform(15, 45) * (level / 15 + 0.4), 0)
            sub_vals.append([a, v, ""])
        elif a == "生命":
            v = round(random.uniform(120, 320) * (level / 15 + 0.4), 0)
            sub_vals.append([a, v, ""])
        else:  # 防御
            v = round(random.uniform(10, 30) * (level / 15 + 0.4), 0)
            sub_vals.append([a, v, ""])

    # 简易有效属性评分（0-100），供库存评分展示
    score = round(min(100, level * 5 + len(subs) * 4 + random.uniform(0, 12)), 1)

    return {
        "id": f"soul_{idx:05d}",
        "set": random.choice(SOUL_SETS),
        "slot": pos,
        "level": level,
        "star": 6,
        "main_attr": main,
        "sub_attrs": sub_vals,
        "score": score,
        "is_baby": level == 0,   # 胚子
        "enhanced": level >= 15,  # +15
        "captured_at": "26-10-01 08:34",
    }


def seed(s: MockStore) -> None:
    if s.is_seeded():
        return

    # ---------- 角色档案 ----------
    characters = [
        {
            "id": "104557217",
            "name": "梦心灵",
            "avatar_char": "梦",
            "server": "相伴长情",
            "platform": "安卓",
            "guild": "举手相庆",
            "source": "MuMu",
            "enabled": True,
            "pinned": False,
            "soul_count": 7239,
            "six_star_soul": 6283,
            "enhanced15": 2507,
            "shikigami_count": 5438,
            "cumulative_sign": 512,
            "grace": 3280,
            "last_update": "26-10-01 08:34",
        }
    ]
    s.write("characters", characters)

    # ---------- 御魂库存 ----------
    souls = [_gen_soul(i) for i in range(1, 1201)]  # 演示规模 1200 枚（真实 7239 用统计覆盖）
    s.write("souls", souls)
    s.write("soul_stats", {
        "total": 7239, "six_star": 6283, "enhanced15": 2507,
        "baby": 3697, "shown": len(souls),
    })

    # ---------- 式神收藏 ----------
    collected: dict[str, list[str]] = {}
    counts = {"UR": (1, 2), "SP": (51, 52), "SSR": (63, 64), "SR": (65, 66), "R": (37, 37), "联动": (23, 27)}
    for rarity, lst in SHIKIGAMI_CATALOG.items():
        got_n = counts[rarity][0]
        got = lst[:got_n]
        collected[rarity] = got
    s.write("shikigami_collected", collected)
    s.write("shikigami_catalog", SHIKIGAMI_CATALOG)
    s.write("shikigami_stats", {
        "total": 5438, "six_star": 135, "max_level": 125,
        "not_owned": 7, "not_six_star": 137, "biography_shards": 53,
        "cultivate": 3113, "material": 2325,
        "rarity_counts": {k: list(v) for k, v in counts.items()},
    })

    # ---------- 游戏资产 ----------
    s.write("assets", {
        "gold": 47100000, "gold_label": "4710万",
        "magatama": 18832,        # 勾玉
        "soul_jade": 1,           # 魂玉
        "stamina": 10961,         # 体力
        "blue_ticket": 75,        # 蓝票
        "arena_score": 0,         # 斗技分
        "skin": 0,                # 皮肤
        "charm": 0,               # 风姿度
    })

    # ---------- 结界卡 ----------
    s.write("barrier_cards", [
        {"id": "bc1", "name": "斗鱼结界卡", "grade": "四星", "hosted": "寄养", "expire": "26-11-20", "income": "经验"},
        {"id": "bc2", "name": "天雷结界卡", "grade": "五星", "hosted": "自有", "expire": "26-11-18", "income": "御魂"},
        {"id": "bc3", "name": "星之结界卡", "grade": "四星", "hosted": "寄养", "expire": "26-12-01", "income": "金币"},
    ])

    # ---------- 阴阳寮 ----------
    s.write("guild", {
        "name": "举手相庆", "level": 7, "found_at": "2017-11-29",
        "leader": "露芜衣", "members_active": 155, "members_total": 157,
        "funds": 50744620, "build": 0, "active_rank": 66, "war_rank": 59,
        "medals": 0, "breakthrough": 0, "gap_difficulty": 0, "gap_cleared": 0,
        "war_season": 0,
        "roster": [
            {"name": f"寮成员{i:02d}", "contribution": random.randint(100, 9999),
             "active": random.choice([True, True, False])}
            for i in range(1, 158)
        ],
    })

    # ---------- 任务清单 ----------
    s.write("tasks_daily", [
        {"no": n, "title": t, "desc": d, "done": random.choice([True, False]), "badge": "未完成"}
        for n, t, d in DAILY_TASKS
    ])
    s.write("tasks_weekly", [
        {"no": n, "title": t, "desc": d, "done": random.choice([True, False]), "badge": "未完成"}
        for n, t, d in WEEKLY_TASKS
    ])

    # ---------- 评分标准 ----------
    s.write("score_standards", SCORE_STANDARDS)
    s.write("active_standard", "mid")

    # ---------- 藏宝阁商品（已注释禁用） ----------
    # cbg = [
    #     {"id": f"cbg{i}", "title": f"满配输出号 {i}", "price": random.randint(800, 12000),
    #      "server": random.choice(["相伴长情", "IOS正式服", "全平台正式服"]),
    #      "soul_count": random.randint(2000, 8000), "shikigami_count": random.randint(2000, 5500),
    #      "six_star": random.randint(80, 200)}
    #     for i in range(1, 21)
    # ]
    # s.write("cbg_goods", cbg)

    # ---------- 跨角色碎片 ----------
    s.write("fragments", [
        {"shikigami": random.choice(SHIKIGAMI_CATALOG["SSR"]), "rarity": "SSR",
         "have": random.randint(0, 50), "need": 50, "from": random.choice(["本角色", "其他角色"])}
        for _ in range(30)
    ])

    # ---------- 小工具状态 ----------
    s.write("tools", {
        "desktop_multi": {"enabled": True, "count": 2},
        "virtual_location": {"enabled": False, "lat": 0, "lng": 0},
        "calendar": {"events": []},
    })

    s.update_meta(seeded=True, app="阴阳代复刻", version=__version__)
