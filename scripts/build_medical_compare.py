"""把 data/medical_services/*.json 聚合成全国对比数据 data/medical_compare.json

产物结构：
{
  "meta": {...},
  "provinces": [{"key","province","count","priced","url","cats"}],
  "levels":   [{"key","province","index","baskets","ratio_note"}],   # 价格水平指数（100=全国中位）
  "code_baskets": [{"code","name","p":[["jiangs",12.5],...]}],        # 国家15位编码同码比价
  "name_baskets": [{"name","p":[...]}]                                # 旧9位目录按名称归一
}
"""
import json
import math
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "medical_services"
OUT = ROOT / "data" / "medical_compare.json"
DICT_PATH = ROOT / "data" / "name_code_dict.json"


def load_name2code():
    """各省官方映射关系表汇总出的「项目名 → 国码」。用官方桥，不做字符串猜测。"""
    if not DICT_PATH.exists():
        return {}
    try:
        d = json.loads(DICT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return d.get("by_name") or {}

PROV_ORDER = [
    ("zhejiang", "浙江"), ("jiangsu", "江苏"), ("shanghai", "上海"), ("beijing", "北京"),
    ("tianjin", "天津"), ("chongqing", "重庆"), ("hebei", "河北"), ("shanxi", "山西"),
    ("neimenggu", "内蒙古"), ("liaoning", "辽宁"), ("jilin", "吉林"), ("heilongjiang", "黑龙江"),
    ("anhui", "安徽"), ("fujian", "福建"), ("jiangxi", "江西"), ("shandong", "山东"),
    ("henan", "河南"), ("hubei", "湖北"), ("hunan", "湖南"), ("guangdong", "广东"),
    ("guangxi", "广西"), ("hainan", "海南"), ("sichuan", "四川"), ("guizhou", "贵州"),
    ("yunnan", "云南"), ("xizang", "西藏"), ("shaanxi", "陕西"), ("gansu", "甘肃"),
    ("qinghai", "青海"), ("ningxia", "宁夏"), ("xinjiang", "新疆"),
]
ORDER = {k: i for i, (k, _) in enumerate(PROV_ORDER)}
NAME_OF = dict(PROV_ORDER)


UNIT_MAP = {
    "次": "次", "每次": "次", "人次": "次", "每例次": "次", "每侧次": "次", "每例": "例",
    "日": "日", "每日": "日", "天": "日", "每床日": "日", "每床位日": "日",
    "小时": "小时", "每小时": "小时", "每10分钟": "10分钟", "每分钟": "分钟",
    "项": "项", "部位": "部位", "每个部位": "部位", "每侧": "侧", "每牙": "牙",
    "每疗程": "疗程", "每支": "支", "每瓶": "瓶", "每袋": "袋", "每片": "片",
}


def norm_unit(u):
    s = str(u or "").replace(" ", "").replace("／", "/")
    return UNIT_MAP.get(s, s[:6])


def norm_name(n):
    s = str(n or "")
    s = s.replace("（", "(").replace("）", ")").replace("　", "").replace(" ", "")
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"[\*＊#＃\-—]", "", s)
    s = re.sub(r"(加收|减收|加收项|减收项)$", "", s)
    return s.strip()


def is_addon(name, code):
    n = str(name or "")
    return ("加收" in n) or ("减收" in n) or str(code or "").upper().endswith("JSX01") or "JSX" in str(code or "").upper()


def load():
    provinces, items_by_prov = [], {}
    for f in sorted(SRC.glob("*.json")):
        key = f.stem
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        meta = d.get("meta") or {}
        items = d.get("items") or []
        if not items:
            continue
        priced = [it for it in items if it.get("price") is not None]
        cats = {}
        for it in items:
            c = it.get("category") or "未分类"
            cats[c] = cats.get(c, 0) + 1
        provinces.append({
            "key": key,
            "province": meta.get("province") or NAME_OF.get(key, key),
            "count": len(items),
            "priced": len(priced),
            "url": meta.get("url", ""),
            "source": meta.get("source", ""),
            "cats": sorted(cats.items(), key=lambda x: -x[1])[:8],
        })
        items_by_prov[key] = items
    provinces.sort(key=lambda p: (ORDER.get(p["key"], 99), p["key"]))
    return provinces, items_by_prov


def looks_broken(name, price):
    """粗筛明显抽错的行：手术类不可能 10 元以下，任何项目不可能 0.3 元以下。"""
    n = str(name or "")
    if price is None or price <= 0:
        return True
    if price < 0.3:
        return True
    if price > 80000:
        return True
    if ("术" in n or "费" in n) and price < 3 and "加收" not in n:
        return True
    return False


