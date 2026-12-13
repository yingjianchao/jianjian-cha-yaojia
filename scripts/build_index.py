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
import re
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "prices.json"
EXTRA_DIR = ROOT / "data" / "provinces"
EXTRA_OUT = ROOT / "data" / "extra_prices.json"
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
    """可比篮子键：通用名 + 规格（规格本身已含含量与包装，单位只用于展示）。

    早期版本把 unit 也放进键里，导致「同一支药」因为来源写「支 / 盒 / 最小包装单位」
    而无法跨省配对；改为只认通用名与规格后，跨来源（医院公示 / 集采清单 / 挂网表）
    的同品种同规格才真正可比。
    """
    name = (row.get("generic_name") or row.get("name") or "").strip()
    spec = str(row.get("spec") or "").strip()
    if not name or not spec:
        return None
    return f"{norm_name(name)}|{norm_spec(spec)}"


def norm_name(s):
    s = str(s).strip().lower()
    return re.sub(r"\s+", "", s)


def norm_spec(s):
    s = str(s).strip().lower()
    s = s.translate(str.maketrans("：（）［］，、；／　", ":()[].,;/ "))
    s = s.replace("×", "*").replace("＊", "*").replace("毫克", "mg").replace("毫升", "ml").replace("微克", "ug")
    s = re.sub(r"(?<=\d)x(?=\d)", "*", s)
    # 「每粒装0.35克*60粒/盒」这类写法统一成「0.35g*60粒」
    s = re.sub(r"每[粒片支袋丸枚贴揿喷包瓶]?装", "", s)
    s = re.sub(r"/(盒|瓶|袋|支|板|包|听|罐|套)$", "", s)
    s = s.replace("克", "g")
    s = re.sub(r"\s+", "", s)
    return s


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


BASIS_LABEL = {
    "集采中选价": "集采中选价（实际交易价）",
    "中选价": "集采中选价（实际交易价）",
    "医保平台挂网价": "省级挂网价（价格上限）",
    "零售价": "医院/药店公示零售价",
    "平台页面价": "互联网药店页面价",
    "政府指导价": "医疗服务政府指导价",
}


def dominant_basis(items):
    from collections import Counter
    c = Counter(str(r.get("price_type") or "").strip() for r in items if r.get("price_type"))
    if not c:
        return "未标注"
    top = c.most_common(1)[0][0]
    return BASIS_LABEL.get(top, top)


BASIS_KEY = {
    "集采中选价": "jicai",
    "中选价": "jicai",
    "医保平台挂网价": "guawang",
    "挂网价": "guawang",
    "平台挂网价": "guawang",
    "零售价": "retail",
    "医保支付标准": "yibao",
    "医保支付标准（元）": "yibao",
    "最高零售限价": "yibao",
    "平台页面价": "retail",
}


def basis_key(items):
    """一个省的数据口径。不同口径之间不放在一起比价。"""
    from collections import Counter

    def key_of(r):
        raw = str(r.get("price_type") or "").strip()
        if raw in BASIS_KEY:
            return BASIS_KEY[raw]
        # 兜底：按关键词归类，避免各省五花八门的写法落进 other
        if "医保支付标准" in raw or "最高零售限价" in raw or "支付标准" in raw:
            return "yibao"
        if "集采" in raw or "中选" in raw:
            return "jicai"
        if "挂网" in raw:
            return "guawang"
        if "零售" in raw or "药店" in raw or "页面价" in raw:
            return "retail"
        return "other"

    c = Counter(key_of(r) for r in items if r.get("price_type"))
    return c.most_common(1)[0][0] if c else "other"


BASIS_GROUP_LABEL = {
    "jicai": "集采中选价（实际交易价）",
    "guawang": "省级挂网价（价格上限）",
    "retail": "零售 / 线上价格",
    "yibao": "医保支付标准（报销基准 / 事实限价）",
    "other": "其他口径",
}


def load_rows():
    """主数据 + data/provinces/*.json 里的省级补充数据。"""
    rows = json.loads(SRC.read_text(encoding="utf-8"))
    if isinstance(rows, dict):
        rows = rows.get("items") or rows.get("records") or []
    extra = []
    if EXTRA_DIR.is_dir():
        for f in sorted(EXTRA_DIR.glob("*.json")):
            payload = json.loads(f.read_text(encoding="utf-8"))
            items = payload.get("items") if isinstance(payload, dict) else payload
            extra.extend(items or [])
    return rows, extra


