# -*- coding: utf-8 -*-
"""构建全球医疗费用数据集（data/world.json）。

数据源（全部公开、免账号）：
1. WHO Global Health Expenditure Database（GHED，经 GHO OData API）
   - GHED_CHE_pc_US_SHA2011   人均经常性卫生支出（现价美元）
   - GHED_CHEGDP_SHA2011      经常性卫生支出占 GDP（%）
   - GHED_OOPSCHE_SHA2011     个人自付占经常性卫生支出（%）
   覆盖 195 国 / 2000—2024 逐年。
2. OECD SDMX 药品市场关键指标（HEALTH_PHMC@DF_KEY_INDIC）
   - PH_SALES × USD_PPP_PS × PHARMACEUTICAL=_T  人均药品支出（PPP 美元）
   覆盖 36 国 / 2010—2025。

口径：所有"水平"类指标都换算成「100 = 当年全球中位」，方便和国内版地形图一致。
"""
import json
import os
import statistics
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw_world")
OUT = os.path.join(ROOT, "data", "world.json")

# ISO3 → 中文名（覆盖主要国家；未收录的回退英文名）
ZH = {
    "CHN": "中国", "USA": "美国", "JPN": "日本", "DEU": "德国", "GBR": "英国",
    "FRA": "法国", "IND": "印度", "BRA": "巴西", "RUS": "俄罗斯", "CAN": "加拿大",
    "AUS": "澳大利亚", "ITA": "意大利", "ESP": "西班牙", "KOR": "韩国", "MEX": "墨西哥",
    "IDN": "印度尼西亚", "TUR": "土耳其", "SAU": "沙特", "ARG": "阿根廷", "ZAF": "南非",
    "NLD": "荷兰", "CHE": "瑞士", "SWE": "瑞典", "NOR": "挪威", "DNK": "丹麦",
    "FIN": "芬兰", "BEL": "比利时", "AUT": "奥地利", "IRL": "爱尔兰", "PRT": "葡萄牙",
    "GRC": "希腊", "POL": "波兰", "CZE": "捷克", "HUN": "匈牙利", "ROU": "罗马尼亚",
    "BGR": "保加利亚", "HRV": "克罗地亚", "SVN": "斯洛文尼亚", "SVK": "斯洛伐克",
    "EST": "爱沙尼亚", "LVA": "拉脱维亚", "LTU": "立陶宛", "LUX": "卢森堡", "ISL": "冰岛",
    "ISR": "以色列", "EGY": "埃及", "NGA": "尼日利亚", "KEN": "肯尼亚", "ETH": "埃塞俄比亚",
    "PAK": "巴基斯坦", "BGD": "孟加拉国", "VNM": "越南", "THA": "泰国", "MYS": "马来西亚",
    "SGP": "新加坡", "PHL": "菲律宾", "NZL": "新西兰", "CHL": "智利", "COL": "哥伦比亚",
    "PER": "秘鲁", "VEN": "委内瑞拉", "UKR": "乌克兰", "IRN": "伊朗", "IRQ": "伊拉克",
    "ARE": "阿联酋", "QAT": "卡塔尔", "KWT": "科威特", "MAR": "摩洛哥", "DZA": "阿尔及利亚",
    "TUN": "突尼斯", "GHA": "加纳", "TZA": "坦桑尼亚", "UGA": "乌干达", "ZWE": "津巴布韦",
    "CUB": "古巴", "KAZ": "哈萨克斯坦", "UZB": "乌兹别克斯坦", "MNG": "蒙古", "NPL": "尼泊尔",
    "LKA": "斯里兰卡", "MMR": "缅甸", "KHM": "柬埔寨", "LAO": "老挝", "BRN": "文莱",
    "HKG": "香港", "TWN": "台湾", "MAC": "澳门", "SRB": "塞尔维亚", "BIH": "波黑",
    "MKD": "北马其顿", "ALB": "阿尔巴尼亚", "GEO": "格鲁吉亚", "ARM": "亚美尼亚",
    "AZE": "阿塞拜疆", "BLR": "白俄罗斯", "MDA": "摩尔多瓦", "CYP": "塞浦路斯", "MLT": "马耳他",
    # 国土面积太小、110m 边界里没有的国家
    "AND": "安道尔", "ATG": "安提瓜和巴布达", "BHR": "巴林", "BRB": "巴巴多斯", "COK": "库克群岛",
    "COM": "科摩罗", "CPV": "佛得角", "DMA": "多米尼克", "FSM": "密克罗尼西亚", "GRD": "格林纳达",
    "KIR": "基里巴斯", "KNA": "圣基茨和尼维斯", "LCA": "圣卢西亚", "LIE": "列支敦士登", "MCO": "摩纳哥",
    "MDV": "马尔代夫", "MHL": "马绍尔群岛", "MUS": "毛里求斯", "NIU": "纽埃", "NRU": "瑙鲁",
    "PLW": "帕劳", "SMR": "圣马力诺", "STP": "圣多美和普林西比", "SYC": "塞舌尔", "TON": "汤加",
    "TUV": "图瓦卢", "VCT": "圣文森特和格林纳丁斯", "WSM": "萨摩亚", "CHN": "中国",
}

