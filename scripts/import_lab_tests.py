#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把各省「检验类医疗服务价格项目」价格表并进 data/medical_services/<prov>.json。

背景：国家医保局 2026-08-14 印发《检验类医疗服务价格项目立项指南（试行）》（662 主项目 / 114 加收 / 7 扩展），
此后各省陆续公布本省检验类价格表（含国码 15 位 + 价格）。站内原有数据主要是“整合过的类别”（消化、病理、眼科…），
检验类基本空着，所以搜“维生素”“过敏原”只有个位数命中。本脚本按省补这块。

用法：python3 scripts/import_lab_tests.py [省key ...]
支持：hn（湖南，xlsx 定点列）、jx（江西，xlsx + 映射表补国码）
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT.parent / "map"
DST = ROOT / "data" / "medical_services"


def clean(s):
    s = str(s or "").replace("\r", "").replace("\n", "")
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s.replace("（ ", "（").replace(" ）", "）")


def to_price(v):
    s = str(v or "").replace(",", "").strip()
    if not re.match(r"^-?\d+(\.\d+)?$", s):
        return None
    p = float(s)
    return p if 0 < p < 100000 else None


def read_xlsx(path):
    return pd.read_excel(path, header=None, dtype=str).fillna("")


def find_header(df, must=("序号", "项目名称")):
    for i in range(min(12, len(df))):
        cells = [str(x).strip() for x in df.iloc[i].tolist()]
        if all(any(m == c for c in cells) for m in must):
            return i, cells
    return None, None


def parse_hunan():
    """附件1 湖南省检验类医疗服务项目价格表：编码/名称/单位/在长部省属医疗机构价格"""
    df = read_xlsx(MAP / "dl/hn/00.xlsx")
    hdr, cols = find_header(df)
    ci, ni, ui = cols.index("项目编码"), cols.index("项目名称"), cols.index("计价单位")
    pi = next((j for j, c in enumerate(cols) if "在长部省属" in c or "价格" == c), None)
    out = []
    for r in range(hdr + 1, len(df)):
        row = [str(x).strip() for x in df.iloc[r].tolist()]
        if len(row) <= max(ci, ni, ui, pi):
            continue
        code = row[ci]
        if not re.match(r"^\d{15}$", code):
            continue
        price = to_price(row[pi])
        out.append({"code": code, "name": clean(row[ni]), "unit": clean(row[ui]),
                    "price": price, "category": "检验类",
                    "price_type": "在长部省属医疗机构最高价", "src": "湖南检验类立项指南公示 2026-12-10"})
    return out


def parse_jiangxi():
    """附件1 无编码，靠附件2 映射表按项目名称取国码"""
    # 先把映射表做成 名称 -> 国码
    m = {}
    try:
        d2 = read_xlsx(MAP / "dl/jx/01.xlsx")
        hdr2 = cols2 = None
        for i in range(min(12, len(d2))):
            cells = [str(x).strip() for x in d2.iloc[i].tolist()]
            if any("国家项目代码" in c for c in cells):
                hdr2, cols2 = i, cells
                break
        ni2 = cols2.index("项目名称")
        ci2 = next(j for j, c in enumerate(cols2) if "国家项目代码" in c)
        for r in range(hdr2 + 1, len(d2)):
            row = [str(x).strip() for x in d2.iloc[r].tolist()]
            if len(row) <= max(ni2, ci2):
                continue
            nm, cd = clean(row[ni2]), row[ci2]
            if re.match(r"^\d{15}$", cd) and nm:
                m.setdefault(nm, cd)
        print("  江西映射表 名称→国码", len(m), "个")
    except Exception as e:
        print("  江西映射表解析失败:", e)

    df = read_xlsx(MAP / "dl/jx/00.xlsx")
    hdr, cols = find_header(df)
    ni, ui = cols.index("项目名称"), cols.index("计价单位")
    cand = [j for j, c in enumerate(cols) if "价格" in c and "构成" not in c and "基准" not in c]
    pi = cand[-1] if cand else len(cols) - 1
    out = []
    for r in range(hdr + 1, len(df)):
        row = [str(x).strip() for x in df.iloc[r].tolist()]
        if len(row) <= max(ni, ui, pi):
            continue
        nm = clean(row[ni])
        if not nm or len(nm) < 2:
            continue
        out.append({"code": m.get(nm, ""), "name": nm, "unit": clean(row[ui]),
                    "price": to_price(row[pi]), "category": "检验类",
                    "price_type": "在昌省直医院价格", "src": "江西检验类立项指南征求意见 2026-10-19"})
    return out


