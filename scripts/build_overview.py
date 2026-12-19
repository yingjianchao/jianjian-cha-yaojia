# -*- coding: utf-8 -*-
"""合成「医疗服务（含药品）」总体价格水平指数 data/overview.json

口径：
  医疗服务（med） = medical_compare.json 的 levels[].index（100 = 全国中位，31 省 / 5.4 万条项目）
  药品（drug）    = 用 drug_caps.json 的省级挂网价/集采中选价/支付标准，按「通用名 + 剂量 + 包装」归一后做跨省篮子：
                    同一篮子至少 2 省有价 → 各省价 ÷ 该篮子全国中位价 = 比值；
                    每省取比值（0.5–2 区间）的几何均值 ×100；可比值 <5 个的省视为无数据。
  综合（all）     = 100 × sqrt(med/100 × drug/100)，缺一侧就显示另一侧并标注。
历史年份：药品按旧模型 index 轨迹（各年 index ÷ 2026 index）等比缩放到 2026 实测水平；
          医疗服务只有现状价，历史各年按现状代入（不虚构调价）。只有 2026 是实测。
"""
import json, os, re, statistics, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

UNIT = r"(?:mg|g|ml|μg|ug|iu|万单位|万iu|片|粒|袋|支|瓶|盒|丸|枚|贴|包|揿|喷|吸|滴|枚|具|套)"
SPEC_PAIR = re.compile(r"(\d+(?:\.\d+)?)\s*(" + UNIT + r")", re.I)


def norm_name(s):
    s = re.sub(r"[\s\u3000]+", "", str(s or ""))
    s = s.replace("（", "(").replace("）", ")")
    s = re.sub(r"\(\s*[^)]{0,4}\s*\)$", "", s)      # 去掉结尾的“（Ⅰ）”“(Ⅱ)”等
    return s


def norm_spec_key(spec):
    """把各省写法不同的规格压成「剂量 + 包装数量」两个锚点，用于跨省配对。"""
    s = str(spec or "").lower()
    s = s.replace("×", "*").replace("x", "*").replace("✕", "*").replace(" ", "").replace("　", "")
    s = re.sub(r"\((?:按|以)[^)]*\)", "", s)         # 去掉“（按C₅₈H₇₀…计）”
    pairs = SPEC_PAIR.findall(s)
    if not pairs:
        return ""
    dose = pairs[0][0] + pairs[0][1]
    count = ""
    if len(pairs) >= 2:
        # 优先取后面出现、且单位是包装件的那个数
        for num, unit in pairs[1:]:
            if unit in ("片", "粒", "袋", "支", "瓶", "盒", "丸", "枚", "贴", "包", "揿", "喷", "吸", "滴", "具", "套"):
                count = num + unit
        if not count:
            count = pairs[-1][0] + pairs[-1][1]
    return dose + "|" + count


def bag_key(name, spec):
    return norm_name(name) + "#" + norm_spec_key(spec)

idx = json.load(open(os.path.join(DATA, "index.json"), encoding="utf-8"))
med = json.load(open(os.path.join(DATA, "medical_compare.json"), encoding="utf-8"))
caps = json.load(open(os.path.join(DATA, "drug_caps.json"), encoding="utf-8"))

PROV_CN = {
    "beijing": "北京", "tianjin": "天津", "hebei": "河北", "shanxi": "山西", "neimenggu": "内蒙古",
    "liaoning": "辽宁", "jilin": "吉林", "heilongjiang": "黑龙江", "shanghai": "上海", "jiangsu": "江苏",
    "zhejiang": "浙江", "anhui": "安徽", "fujian": "福建", "jiangxi": "江西", "shandong": "山东",
    "henan": "河南", "hubei": "湖北", "hunan": "湖南", "guangdong": "广东", "guangxi": "广西",
    "hainan": "海南", "chongqing": "重庆", "sichuan": "四川", "guizhou": "贵州", "yunnan": "云南",
    "xizang": "西藏", "shaanxi": "陕西", "gansu": "甘肃", "qinghai": "青海", "ningxia": "宁夏",
    "xinjiang": "新疆",
}

med_lv = {l["province"]: l for l in med.get("levels", [])}

# ---------- 药品：跨省同名同规格篮子 ----------
# 部分省份（如辽宁）公布的是“产品名称+价格”，不带规格列。
# 处理办法：先按 名称#剂量|包装 建桶；对缺规格的条目，若该名称在全国范围内
# 只有唯一一种规格写法，或名称本身含剂量（如“注射用×××1.0g”），则补回规格再入桶。
spec_by_name = collections.defaultdict(set)
for r in caps.get("entries", []):
    name = norm_name(r.get("name"))
    sk = norm_spec_key(r.get("spec"))
    if name and sk:
        spec_by_name[name].add(sk)

