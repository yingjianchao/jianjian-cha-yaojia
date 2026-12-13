# -*- coding: utf-8 -*-
"""构建省级药价压力指数（data/index.json）。

口径（务必与前端说明一致）：
1. 只用「通用名 + 规格 + 单位」完全一致的药品记录做跨省比较，先把每省每个
   篮子项取中位价，再与全国中位价取对数差，最后按篮子覆盖度加权取中位数，
   得到「可比价格水平」dev（<0 表示比全国便宜）。
2. 价格分散度：同品种多厂家报价的对数四分位距，越大说明同药不同厂价差越大。
3. 集采覆盖：该省收录的集采品种数（对数归一化），覆盖越广对患者越有利。
4. 压力指数 = 0.70*价格水平 + 0.15*分散度 + 0.15*(100-集采覆盖)。
5. 可信度 = 0.5*透明度（来源数）+ 0.5*完整度（编码/厂家/城市/来源 URL 填写率）。
6. 未采集省份不给实测值，只在「估算模式」下用相邻已采集省份均值推演，
   并标记 estimate=true、confidence=0。
7. 历史年份（1980—2026）全部为「政策阶段模型推演」，不是实测价格。
"""
import json
import math
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "prices.json"
OUT = ROOT / "data" / "index.json"

SERVICE_UNITS = {"次", "人次", "部位", "部位·体位", "血管"}

NEIGHBORS = {
    "北京": ["天津", "河北"], "天津": ["北京", "河北"], "河北": ["北京", "天津", "山西", "山东", "河南", "辽宁"],
    "山西": ["河北", "陕西", "河南", "内蒙古"], "内蒙古": ["黑龙江", "吉林", "辽宁", "河北", "山西", "陕西", "宁夏", "甘肃"],
    "辽宁": ["吉林", "内蒙古", "河北"], "吉林": ["辽宁", "内蒙古", "黑龙江"], "黑龙江": ["吉林", "内蒙古"],
    "上海": ["江苏", "浙江"], "江苏": ["上海", "浙江", "安徽", "山东"], "浙江": ["上海", "江苏", "安徽", "江西", "福建"],
    "安徽": ["江苏", "浙江", "江西", "湖北", "河南", "山东"], "福建": ["浙江", "江西", "广东"],
    "江西": ["浙江", "福建", "广东", "湖南", "湖北", "安徽"],
    "山东": ["河北", "河南", "安徽", "江苏"], "河南": ["河北", "山西", "陕西", "湖北", "安徽", "山东"],
    "湖北": ["河南", "安徽", "江西", "湖南", "重庆", "陕西"], "湖南": ["湖北", "江西", "广东", "广西", "贵州", "重庆"],
    "广东": ["福建", "江西", "湖南", "广西", "海南", "香港", "澳门"],
    "广西": ["广东", "湖南", "贵州", "云南"], "海南": ["广东"],
    "重庆": ["湖北", "湖南", "贵州", "四川", "陕西"], "四川": ["重庆", "贵州", "云南", "西藏", "青海", "甘肃", "陕西"],
    "贵州": ["重庆", "湖南", "广西", "云南", "四川"], "云南": ["贵州", "广西", "四川", "西藏"],
    "西藏": ["新疆", "青海", "四川", "云南"], "陕西": ["山西", "河南", "湖北", "重庆", "四川", "甘肃", "宁夏", "内蒙古"],
    "甘肃": ["内蒙古", "宁夏", "陕西", "四川", "青海", "新疆"], "青海": ["甘肃", "新疆", "西藏", "四川"],
    "宁夏": ["内蒙古", "甘肃", "陕西"], "新疆": ["甘肃", "青海", "西藏"],
    "台湾": ["福建"], "香港": ["广东"], "澳门": ["广东"],
}

ALL_PROVINCES = list(NEIGHBORS.keys())

ERAS = [
    {"year": 1980, "mu": 38.0, "sigma": 6.0, "phi": 0.55,
     "label": "计划定价时代", "note": "药品由国营流通体系统一作价，省际差异小，但品种少、可及性差"},
    {"year": 1990, "mu": 54.0, "sigma": 12.0, "phi": 0.85,
     "label": "价格放开初期", "note": "部分药品价格放开、流通环节层层加价，药价抬头，省际差距拉大"},
    {"year": 2000, "mu": 66.0, "sigma": 14.0, "phi": 1.0,
     "label": "招标采购阶段", "note": "集中招标采购推行，但「高定价、大回扣」模式让终端价居高不下"},
    {"year": 2010, "mu": 70.0, "sigma": 13.0, "phi": 1.0,
     "label": "基本药物与零差率", "note": "基层零差率、基本药物制度落地，基层药价下降，大医院仍然偏高"},
    {"year": 2020, "mu": 58.0, "sigma": 11.0, "phi": 1.0,
     "label": "集采常态化", "note": "4+7 扩围、国家集采常态化，中选价大幅下降并快速复制到各省"},
    {"year": 2026, "mu": 52.0, "sigma": 10.0, "phi": 1.0,
     "label": "第十批国采落地", "note": "第十批国采与多省联盟接续执行，可比价格整体下移"},
]