def parse_jiangsu():
    """附件2 拟规范整合检验类医疗服务价格项目表（公示稿）.pdf，79 页表格"""
    import pdfplumber

    out = []
    with pdfplumber.open(str(MAP / "dl/js/01.pdf")) as pdf:
        for pg in pdf.pages:
            for t in pg.extract_tables() or []:
                if not t:
                    continue
                rows = [[clean(c) for c in r] for r in t]
                hi = next((i for i, r in enumerate(rows[:3]) if any("编码" == c for c in r) and any("价格" in c for c in r)), None)
                if hi is None:
                    continue
                cols = rows[hi]
                ci = cols.index("编码")
                ni = cols.index("项目名称")
                ui = next((j for j, c in enumerate(cols) if "计价单位" in c), None)
                pi = next((j for j, c in enumerate(cols) if "价格" in c and "构成" not in c), None)
                for r in rows[hi + 1:]:
                    if len(r) <= max(ci, ni, pi):
                        continue
                    code, nm = r[ci], r[ni]
                    if not re.match(r"^\d{15}$", code):
                        continue
                    out.append({"code": code, "name": nm,
                                "unit": r[ui] if ui is not None else "",
                                "price": to_price(r[pi]), "category": "检验类",
                                "price_type": "拟定价格（公示稿）",
                                "src": "江苏综合诊查+检验类立项指南公示 2026-12-15"})
    return out


def iter_sheets(path):
    """把 xlsx/xls/docx/pdf 统一 yield 成无表头 DataFrame"""
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xls"):
        yield pd.read_excel(p, header=None, dtype=str).fillna("")
    elif p.suffix.lower() == ".docx":
        import docx

        d = docx.Document(str(p))
        for t in d.tables:
            rows = [[c.text.strip() for c in r.cells] for r in t.rows]
            if len(rows) >= 2:
                yield pd.DataFrame(rows, dtype=str).fillna("")
    elif p.suffix.lower() == ".pdf":
        import pdfplumber

        with pdfplumber.open(str(p)) as pdf:
            for pg in pdf.pages:
                for t in pg.extract_tables() or []:
                    if t and len(t) >= 2:
                        yield pd.DataFrame([[clean(c) for c in r] for r in t], dtype=str).fillna("")


def parse_generic(path, price_type, src, category="检验类"):
    """按列语义解析任一省的价格表：编码(8-15位) / 项目名称 / 计价单位 / 价格"""
    out = []
    for df in iter_sheets(path):
        hdr = cols = None
        for i in range(min(12, len(df))):
            cells = [clean(x) for x in df.iloc[i].tolist()]
            if any(("编码" in c or "代码" in c) and "名称" not in c for c in cells) and any("价格" in c for c in cells):
                hdr, cols = i, cells
                break
        if hdr is None:
            continue
        ci = next((j for j, c in enumerate(cols) if ("编码" in c or "代码" in c) and "名称" not in c), None)
        ni = next((j for j, c in enumerate(cols) if c == "项目名称"), None)
        if ni is None:
            ni = next((j for j, c in enumerate(cols) if c.endswith("名称") and "代码" not in c and "编码" not in c), None)
        ui = next((j for j, c in enumerate(cols) if "计价单位" in c), None)
        cands = [j for j, c in enumerate(cols) if "价格" in c and "构成" not in c and "暂行" not in c]
        pi = cands[0] if cands else None
        if None in (ci, ni, pi):
            continue
        for r in range(hdr + 1, len(df)):
            row = [clean(x) for x in df.iloc[r].tolist()]
            if len(row) <= max(ci, ni, pi):
                continue
            code, nm = row[ci], row[ni]
            if not re.match(r"^\d{8,15}$", code) or len(nm) < 2:
                continue
            out.append({"code": code, "name": nm,
                        "unit": row[ui] if ui is not None and ui < len(row) else "",
                        "price": to_price(row[pi]), "category": category,
                        "price_type": price_type, "src": src})
    return out