bags = collections.defaultdict(dict)   # bagkey -> {prov: [prices]}
types = collections.defaultdict(set)
skipped = 0
for r in caps.get("entries", []):
    prov = r.get("prov")
    name = str(r.get("name") or "").strip()
    spec = str(r.get("spec") or "").strip()
    price = r.get("price")
    if not prov or not name or not isinstance(price, (int, float)) or price <= 0:
        continue
    key = bag_key(name, spec)
    if key.endswith("#"):
        nname = norm_name(name)
        m = re.search(r"(\d+(?:\.\d+)?\s*" + UNIT + r")\s*(\d+\s*" + UNIT + r")?\s*$", nname, re.I)
        if m:
            base = nname[: m.start()].strip()
            key = base + "#" + norm_spec_key(m.group(0))
        else:
            cand = spec_by_name.get(nname) or set()
            if len(cand) == 1:
                key = nname + "#" + next(iter(cand))
            else:
                skipped += 1
                continue
    bags[key].setdefault(prov, []).append(float(price))
    if r.get("type"):
        types[prov].add(r.get("type"))
print("缺规格未能配对条目：", skipped)

ratios = collections.defaultdict(list)      # prov -> [ratio]
for key, by_prov in bags.items():
    if len(by_prov) < 2:
        continue
    med_of_bag = statistics.median([statistics.median(v) for v in by_prov.values()])
    if med_of_bag <= 0:
        continue
    for prov, vs in by_prov.items():
        ratios[prov].append(statistics.median(vs) / med_of_bag)

drug = {}
for prov, rs in ratios.items():
    rs = [r for r in rs if 0.4 <= r <= 2.5]
    if len(rs) < 5:
        continue
    g = 1.0
    for r in rs:
        g *= r
    level = 100.0 * (g ** (1.0 / len(rs)))
    drug[PROV_CN.get(prov, prov)] = {
        "level": level, "baskets": len(rs), "types": sorted(types[prov]),
        "records": sum(len(v) for k, v in bags.items() if prov in v),
    }

# 旧模型（price index）用于历史轨迹
old = {p["province"]: p for p in idx.get("provinces", [])}

ANCHORS = [y["year"] for y in idx.get("years", [])] or [1980, 1990, 2000, 2010, 2020, 2026]
yinfo = {y["year"]: y for y in idx.get("years", [])}
# 时间轴细化到逐年：1980–2026 共 47 档。锚点（政策节点）之间线性插值，2026 为实测。
years = list(range(min(ANCHORS), 2027))


def interp(hist, y):
    """hist: {"1980": v, ...} → 逐年线性插值；只在锚点区间内插，不外推。"""
    kv = {}
    for k, v in (hist or {}).items():
        try:
            if v is not None:
                kv[int(k)] = float(v)
        except (TypeError, ValueError):
            continue
    if not kv:
        return None
    if y in kv:
        return kv[y]
    lo = max([a for a in kv if a <= y], default=None)
    hi = min([a for a in kv if a >= y], default=None)
    if lo is None and hi is None:
        return None
    if lo is None:
        return kv[hi]
    if hi is None:
        return kv[lo]
    if hi == lo:
        return kv[lo]
    return kv[lo] + (kv[hi] - kv[lo]) * (y - lo) / (hi - lo)


def near_label(y):
    """非锚点年份沿用最近一个政策节点的说法，并标 interpolated"""
    base = [a for a in ANCHORS if a <= y] or ANCHORS[:1]
    a = base[-1]
    return yinfo.get(a, {}).get("label", ""), yinfo.get(a, {}).get("note", "")