# OECD REF_AREA → ISO3 一般一致，个别不同
OECD_FIX = {"OECD": None}


def load_zh_names():
    """从站点用的世界边界文件里取 ISO3 → 中文名（Natural Earth 自带 NAME_ZH）。"""
    path = os.path.join(ROOT, "app", "world-countries.json")
    out = {}
    try:
        d = json.load(open(path, encoding="utf-8"))
        for f in d["features"]:
            pr = f["properties"]
            iso = pr.get("iso3")
            zh = pr.get("name_zh")
            if iso and zh and zh != pr.get("name"):
                out[iso] = zh
    except Exception:
        pass
    return out


def load_compact():
    """优先读压缩后的 data/raw_world/compact.json（195 国 × 2000—2024，约 200 KB）；
    没有就退回原始的 GHO/OECD 原始文件。"""
    path = os.path.join(RAW, "compact.json")
    if os.path.exists(path):
        d = json.load(open(path, encoding="utf-8"))
        def conv(t):
            return {iso: {int(y): float(v) for y, v in years.items()}
                    for iso, years in t.items()}
        return (conv(d["GHED_CHE_pc_US_SHA2011"]),
                conv(d["GHED_CHEGDP_SHA2011"]),
                conv(d["GHED_OOPSCHE_SHA2011"]),
                conv(d["OECD_PH_SALES_PPP"]))
    che = load_gho("GHED_CHE_pc_US_SHA2011", "che_us")
    gdp = load_gho("GHED_CHEGDP_SHA2011", "che_gdp")
    oop = load_gho("GHED_OOPSCHE_SHA2011", "oop")
    return che, gdp, oop, load_oecd_drug()


def load_gho(code, key):
    """返回 {iso3: {year: value}}"""
    path = os.path.join(RAW, code + ".json")
    d = json.load(open(path, encoding="utf-8"))["value"]
    out = defaultdict(dict)
    for r in d:
        if r.get("SpatialDimType") != "COUNTRY":
            continue
        v = r.get("NumericValue")
        y = r.get("TimeDim")
        if v is None or not y:
            continue
        out[r["SpatialDim"]][int(y)] = float(v)
    return out


def load_oecd_drug():
    """人均药品支出（USD PPP），返回 {iso3: {year: value}}"""
    import csv
    path = os.path.join(RAW, "oecd_pharma.csv")
    out = defaultdict(dict)
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["MEASURE"] != "PH_SALES" or r["UNIT_MEASURE"] != "USD_PPP_PS":
                continue
            if r["PHARMACEUTICAL"] not in ("_T", "TOT", "TOTAL"):
                continue
            try:
                v = float(r["OBS_VALUE"])
                y = int(r["TIME_PERIOD"])
            except (TypeError, ValueError):
                continue
            iso = r["REF_AREA"]
            if iso in OECD_FIX and OECD_FIX[iso] is None:
                continue
            out[iso][y] = v
    return out


def index_by_year(table, years):
    """把绝对值换成「100 = 当年全球中位」。返回 {year: {iso3: index}} 和 {year: median}"""
    idx, med = {}, {}
    for y in years:
        vals = [(k, v[y]) for k, v in table.items() if v.get(y) is not None and v[y] > 0]
        if len(vals) < 5:
            continue
        m = statistics.median([v for _, v in vals])
        if not m:
            continue
        med[y] = round(m, 1)
        idx[y] = {k: round(100.0 * v / m, 1) for k, v in vals}
    return idx, med