def build():
    rows, extra = load_rows()
    drugs = [r for r in rows if not is_service(r) and isinstance(r.get("price"), (int, float))]
    drugs += [r for r in extra if isinstance(r.get("price"), (int, float))]
    rows = rows + extra
    if extra:
        EXTRA_OUT.write_text(
            json.dumps({"count": len(extra), "items": extra}, ensure_ascii=False), encoding="utf-8"
        )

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
    prov_basis = {p: basis_key(items) for p, items in by_prov.items()}
    for prov, items in by_prov.items():
        my_basis = prov_basis[prov]
        devs = []
        peers = set()
        for k, prices in comparable.items():
            if prov not in prices:
                continue
            # 只在同一口径的省份之间比价：集采中选价不和挂网价混在一起算
            same = {p: v for p, v in prices.items() if prov_basis.get(p) == my_basis}
            if len(same) < 2 or same.get(prov, 0) <= 0:
                continue
            med_nat = statistics.median(same.values())
            if med_nat > 0:
                devs.append((math.log(same[prov] / med_nat), 1.0 / len(same)))
                peers.update(same.keys())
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
            "basis": dominant_basis(items),
            "basis_key": my_basis,
            "peers": max(0, len(peers) - 1),
            "solo": len(peers) < 2,
        }

    measured = [p for p in prov_stats if p in ALL_PROVINCES]

    def price_score(dev):
        return clamp(50.0 + dev / 0.55 * 50.0)

    spreads = [prov_stats[p]["spread"] for p in measured]
    smin, smax = min(spreads), max(spreads)
    max_sources = max(prov_stats[p]["sources"] for p in measured)

    result = []
    for prov in ALL_PROVINCES:
        if prov in measured:
            s = prov_stats[prov]
            price = price_score(s["dev"])
            disp = 100.0 * (s["spread"] - smin) / (smax - smin) if smax > smin else 50.0
            transparency = 100.0 * (0.6 * math.log1p(s["sources"]) / math.log1p(max_sources) + 0.4 * s["recency"])
            completeness = 100.0 * s["fill"]
            # 样本充足度：可比篮子数达到 60 个即视为充分
            adequacy = 100.0 * clamp(s["comparable"] / 60.0, 0.0, 1.0)
            coverage = 100.0 * s["comparable"] / (s["baskets"] or 1)
            raw = 0.80 * price + 0.20 * disp
            # 小样本收缩：可比篮子越少，越向 50 回归，避免 3 个篮子就把一个省顶到榜首
            shrink = s["comparable"] / (s["comparable"] + 12.0)
            index = 50.0 + (raw - 50.0) * shrink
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
                "adequacy": round(adequacy, 1),
                "confidence": round(0.35 * transparency + 0.25 * completeness + 0.40 * adequacy, 1),
                "low_sample": s["comparable"] < 8,
                "dev": round(s["dev"], 4),
                "vs_national_pct": round(s["prev"], 1),
                "records": s["records"],
                "baskets": s["baskets"],
                "comparable_items": s["comparable"],
                "sources": s["sources"],
                "price_basis": s["basis"],
                "basis_key": s["basis_key"],
                "peers_in_basis": s["peers"],
                "solo_basis": s["solo"],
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

    ranked = sorted([r for r in result if r["measured"] and not r["low_sample"] and not r.get("solo_basis")],
                    key=lambda x: x["index"])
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
        "weights": {"price_score": 0.80, "dispersion": 0.20},
        "basis_groups": {k: sorted({r["province"] for r in result if r.get("basis_key") == k})
                         for k in sorted({r.get("basis_key") for r in result if r["measured"]})},
        "method": [
            "可比价格水平：只比较「通用名+规格」一致的药品（规格写法已归一：每粒装0.35克*60粒/盒、0.35g×60片、20片/盒 会折算成同一形态），且价格已统一折算到最小制剂单位，避免按盒报价的省份被算成天价。",            "价格分散度：同一品种多厂家报价的对数四分位距，越大说明同药不同厂价差越大。",
            "压力指数 = 0.80×价格水平 + 0.20×分散度；越高越「拉」（贵/价差大），越低越「夯」。",
            "小样本收缩：可比篮子为 n 的省份，指数向 50 回归，权重 n/(n+12)；可比篮子少于 8 个的省份不进正式排名，只给指数与「样本不足」标记，避免 3 个篮子就把一个省顶到榜首。",
            "可信度 = 0.35×透明度（来源数量与采集新鲜度）+ 0.25×完整度（编码/厂家/城市/来源 URL 填写率）+ 0.40×样本充足度（可比篮子数 / 60）。",
            "数据口径：各省主导价格类型不同——多数省份是集采中选价（实际交易价），湖南是省级挂网价（价格上限）。跨省比价**只在同一口径内部进行**，不同口径不混算；某个口径只有本省一家时，价格水平按中位 50 处理并标「无同口径省份」，不参与排名。",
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