provinces = []
for name in sorted(set(list(med_lv.keys()) + list(drug.keys()))):
    m = med_lv.get(name)
    d = drug.get(name)
    o = old.get(name)
    rec = {"province": name}
    rec["med"] = round(m["index"], 1) if m else None
    rec["med_baskets"] = m.get("baskets") if m else 0
    rec["drug"] = round(d["level"], 1) if d else None
    rec["drug_baskets"] = d["baskets"] if d else 0
    rec["drug_records"] = d["records"] if d else 0
    rec["drug_basis"] = "挂网价/集采中选价/医保支付标准" if d else ""
    rec["drug_types"] = d["types"] if d else []

    if rec["med"] is not None and rec["drug"] is not None:
        rec["all"] = round(100.0 * ((rec["med"] / 100.0) * (rec["drug"] / 100.0)) ** 0.5, 1)
        rec["basis_note"] = "医疗 + 药品"
    elif rec["med"] is not None:
        rec["all"] = rec["med"]
        rec["basis_note"] = "仅医疗服务（该省药品可比值 <5，未纳入）"
    else:
        rec["all"] = rec["drug"]
        rec["basis_note"] = "仅药品"

    # 历史轨迹
    idx2026 = interp((o or {}).get("history", {}).get("drug"), 2026) if o else None
    hist = {"all": {}, "med": {}, "drug": {}}
    for y in years:
        dv = None
        if d:
            if y == 2026 or not idx2026:
                dv = rec["drug"]
            else:
                hy = interp((o.get("history") or {}).get("drug"), y)
                dv = round(rec["drug"] * (hy / idx2026), 1) if hy else rec["drug"]
        hist["med"][str(y)] = rec["med"]
        hist["drug"][str(y)] = dv
        if rec["med"] is not None and dv is not None:
            hist["all"][str(y)] = round(100.0 * ((rec["med"] / 100.0) * (dv / 100.0)) ** 0.5, 1)
        elif rec["med"] is not None:
            hist["all"][str(y)] = rec["med"]
        else:
            hist["all"][str(y)] = dv
    rec["history"] = hist
    provinces.append(rec)

vals = sorted(p["all"] for p in provinces if p["all"] is not None)
lo = round(vals[max(0, int(len(vals) * 0.03))] - 4)
hi = round(vals[min(len(vals) - 1, int(len(vals) * 0.97))] + 4)

out = {
    "meta": {
        "title": "全国医疗费用地形图（医疗服务 + 药品）",
        "scope": "医疗服务项目价 + 药品挂网价/集采中选价/医保支付标准，统一折算为「100 = 全国中位」",
        "weights": {"medical": 0.5, "drug": 0.5, "combine": "100 × sqrt(医疗/100 × 药品/100)（几何平均）"},
        "domain": [lo, hi],
        "provinces": len(provinces),
        "med_provinces": sum(1 for p in provinces if p["med"] is not None),
        "drug_provinces": sum(1 for p in provinces if p["drug"] is not None),
        "medical_items": med.get("meta", {}).get("items"),
        "medical_priced": med.get("meta", {}).get("priced"),
        "index_guard": med.get("meta", {}).get("index_guard"),
        "drug_records": sum(p["drug_records"] for p in provinces),
        "drug_baskets": sum(1 for k, v in bags.items() if len(v) >= 2),
        "method": [
            "医疗服务：同一国家编码/同名项目，各省价 ÷ 全国中位价，取截尾几何均值（可比值 ≥5 才计入），得到 100 = 全国中位 的水平值；覆盖 31 个省级单位、5.4 万条项目。",
            "药品：把 " + f"{len(caps.get('entries', [])):,}" + " 条省级挂网价/集采中选价/医保支付标准按「通用名 + 剂量 + 包装」归一后做成跨省篮子（不同省份规格写法差异已统一），同一篮子至少 2 省有价（共 " +
            str(sum(1 for k, v in bags.items() if len(v) >= 2)) + " 个篮子），各省价格 ÷ 篮子全国中位价，取几何均值 ×100；可比值 <5 个的省不纳入。",
            "综合：医疗与药品各占一半，几何平均合成 100 × √(医疗/100 × 药品/100)；某省缺一侧时只显示有数据的一侧，地图提示标「仅医疗 / 仅药品」。",
            "历史年份（逐年 1980–2026，共 47 档）：药品按 1980/1990/2000/2010/2020/2026 六个政策节点的模型轨迹逐年线性插值，再等比缩放到 2026 实测水平；医疗服务没有公开历史价，各年沿用现状水平、不虚构调价。只有 2026 是实测，1981–2025 均为推演。",
        ],
    },
    "years": [
        ({"year": y, "label": yinfo[y]["label"], "note": yinfo[y].get("note", ""), "measured": (y == 2026)}
         if y in yinfo else
         {"year": y, "label": near_label(y)[0] + "·插值",
          "note": (near_label(y)[1] + "（" + str(y) + " 年数据为按政策节点线性插值的推演值）").strip(),
          "measured": False})
        for y in years
    ],
    "provinces": provinces,
}

path = os.path.join(DATA, "overview.json")
json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("wrote", path, os.path.getsize(path) // 1024, "KB")
print("provinces", len(provinces), "med", out["meta"]["med_provinces"], "drug", out["meta"]["drug_provinces"],
      "baskets", out["meta"]["drug_baskets"])
for p in sorted(provinces, key=lambda x: (x["all"] is None, x["all"])):
    print("%-5s 综合 %-6s | 医疗 %-6s | 药品 %-6s (%s 个篮子) %s" % (
        p["province"], p["all"], p["med"], p["drug"], p["drug_baskets"], p["basis_note"]))