def main():
    che, gdp, oop, drug = load_compact()

    all_years = sorted({y for t in (che, gdp, oop, drug) for v in t.values() for y in v})
    y0, y1 = min(all_years), max(all_years)
    years = list(range(y0, y1 + 1))

    idx_che, med_che = index_by_year(che, years)
    idx_oop, med_oop = index_by_year(oop, years)
    idx_gdp, med_gdp = index_by_year(gdp, years)
    idx_drug, med_drug = index_by_year(drug, years)

    zh_map = load_zh_names()
    zh_map["CHN"] = "中国"   # 边界文件里写的是"中华人民共和国"，地图标签太长
    isos = sorted({k for t in (che, gdp, oop, drug) for k in t})
    countries = []
    for iso in isos:
        rec = {
            "iso3": iso,
            "name": zh_map.get(iso) or ZH.get(iso) or iso,
            "che": che.get(iso, {}).get(2024) or che.get(iso, {}).get(2023),
            "che_gdp": gdp.get(iso, {}).get(2024) or gdp.get(iso, {}).get(2023),
            "oop": oop.get(iso, {}).get(2024) or oop.get(iso, {}).get(2023),
            "drug": drug.get(iso, {}).get(2025) or drug.get(iso, {}).get(2024) or drug.get(iso, {}).get(2023),
            "history": {
                "che": {str(y): che.get(iso, {}).get(y) for y in years if che.get(iso, {}).get(y) is not None},
                "oop": {str(y): oop.get(iso, {}).get(y) for y in years if oop.get(iso, {}).get(y) is not None},
                "che_gdp": {str(y): gdp.get(iso, {}).get(y) for y in years if gdp.get(iso, {}).get(y) is not None},
                "drug": {str(y): drug.get(iso, {}).get(y) for y in years if drug.get(iso, {}).get(y) is not None},
            },
            "index": {
                "che": {str(y): idx_che.get(y, {}).get(iso) for y in years if idx_che.get(y, {}).get(iso) is not None},
                "oop": {str(y): idx_oop.get(y, {}).get(iso) for y in years if idx_oop.get(y, {}).get(iso) is not None},
                "che_gdp": {str(y): idx_gdp.get(y, {}).get(iso) for y in years if idx_gdp.get(y, {}).get(iso) is not None},
                "drug": {str(y): idx_drug.get(y, {}).get(iso) for y in years if idx_drug.get(y, {}).get(iso) is not None},
            },
        }
        countries.append(rec)

    payload = {
        "generated_at": "2026-12-19",
        "meta": {
            "title": "全球医疗费用地形图",
            "scope": "各国医疗支出与药品支出，统一折算为「100 = 当年全球中位」",
            "countries": len(countries),
            "years": [years[0], years[-1]],
            "sources": [
                "WHO Global Health Expenditure Database (GHED) via GHO OData API：人均卫生支出（美元）、卫生支出占 GDP、个人自付占比，195 国 2000—2024",
                "OECD Health Statistics (SDMX)：人均药品支出（PPP 美元），36 国 2010—2025",
            ],
            "medians": {
                "che": {str(k): v for k, v in med_che.items()},
                "oop": {str(k): v for k, v in med_oop.items()},
                "che_gdp": {str(k): v for k, v in med_gdp.items()},
                "drug": {str(k): v for k, v in med_drug.items()},
            },
            "method": [
                "人均卫生支出：GHED 的经常性卫生支出（CHE）÷ 常住人口，现价美元；指数 = 该国值 ÷ 当年全球中位 × 100。",
                "药品支出：OECD 各国药品（ATC 全类别合计）人均支出，已按购买力平价折算；只覆盖 OECD+伙伴国 36 个，其他国家暂无公开可比值。",
                "自付占比：居民自掏腰包部分占卫生总费用比例，越高说明个人负担越重，属「拉」。",
                "所有年份按当年中位各自归一，因此颜色反映的是「相对当年世界的贵/便宜」，不是绝对价格。",
            ],
        },
        "years": years,
        "countries": countries,
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("countries", len(countries), "years", years[0], "-", years[-1], "size", os.path.getsize(OUT))
    for k in ("che", "oop", "drug"):
        n = sum(1 for c in countries if c[k] is not None)
        print(" ", k, "有最新值", n)
    top = sorted([c for c in countries if c["index"]["che"].get("2023")], key=lambda c: -c["index"]["che"]["2023"])[:5]
    print(" 人均支出最贵(2023)", [(c["name"], c["index"]["che"]["2023"]) for c in top])


if __name__ == "__main__":
    main()