def prune_outliers(prices, stats):
    """口径守卫：同一项目里某省价低到全国中位的 1/15 以下且不超过 5 元，
    多半不是真便宜，而是计价单位不同（次/小时/每部位）或原表把分类码当价格。
    直接剔除该省值，不让它污染倍数榜；剔除数量打印出来可追溯。"""
    if len(prices) < 3:
        return prices
    med = statistics.median(prices.values())
    if med <= 5:
        return prices
    out = {}
    for k, v in prices.items():
        if v <= 5 and v < med / 10:
            stats["drop"] += 1
            if len(stats["ex"]) < 10:
                stats["ex"].append((k, v, round(med, 1)))
            continue
        out[k] = v
    return out


OUT_STATS = {"drop": 0, "ex": []}
MAPPED_STATS = {}


def build_baskets(items_by_prov, prov_name):
    by_code, by_name = {}, {}
    unit_idx = {}
    name2code = load_name2code()
    code_name = {}
    mapped = {"records": 0, "provinces": set()}

    def eff_code(code, name):
        """非 15 位码：查官方映射关系表汇总出的「名 → 国码」，命中才算，不猜。"""
        if len(code) == 15:
            return code
        return name2code.get(norm_name(name), "")

    for _k, _items in items_by_prov.items():
        for _it in _items:
            _c = str(_it.get("code") or "")
            _e = eff_code(_c, _it.get("name"))
            if len(_e) == 15 and _it.get("price"):
                unit_idx.setdefault(_e, {}).setdefault(_k, norm_unit(_it.get("unit")))
                code_name.setdefault(_e, _it.get("name"))
    dropped = 0
    for key, items in items_by_prov.items():
        for it in items:
            price = it.get("price")
            if price is None or price <= 0:
                continue
            if looks_broken(it.get("name"), price):
                dropped += 1
                continue
            code = str(it.get("code") or "")
            if is_addon(it.get("name"), code):
                continue
            ec = eff_code(code, it.get("name"))
            if len(ec) == 15:
                slot = by_code.setdefault(ec, {})
                if key not in slot:  # 真实国码优先，映射值只在缺位时补
                    slot[key] = price
                    if len(code) != 15:
                        mapped["records"] += 1
                        mapped["provinces"].add(key)
            nm = norm_name(it.get("name"))
            un = norm_unit(it.get("unit"))
            # 名称口径按“项目名”合并（不计单位），单位仅作展示：各省单位栏五花八门，计入单位会把
            # 静脉输液、护理这类最常见的比价对象拆散到不足 4 省
            if 3 <= len(nm) <= 24 and "项目" not in nm[-4:]:
                d = by_name.setdefault(nm, {})
                if key not in d or price < d[key]["p"]:
                    d[key] = {"p": price, "u": un}

    MAPPED_STATS.update({"records": mapped["records"],
                         "provinces": len(mapped["provinces"]),
                         "dict_names": len(name2code)})
    code_baskets = []
    for code, prices in by_code.items():
        if len(prices) < 3:
            continue
        uu = {k: v for k, v in unit_idx.get(code, {}).items() if v}
        kinds = sorted(set(uu.values()))
        umain = max(set(uu.values()), key=list(uu.values()).count) if uu else ""
        code_baskets.append({"code": code,
                             "name": code_name.get(code, ""),
                             "p": prune_outliers(prices, OUT_STATS),
                             "u": unit_idx.get(code, {}),
                             "uk": len(kinds),          # 单位种类数
                             "umain": umain})           # 主导单位
    code_baskets.sort(key=lambda b: -len(b["p"]))

    name_baskets = []
    for nm, rows in by_name.items():
        if len(rows) < 4:
            continue
        name_baskets.append({"name": nm,
                             "p": prune_outliers({k: v["p"] for k, v in rows.items()}, OUT_STATS),
                             "u": {k: v["u"] for k, v in rows.items()}})
    name_baskets.sort(key=lambda b: -len(b["p"]))
    lens = {}
    for _items in items_by_prov.values():
        for _it in _items:
            if _it.get("price"):
                L = len(str(_it.get("code") or ""))
                lens[L] = lens.get(L, 0) + 1
    print(f"   粗筛剔除 {dropped} 条明显抽错的价格")
    print(f"   编码位数分布（带价）：{dict(sorted(lens.items(), key=lambda x: -x[1])[:6])}")
    print(f"   同码篮子 {len(code_baskets)} 组（15 位国码/≥3 省）｜同名篮子 {len(name_baskets)} 组（≥4 省）")
    if OUT_STATS["drop"]:
        print(f"   口径守卫剔除 {OUT_STATS['drop']} 个省-价（低到中位 1/15 以下且 ≤5 元），例：{OUT_STATS['ex'][:4]}")
    return code_baskets[:8000], name_baskets[:8000]


