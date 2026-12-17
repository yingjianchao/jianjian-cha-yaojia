#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""西藏：从自治区药械集中采购平台公示附件（xlsx/xls）提取药品挂网价 / 最高限价 / 集采中选价。
数据源：https://ggfw.ylbzj.xizang.gov.cn/webPortal/showListZCFG.html?catalogId=2
附件缓存目录：<repo>/../xz/dl（见 scripts/README 说明）
"""
import os, re, json, sys, glob
import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DL = os.environ.get("XZ_DL", os.path.join(os.path.dirname(REPO), "xz", "dl"))
OUT = os.path.join(REPO, "data", "drug_caps", "xizang.json")

NAME_KEYS = ["药品通用名", "通用名", "药品名称", "产品名称", "品种名称", "药品名"]
SPEC_KEYS = ["规格包装", "实际规格", "规格", "品种规格"]
MFR_KEYS = ["生产企业", "申报企业", "投标企业", "上市许可持有人"]
CODE_KEYS = ["药品统一编码", "医保编码", "药品编码", "产品编号", "YPID"]

# 价格列 → 类型（越靠前优先级越高）
PRICE_RULES = [
    ("西藏最高限价", "最高限价"),
    ("最高限价", "最高限价"),
    ("挂网价", "挂网价"),
    ("挂网价格", "挂网价"),
    ("中选价", "集采中选价"),
    ("中选价格", "集采中选价"),
    ("拟中选价格", "集采中选价"),
    ("红线价", "红线价"),
    ("调整后价格", "挂网价"),
]

def norm(s):
    return re.sub(r"[\s\u3000\n\r]+", "", str(s)) if s is not None else ""

def find_col(hdr, keys):
    for k in keys:
        for j, c in enumerate(hdr):
            if k in c:
                return j
    return None

def price_cols(hdr):
    """返回 [(列号, 类型)]，按优先级排序；同名列只取一次。"""
    order = [("挂网价", "挂网价"), ("挂网价格", "挂网价"), ("中选价格", "集采中选价"),
             ("中选价", "集采中选价"), ("拟中选价格", "集采中选价"), ("调整后价格", "挂网价"),
             ("最终公示挂网价", "挂网价"), ("最高限价", "最高限价"), ("红线价", "红线价"),
             ("价格", "挂网价")]
    res, used = [], set()
    for key, t in order:
        for j, c in enumerate(hdr):
            if j in used: continue
            if key in c and "价" in c and not c.endswith("单位") and c not in ("计价单位","价格单位") and "是否" not in c:
                res.append((j, t)); used.add(j); break
    return res

def num(v):
    if v is None: return None
    if isinstance(v, (int, float)): return float(v)
    s = str(v).replace(",", "").replace("元", "").strip()
    m = re.match(r"^(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None

def parse_sheet(ws, src_name, out, stat):
    hdr = None; hrow = 0
    for i, row in enumerate(ws.iter_rows(max_row=8, values_only=True)):
        cells = [norm(c) for c in row]
        joined = "".join(cells)
        if ("价" in joined) and any(k in joined for k in NAME_KEYS + ["编码", "规格"]):
            hdr, hrow = cells, i
            break
    if not hdr: return
    nj = find_col(hdr, NAME_KEYS); sj = find_col(hdr, SPEC_KEYS)
    mj = find_col(hdr, MFR_KEYS); cj = find_col(hdr, CODE_KEYS)
    pcs = price_cols(hdr)
    if nj is None or not pcs:
        return
    n = 0
    for row in ws.iter_rows(min_row=hrow + 2, max_row=min(ws.max_row, hrow + 30000), values_only=True):
        try:
            name = norm(row[nj])
        except IndexError:
            continue
        if not name or len(name) < 2 or len(name) > 60: continue
        spec = norm(row[sj])[:80] if sj is not None and sj < len(row) else ""
        mfr = norm(row[mj])[:60] if mj is not None and mj < len(row) else ""
        code = norm(row[cj]) if cj is not None and cj < len(row) else ""
        got = {}
        for j, t in pcs:
            v = num(row[j]) if j < len(row) else None
            if v is not None and 0 < v < 200000:
                got.setdefault(t, v)
        for t, v in got.items():
            out.append({"name": name, "spec": spec, "type": t, "price": round(v, 2),
                        "mfr": mfr, "code": code, "src": src_name})
            n += 1
    stat.append((os.path.basename(src_name), ws.title, ",".join(t for _, t in pcs), n))

def main():
    files = sorted(glob.glob(os.path.join(DL, "*.xlsx")))
    entries, stat = [], []
    for f in files:
        if open(f, "rb").read(2) != b"PK": continue
        try:
            wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        except Exception:
            continue
        for ws in wb.worksheets:
            try:
                parse_sheet(ws, os.path.basename(f), entries, stat)
            except Exception:
                pass
        wb.close()
    # 去重：同 (name, spec, type) 取最低价
    best = {}
    for e in entries:
        k = (e["name"], e["spec"], e["type"])
        if k not in best or e["price"] < best[k]["price"]:
            best[k] = e
    final = list(best.values())
    meta = {
        "key": "xizang", "province": "西藏",
        "source": "西藏自治区药械集中采购及医药价格监管平台（ggfw.ylbzj.xizang.gov.cn）公示附件",
        "url": "https://ggfw.ylbzj.xizang.gov.cn/webPortal/showListZCFG.html?catalogId=2",
        "policy": "挂网价 / 西藏最高限价 / 集采中选价（国采、省际联盟、中药饮片联采），取自官方公示 xlsx 附件",
        "attachments": len(files),
    }
    json.dump({"meta": meta, "entries": final}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("sheets parsed:")
    for s in stat: print("  ", s)
    print("raw", len(entries), "-> dedup", len(final))
    from collections import Counter
    print(Counter(e["type"] for e in final))

if __name__ == "__main__":
    main()