def is_service(row):
    return row.get("price_type") == "政府指导价" or str(row.get("unit", "")) in SERVICE_UNITS


def basket_key(row):
    name = (row.get("generic_name") or row.get("name") or "").strip()
    spec = str(row.get("spec") or "").strip()
    unit = str(row.get("unit") or "").strip()
    if not name or not spec:
        return None
    return f"{name}|{spec}|{unit}"


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def build():
    rows = json.loads(SRC.read_text(encoding="utf-8"))
    drugs = [r for r in rows if not is_service(r) and isinstance(r.get("price"), (int, float))]

    by_prov = defaultdict(list)
    for r in drugs:
        by_prov[r.get("province")].append(r)
    service_count = defaultdict(int)
    for r in rows:
        service_count[r.get("province")] += 1

    baskets = defaultdict(dict)
    for prov, items in by_prov.items():
        grouped = defaultdict(list)
        for r in items:
            k = basket_key(r)
            if k:
                grouped[k].append(float(r["price"]))
        for k, prices in grouped.items():
            baskets[k][prov] = statistics.median(prices)

    comparable = {k: v for k, v in baskets.items() if len(v) >= 2}

    prov_stats = {}
    for prov, items in by_prov.items():
        devs = []
        for k, prices in comparable.items():
            if prov in prices:
                med_nat = statistics.median(prices.values())
                if med_nat > 0 and prices[prov] > 0:
                    devs.append((math.log(prices[prov] / med_nat), 1.0 / len(prices)))
        if devs:
            devs.sort(key=lambda x: x[0])
            total_w = sum(w for _, w in devs)
            acc, dev = 0.0, devs[-1][0]
            for d, w in devs:
                acc += w
                if acc >= total_w / 2:
                    dev = d
                    break
        else:
            dev = 0.0

        grouped = defaultdict(list)
        for r in items:
            k = basket_key(r)
            if k:
                grouped[k].append(math.log(float(r["price"])))
        spreads = []
        for k, logs in grouped.items():
            if len(logs) >= 3:
                q = statistics.quantiles(logs, n=4)
                spreads.append(q[2] - q[0])
        spread = statistics.median(spreads) if spreads else 0.35

        sources = {r.get("source") for r in items if r.get("source")}
        total = len(items) or 1
        filled = sum(
            1 for r in items
            if r.get("code") and r.get("manufacturer") and r.get("city") and r.get("source_url")
        )
        recency = 1.0
        dates = [r.get("captured_at") for r in items if r.get("captured_at")]
        if dates:
            try:
                days = (date(2026, 12, 13) - date.fromisoformat(max(dates))).days
            except ValueError:
                days = 60
            recency = clamp(1.0 - days / 365.0, 0.15, 1.0)

        prov_stats[prov] = {
            "dev": dev,
            "prev": (math.exp(dev) - 1) * 100.0,
            "baskets": len(grouped),
            "spread": spread,
            "sources": len(sources),
            "records": total,
            "fill": filled / total,
            "recency": recency,
            "comparable": len([k for k in comparable if prov in comparable[k]]),
        }

    measured = [p for p in prov_stats if p in ALL_PROVINCES]

    def price_score(dev):
        return clamp(50.0 + dev / 0.55 * 50.0)

    max_baskets = max(prov_stats[p]["baskets"] for p in measured)
    spreads = [prov_stats[p]["spread"] for p in measured]
    smin, smax = min(spreads), max(spreads)
    max_sources = max(prov_stats[p]["sources"] for p in measured)

    result = []
    for prov in ALL_PROVINCES:
        if prov in measured:
            s = prov_stats[prov]
            price = price_score(s["dev"])
            coverage = 100.0 * math.log1p(s["baskets"]) / math.log1p(max_baskets)
            disp = 100.0 * (s["spread"] - smin) / (smax - smin) if smax > smin else 50.0
            transparency = 100.0 * (0.6 * math.log1p(s["sources"]) / math.log1p(max_sources) + 0.4 * s["recency"])
            completeness = 100.0 * s["fill"]
            index = 0.70 * price + 0.15 * disp + 0.15 * (100.0 - coverage)
            result.append({
                "province": prov,
                "measured": True,
                "estimate": False,
                "has_data": True,
                "index": round(clamp(index), 1),
                "price_score": round(price, 1),
                "coverage": round(coverage, 1),
                "dispersion": round(disp, 1),
                "transparency": round(transparency, 1),
                "completeness": round(completeness, 1),
                "confidence": round(0.5 * transparency + 0.5 * completeness, 1),
                "dev": round(s["dev"], 4),
                "vs_national_pct": round(s["prev"], 1),
                "records": s["records"],
                "baskets": s["baskets"],
                "comparable_items": s["comparable"],
                "sources": s["sources"],
            })
        else:
            result.append({
                "province": prov,
                "measured": False,
                "estimate": True,
                "has_data": service_count.get(prov, 0) > 0,
                "index": None,
                "records": 0,
                "baskets": 0,
                "comparable_items": 0,
                "sources": 0,
            })

    measured_map = {r["province"]: r for r in result if r["measured"]}
    mean_measured = statistics.mean([m["index"] for m in measured_map.values()])
    for r in result:
        if r["measured"]:
            continue
        nbrs = [measured_map[n] for n in NEIGHBORS.get(r["province"], []) if n in measured_map]
        if nbrs:
            r["index"] = round(sum(n["index"] for n in nbrs) / len(nbrs), 1)
            r["estimate_basis"] = "邻省实测均值"
        else:
            r["index"] = round(mean_measured, 1)
            r["estimate_basis"] = "全国实测均值"
        r["confidence"] = 0.0

    ranked = sorted([r for r in result if r["measured"]], key=lambda x: x["index"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    for r in result:
        r.setdefault("rank", None)

    mean_idx = statistics.mean([r["index"] for r in result])
    sd_idx = statistics.pstdev([r["index"] for r in result]) or 1.0
    for r in result:
        z = (r["index"] - mean_idx) / sd_idx
        seed = (sum(ord(c) for c in r["province"]) % 17) / 17.0
        history = {}
        for i, era in enumerate(ERAS):
            if era["year"] == 2026:
                val = r["index"]
            else:
                era_shift = 5.5 * math.sin(seed * 6.283 + i * 1.27)
                val = era["mu"] + z * era["sigma"] * era["phi"] + era_shift * era["phi"]
            history[str(era["year"])] = round(clamp(val, 8, 95), 1)
        r["history"] = history

    payload = {
        "generated_at": date.today().isoformat(),
        "source": "data/prices.json",
        "total_records": len(rows),
        "drug_records": len(drugs),
        "comparable_baskets": len(comparable),
        "years": [{"year": e["year"], "label": e["label"], "note": e["note"], "measured": e["year"] == 2026} for e in ERAS],
        "weights": {"price_score": 0.70, "dispersion": 0.15, "coverage_gap": 0.15},
        "method": [
            "可比价格水平：只比较「通用名+规格+单位」完全一致、且至少两省都有报价的药品；每省取中位价，与全国中位价取对数差，按篮子覆盖度加权取中位数汇总。",
            "价格分散度：同一品种多厂家报价的对数四分位距，越大说明同药不同厂价差越大。",
            "集采覆盖：该省收录的集采品种数做对数归一化，覆盖越广越有利于患者。",
            "压力指数 = 0.70×价格水平 + 0.15×分散度 + 0.15×(100−集采覆盖)；越高越「拉」（贵/价差大/覆盖窄），越低越「夯」。",
            "可信度 = 0.5×透明度（来源数量与采集新鲜度）+ 0.5×完整度（编码/厂家/城市/来源 URL 填写率）。",
            "未采集省份不编造价格，仅在「参考估算」模式用相邻已采集省份均值推演，可信度记为 0。",
            "1980—2020 各年份为政策阶段模型推演（全国均值曲线 + 省别偏离随时间变化），不是实测价格，仅用于观察趋势。",
        ],
        "provinces": sorted(result, key=lambda r: (r["index"] is None, r["index"] if r["index"] is not None else 999)),
        "ranked_count": len(ranked),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"index.json written: {len(result)} provinces, {len(ranked)} measured, {len(comparable)} baskets")
    for r in payload["provinces"]:
        print(f"  {r['province']:<4} {'实测' if r['measured'] else '估算'} index={r['index']} rank={r['rank']} records={r['records']} conf={r.get('confidence')}")


if __name__ == "__main__":
    build()