def merge(key, new_items, meta_patch):
    f = DST / f"{key}.json"
    d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"meta": {}, "items": []}
    items = [it for it in d.get("items", []) if it.get("category") != "检验类"]
    before = len(d.get("items", []))
    # 按 code 或 (名称,单位) 去重：新数据优先
    seen = set()
    cleaned = []
    for it in new_items:
        k = it.get("code") or (it["name"] + "|" + (it.get("unit") or ""))
        if k in seen:
            continue
        seen.add(k)
        cleaned.append(it)
    items += cleaned
    d["items"] = items
    d.setdefault("meta", {})
    d["meta"].update(meta_patch)
    d["meta"]["count"] = len(items)
    d["meta"]["priced"] = sum(1 for it in items if it.get("price"))
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"  {key}: {before} → {len(items)} 条（新增检验类 {len(cleaned)}，有价 {sum(1 for it in cleaned if it.get('price'))}）")


def main():
    wants = sys.argv[1:] or ["hn", "jx"]
    if "hn" in wants:
        it = parse_hunan()
        print("湖南检验类解析", len(it), "条，有价", sum(1 for x in it if x["price"]))
        merge("hunan", it, {"province": "湖南",
                            "source": "湖南医疗保障局 医疗服务价格项目公示 + 检验类立项指南公示(2026-12-10)",
                            "url": "http://ybj.hunan.gov.cn/ybj/zfgs/202612/t20261210_34123172.html"})
    if "jx" in wants:
        it = parse_jiangxi()
        print("江西检验类解析", len(it), "条，有价", sum(1 for x in it if x["price"]),
              "带国码", sum(1 for x in it if x["code"]))
        merge("jiangxi", it, {"source": "江西医疗保障局 医疗服务价格项目 + 检验类立项指南征求意见(2026-10-19)",
                              "url": "http://ybj.jiangxi.gov.cn/jxsylbzj/col/col27614/content/content_2112123989917237248.html"})


    if "nx" in wants:
        it = parse_generic(MAP / "dl/nx/00.xlsx", "A类价格（三级甲等最高限价）",
                           "宁夏检验类立项指南征求意见 2026-12-14")
        print("宁夏检验类解析", len(it), "条，有价", sum(1 for x in it if x["price"]))
        merge("ningxia", it, {"source": "宁夏医疗保障局 医疗服务价格项目 + 检验类立项指南征求意见(2026-12-14)",
                              "url": "https://ylbz.nx.gov.cn/zfxxgk/fdzdgknr/zqyj/202612/t20261215_5435994.html"})
    if "ah" in wants:
        it = []
        for f in sorted((MAP / "conv/ahlab").glob("*.docx")):
            it += parse_generic(f, "整合后价格（征求意见稿）", "安徽检验类立项指南征求意见 2026-10-16")
        print("安徽检验类解析", len(it), "条，有价", sum(1 for x in it if x["price"]))
        merge("anhui", it, {"source": "安徽医疗保障局 医疗服务价格项目 + 检验类立项指南征求意见(2026-10-16)",
                            "url": "https://ybj.ah.gov.cn/public/7071/150705851.html"})
    if "js" in wants:
        it = parse_jiangsu()
        print("江苏检验类解析", len(it), "条，有价", sum(1 for x in it if x["price"]))
        merge("jiangsu", it, {"source": "江苏医疗保障局 医疗服务价格项目公示 + 综合诊查/检验类立项指南公示(2026-12-15)",
                              "url": "https://ybj.jiangsu.gov.cn/art/2026/12/15/art_86369_11875175.html"})


if __name__ == "__main__":
    main()