def levels(baskets, provinces, max_spread=3.0):
    """省份价格水平指数（100 = 全国中位）。

    口径守卫：同一个国家编码下，如果各省报价最高/最低超过 max_spread 倍，多半不是“真贵/真便宜”，
    而是国家码把多个旧项目合并后、各省只映射了其中不同子项（例：012410000120000 山东报“上消化道内镜检查费”
    370 元整包，别的省报旧码 310901003“硬性食管镜”45 元）。这类篮子只用于榜单展示，不进指数。
    """
    ratios = {p["key"]: [] for p in provinces}
    loose = {p["key"]: [] for p in provinces}
    dropped = {"code": 0, "name": 0}
    for b in baskets:
        ps = [v for v in b["p"].values() if v]
        if len(ps) < 3:
            continue
        med = statistics.median(ps)
        if not med:
            continue
        wide = (max(ps) / min(ps)) > max_spread
        if wide:
            dropped["code" if b.get("code") else "name"] += 1
        for k, v in b["p"].items():
            if k in ratios and v:
                loose[k].append(v / med)
                if not wide:
                    ratios[k].append(v / med)

    def agg(rs):
        rs = sorted(rs)
        if len(rs) < 5:
            return None, None, None, None
        q1 = rs[int(len(rs) * .25)]
        q3 = rs[int(len(rs) * .75)]
        core = [r for r in rs if 0.2 <= r <= 5] or rs
        gm = math.exp(sum(math.log(r) for r in core) / len(core))
        return gm, statistics.median(rs), q1, q3

    out = []
    for p in provinces:
        rs = ratios[p["key"]]
        gm, md, q1, q3 = agg(rs)
        gml, mdl, _, _ = agg(loose[p["key"]])
        out.append({
            "key": p["key"], "province": p["province"],
            "index": round(gm * 100, 1) if gm else None,
            "median": round(md * 100, 1) if md else None,
            "p25": round(q1 * 100, 1) if q1 else None,
            "p75": round(q3 * 100, 1) if q3 else None,
            "baskets": len(rs),
            "index_loose": round(gml * 100, 1) if gml else None,
            "baskets_loose": len(loose[p["key"]]),
        })
    out_spread = {"max_spread": max_spread,
                  "baskets_dropped": dropped["code"] + dropped["name"],
                  "baskets_dropped_code": dropped["code"],
                  "baskets_dropped_name": dropped["name"],
                  "note": "同码篮子内省际价差 > " + str(max_spread) + " 倍的视为「国家码合并了不同旧子项」，只展示不入指数"}
    return out, out_spread


MISSING = [
    {"province": "西藏", "url": "https://ylbzj.xizang.gov.cn/zwgk/ylfwjgxm/202608/t20260819_554406.html",
     "reason": "5 个附件 PDF 均为图片扫描件，无文字层（需 OCR）"},
    {"province": "青海",
     "url": "https://ybj.qinghai.gov.cn/", "reason": "702 页 PDF 文字层字符顺序错乱（价格列与编码串混在一起），已剔除，需重排或 OCR"},
]


def diag_stats(items_by_prov):
    """给页面用的“为什么可比的少”诊断：编码位数分布、加收排除数。"""
    lens, addon, tot, priced = {}, 0, 0, 0
    for items in items_by_prov.values():
        for it in items:
            tot += 1
            pr = it.get("price")
            if not pr:
                continue
            priced += 1
            L = str(len(str(it.get("code") or "")))
            lens[L] = lens.get(L, 0) + 1
            if is_addon(it.get("name"), it.get("code")):
                addon += 1
    order = sorted(lens.items(), key=lambda x: -x[1])[:6]
    return {"records": tot, "priced": priced, "code_len_dist": {k: v for k, v in order},
            "addon_excluded": addon}


def main():
    provinces, items_by_prov = load()
    code_b, name_b = build_baskets(items_by_prov, provinces)
    lv, spread = levels(code_b + name_b, provinces)
    payload = {
        "meta": {
            "title": "医疗项目价全国对比",
            "scope": "省级医保局公布的基本医疗服务/诊疗项目价格（不是药品价格）",
            "provinces": len(provinces),
            "items": sum(p["count"] for p in provinces),
            "priced": sum(p["priced"] for p in provinces),
            "code_baskets": len(code_b),

            "name_baskets": len(name_b),
            "method": "同码/同名项目跨省比对：单省价 ÷ 全国中位价，取比值（0.2–5 倍区间）的几何均值 = 价格水平指数（100=全国中位，可比值<5 项不计）；同码篮子内省际价差 >3 倍视为「国家码合并了不同旧子项」，只展示不进指数",
            "index_guard": spread,
        },
        "provinces": provinces,
        "levels": lv,
        "missing": [m for m in MISSING
                    if not any(p["province"] == m["province"] and p["count"] > 0 for p in provinces)],
        "diag": {**diag_stats(items_by_prov), "mapped": MAPPED_STATS, "index_guard": spread},
        "code_baskets": code_b,
        "name_baskets": name_b,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"省份 {len(provinces)}｜项目 {payload['meta']['items']}｜同码比价 {len(code_b)}｜同名比价 {len(name_b)}")
    for p, l in zip(provinces, lv):
        print(f"  {p['province']:4s} {p['count']:6d} 项 / {p['priced']:6d} 有价  指数 {l['index']}（不限极差 {l['index_loose']}）  可比值 {l['baskets']}")
    print("->", OUT, round(OUT.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
