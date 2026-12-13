"""抽取浙江《省级公立医院医疗服务价格项目汇总表》→ data/medical_services/zhejiang.json

注意：这是**医疗服务价格**（诊疗/检查/手术/护理等项目的收费），不是药品价格。

PDF 有两种版式：
  A 新版 8 列（序号/项目编码/项目名称/服务产出/价格构成/计价单位/价格（元）/计价说明）
  B 旧版 5 列（编码/项目名称/计价单位/价格/备注）
所以不按固定列号取，而是逐行启发式定位：找出像编码的格子，再往后找计价单位和纯数字价格。
"""
import json
import re
from pathlib import Path

import pdfplumber

RAW = Path(__file__).resolve().parent.parent.parent / "dl" / "zj_medical"
OUT = Path(__file__).resolve().parent.parent / "data" / "medical_services"
FILES = {
    "综合医疗服务类": "综合医疗服务类.pdf",
    "医技诊疗类": "医技诊疗类.pdf",
    "临床诊疗类": "临床诊疗类.pdf",
    "中医及民族医诊疗类": "中医及民族医诊疗类.pdf",
    "口腔种植类": "口腔种植类.pdf",
    "辅助生殖类": "辅助生殖类.pdf",
    "外照射治疗": "外照射治疗.pdf",
    "脑机接口": "脑机接口.pdf",
    "产科类": "产科类.pdf",
    "护理类": "护理类.pdf",
}
UNITS = {"次", "日", "小时", "项", "部位", "每个", "每侧", "每牙", "每牙位", "每人", "每人次",
         "每疗程", "每支", "每例", "每张", "每片", "每孔", "每区", "每野", "每10分钟",
         "每分钟", "每日", "每24小时", "每夜", "每瓶", "每袋", "每只", "每套", "每件",
         "人次", "天", "周", "月", "每根", "每管", "每管·日", "每点", "每个部位", "每侧次"}
CODE = re.compile(r"^\d{9,15}$")
NUM = re.compile(r"^\d+(?:\.\d+)?$")

CFG = {
    "vertical_strategy": "text",
    "horizontal_strategy": "text",
    "text_tolerance": 3,
    "intersection_tolerance": 5,
}


def clean(c):
    return (c or "").replace("\n", "").strip()


def rows_from_table(t):
    out = []
    for row in t:
        cells = [clean(c) for c in row]
        ci = next((i for i, c in enumerate(cells) if CODE.match(c)), None)
        if ci is None:
            continue
        rest = cells[ci + 1:]
        name = next((c for c in rest if c and not c.startswith("（") and not NUM.match(c)), "")
        unit = next((c for c in rest if c in UNITS), "")
        price = None
        if unit and unit in rest:
            after = rest[rest.index(unit) + 1:]
            price = next((float(c) for c in after if NUM.match(c)), None)
        if price is None:
            nums = [float(c) for c in rest if NUM.match(c)]
            if nums:
                price = nums[-1]
        out.append({
            "code": cells[ci],
            "name": name,
            "unit": unit,
            "price": price,
            "note": next((c for c in rest if c and not NUM.match(c) and c not in UNITS and c != name), ""),
        })
    return out


def parse(path, category):
    found = {}
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            for cfg in (None, CFG):
                tables = page.extract_tables() if cfg is None else page.extract_tables(cfg)
                for t in tables:
                    for r in rows_from_table(t):
                        cur = found.get(r["code"])
                        if cur is None or (cur.get("price") is None and r.get("price") is not None):
                            r["category"] = category
                            found[r["code"]] = r
    return list(found.values())


def main():
    all_rows = []
    for cat, fn in FILES.items():
        f = RAW / fn
        if not f.exists():
            print("MISS", fn)
            continue
        rows = parse(f, cat)
        priced = sum(1 for r in rows if r["price"] is not None)
        print(f"{cat:14s} rows={len(rows):5d} priced={priced:5d}")
        all_rows.extend(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "province": "浙江",
            "source": "浙江省医疗保障局·浙江省省级公立医院医疗服务价格项目汇总表（2025年10月15日起）",
            "url": "https://ybj.zj.gov.cn/art/2025/10/20/art_1229225636_5663046.html",
            "scope": "医疗服务价格：诊疗/检查/手术/护理等项目收费，不是药品价格",
            "count": len(all_rows),
            "priced": sum(1 for r in all_rows if r["price"] is not None),
        },
        "items": all_rows,
    }
    (OUT / "zhejiang.json").write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print("total", len(all_rows), "priced", payload["meta"]["priced"])


if __name__ == "__main__":
    main()
