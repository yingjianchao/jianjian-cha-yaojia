#!/usr/bin/env python3
"""构建分省人均卫生总费用（交叉验证维度）。

数据源：《中国卫生健康统计年鉴》表 4-1-2「各年各地区卫生总费用」
  - 2024 卷 → 2022 年数据（nh/nj2024.txt）
  - 2025 卷 → 2023 年数据（nh/nj2025.txt）
两份文本由 pdftotext -layout 从国家卫健委官方 PDF 提取。

产出：data/percapita_health.json
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NH = os.environ.get("NH_DIR", os.path.join(os.path.dirname(ROOT), "nh"))

PROVINCES = [
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
    "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
    "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
    "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
]
ALIAS = {"内 蒙 古": "内蒙古"}

NAME_RE = re.compile(r"^\s*(全\s*国|" + "|".join("\s*".join(p) for p in PROVINCES) + r")")


def parse_table(path, marker):
    """返回 ({省份: rec}, 全国 rec)"""
    txt = open(path, encoding="utf-8", errors="ignore").read()
    idx = txt.find(marker)
    if idx < 0:
        sys.exit(f"未找到表：{marker} in {path}")
    block = txt[idx: idx + 9000]
    out = {}
    national = None
    for line in block.splitlines():
        m = NAME_RE.match(line)
        if not m:
            continue
        name = re.sub(r"\s+", "", m.group(1))
        rest = line[m.end():]
        # 列之间用 2 个以上空格分隔，千分位只用一个空格
        toks = [t.replace(" ", "").replace("\u00a0", "") for t in re.split(r"\s{2,}", rest.strip()) if t.strip()]
        toks = [t for t in toks if re.fullmatch(r"-?\d+(?:\.\d+)?", t)]
        if len(toks) < 9:
            continue
        vals = toks[-9:]
        try:
            rec = {
                "total_yi": float(vals[0]),
                "gov_yi": float(vals[1]),
                "social_yi": float(vals[2]),
                "personal_yi": float(vals[3]),
                "gov_share": float(vals[4]),
                "social_share": float(vals[5]),
                "personal_share": float(vals[6]),
                "gdp_share": float(vals[7]),
                "per_capita": float(vals[8]),
            }
        except (ValueError, IndexError):
            continue
        if name == "全国":
            national = rec
        else:
            out[name] = rec
    return out, national


def main():
    dst = os.path.join(ROOT, "data", "percapita_health.json")
    if not os.path.isdir(NH) and os.path.exists(dst):
        print(f"SKIP: 未找到年鉴文本目录 {NH}，保留现有 {dst}")
        return
    y2022, n2022 = parse_table(os.path.join(NH, "nj2024.txt"), "4-1-2   2022年各地区卫生总费用")
    y2023, n2023 = parse_table(os.path.join(NH, "nj2025.txt"), "4-1-2   2023年各地区卫生总费用")

    rows = []
    for p in PROVINCES:
        r = {"province": p}
        if p in y2022:
            r["y2022"] = y2022[p]
        if p in y2023:
            r["y2023"] = y2023[p]
        if len(r) > 1:
            rows.append(r)

    doc = {
        "meta": {
            "title": "分省人均卫生总费用（筹资口径）",
            "unit": "元/人，卫生总费用合计为亿元",
            "source": "《中国卫生健康统计年鉴》表 4-1-2 各地区卫生总费用",
            "source_url": "https://www.nhc.gov.cn/mohwsbwstjxxzx/tjtjnj/202601/4c453cf4278941ab8465846d1dc90e08/files/2024%E4%B8%AD%E5%9B%BD%E5%8D%AB%E7%94%9F%E5%81%A5%E5%BA%B7%E7%BB%9F%E8%AE%A1%E5%B9%B4%E9%89%B4-%E7%BB%88.pdf",
            "years": [2022, 2023],
            "note": "年鉴分省表滞后一年：2025 卷收录 2023 年决算数，2024 年分省数待 2026 卷。卫生总费用含政府、社会、个人三部分，口径大于居民自付的「人均医疗保健消费支出」。",
            "provinces": len(rows),
        },
        "national": {"y2022": n2022, "y2023": n2023},
        "rows": rows,
    }
    json.dump(doc, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {dst}: {len(rows)} provinces")
    for r in sorted(rows, key=lambda x: -x.get("y2023", {}).get("per_capita", 0))[:5]:
        print(" ", r["province"], r["y2023"]["per_capita"])
    print(" 全国 2023:", n2023 and n2023["per_capita"])
    if len(rows) < 31:
        print("!! 缺省:", [p for p in PROVINCES if p not in {r['province'] for r in rows}])


if __name__ == "__main__":
    main()
