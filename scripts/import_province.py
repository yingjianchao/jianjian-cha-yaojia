# -*- coding: utf-8 -*-
"""通用省级药品价格导入器：把一个省公布的挂网价 / 集采价表格转成 data/provinces/<key>.json。

用法示例（四川·巴中市公布的国省集采药品价格表）：
    python scripts/import_province.py \
        --province 四川 --key sichuan --file sc.xlsx --sheet 附件1 \
        --price-type 集采中选价 \
        --source "巴中市医疗保障局·国、省集采药品及部分挂网药品价格公告（数据源：四川省药械招采交易平台，截至 2026-06-01）" \
        --url "https://ylbzj.cnbz.gov.cn/xxgk/tzgg/24000639.html" \
        --captured 2026-06-04

列名通过 --map 指定，例如 --map name=药品名称 --map spec=规格 --map price=当期价格。
不指定时按常见列名自动识别。表头行自动定位（包含「药品名称」或「通用名」的那一行）。

抽样规则与湖南一致：只保留有价格的行；能与已有省份构成可比篮子（通用名+规格）的行全收，
其余按品种抽样到 --sample 条，避免单省样本量把模型带偏。
"""
import argparse
import json
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "prices.json"
OUT_DIR = ROOT / "data" / "provinces"

HEADER_HINTS = ("药品名称", "通用名", "产品名称", "药品种类")
DEFAULT_MAP = {
    "name": ["药品名称", "通用名", "产品名称"],
    "spec": ["规格", "规格包装", "规格型号"],
    "mfr": ["生产企业", "生产厂家", "中选企业"],
    "unit": ["最小制剂单位", "计价单位", "单位"],
    "form": ["剂型"],
    "price": ["当期价格", "挂网价", "中选价格", "价格", "挂网价格", "中选价"],
    "code": ["药品统一编码", "药品编码", "流水号"],
    "type_flag": ["是否集采中选药品", "是否集采"],
}
UNIT_BY_FORM = [
    ("注射", "支"), ("输液", "瓶"), ("滴眼", "支"), ("滴鼻", "支"), ("喷雾", "瓶"),
    ("片", "片"), ("胶囊", "粒"), ("丸", "丸"), ("颗粒", "袋"), ("散", "袋"), ("粉", "袋"),
    ("口服液", "支"), ("合剂", "瓶"), ("糖浆", "瓶"), ("凝胶", "支"), ("软膏", "支"),
    ("乳膏", "支"), ("贴", "贴"), ("栓", "枚"), ("气雾", "瓶"), ("吸入", "支"),
]


def norm(s):
    s = "" if s is None else str(s).strip()
    s = s.translate(str.maketrans("：（）［］，、；／　", ":()[].,;/ "))
    s = s.replace("×", "*").replace("＊", "*")
    s = re.sub(r"(?<=\d)x(?=\d)", "*", s)
    s = re.sub(r"\s+", "", s.lower())
    s = s.replace("每[粒片支袋丸枚贴]装", "")
    return s.replace("毫克", "mg").replace("毫升", "ml").replace("克", "g")


def to_num(v):
    try:
        f = float(str(v).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def unit_of(form, unit_cell):
    u = str(unit_cell or "").strip()
    if u and len(u) <= 2 and not u.replace(".", "").isdigit():
        return u
    for k, v in UNIT_BY_FORM:
        if k in str(form or ""):
            return v
    return ""


def pack_mult(spec):
    """从「每粒装0.35克*60粒/盒」「20片/板×2板/盒」这类写法里取包装倍数。"""
    s = str(spec or "")
    m = re.search(r"(\d+)\s*[粒片支袋丸枚贴揿喷吸包瓶]", s)
    if m:
        return float(m.group(1))
    return 1.0


def find_header(ws):
    for r, row in enumerate(ws.iter_rows(min_row=1, max_row=30, values_only=True), 1):
        if not row:
            continue
        joined = "".join(str(c) for c in row if c is not None)
        if any(h in joined for h in HEADER_HINTS) and ("规格" in joined):
            return r, {str(c).strip(): i for i, c in enumerate(row) if c is not None}
    raise SystemExit("找不到表头行（需要含「药品名称」和「规格」）")


def pick(cols, key, mapping):
    if mapping.get(key):
        return cols.get(mapping[key])
    for cand in DEFAULT_MAP[key]:
        for title, idx in cols.items():
            if cand in title:
                return idx
    return None


class XlsRows:
    """把老的 .xls（BIFF）伪装成 openpyxl 的 iter_rows 接口。"""

    def __init__(self, path, sheet=None):
        import xlrd
        book = xlrd.open_workbook(path)
        self.sheet = book.sheet_by_name(sheet) if sheet else book.sheet_by_index(0)

    def iter_rows(self, min_row=1, max_row=None, values_only=True):
        last = self.sheet.nrows if max_row is None else min(max_row, self.sheet.nrows)
        for i in range(min_row - 1, last):
            yield tuple(None if v == "" else v for v in self.sheet.row_values(i))


def load_sheet_rows(path, sheet=None):
    if str(path).lower().endswith(".xls"):
        ws = XlsRows(path, sheet)
    else:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.worksheets[0]
    header_row, cols = find_header(ws)
    return {"ws": ws, "header": header_row, "cols": cols}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--province", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--price-type", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--captured", required=True)
    ap.add_argument("--sample", type=int, default=2800)
    ap.add_argument("--map", action="append", default=[], help="列映射，如 name=药品名称")
    ap.add_argument("--divide", default=None,
                    help="把价格除以该列（通常填「转换比」），用于把包装价换成本最小制剂单位价")
    ap.add_argument("--mult-from-spec", action="store_true",
                    help="没有转换比列时，从规格里的「*60粒/盒」这类写法提取包装倍数再除")
    ap.add_argument("--mult-column", default=None,
                    help="包装倍数写在单独一列时（如「包装规格」=20片/盒），填该列列名")
    args = ap.parse_args()

    mapping = {}
    for item in args.map:
        k, _, v = item.partition("=")
        mapping[k.strip()] = v.strip()

    existing = json.loads(SRC.read_text(encoding="utf-8"))
    keys = {(norm(r.get("generic_name") or r.get("name")), norm(r.get("spec"))) for r in existing}
    for f in OUT_DIR.glob("*.json"):
        if f.stem == args.key:
            continue
        for r in json.loads(f.read_text(encoding="utf-8")).get("items", []):
            keys.add((norm(r.get("generic_name") or r.get("name")), norm(r.get("spec"))))

    wb = load_sheet_rows(args.file, args.sheet)
    header_row, cols = wb["header"], wb["cols"]
    idx_name = pick(cols, "name", mapping)
    idx_spec = pick(cols, "spec", mapping)
    idx_mfr = pick(cols, "mfr", mapping)
    idx_unit = pick(cols, "unit", mapping)
    idx_form = pick(cols, "form", mapping)
    idx_price = pick(cols, "price", mapping)
    idx_code = pick(cols, "code", mapping)
    idx_div = cols.get(args.divide) if args.divide else None
    idx_mult = cols.get(args.mult_column) if args.mult_column else None
    if args.mult_column and idx_mult is None:
        raise SystemExit("找不到包装列：%s（可选列：%s）" % (args.mult_column, list(cols)))
    if args.divide and idx_div is None:
        raise SystemExit("找不到换算列：%s（可选列：%s）" % (args.divide, list(cols)))
    if None in (idx_name, idx_spec, idx_price):
        raise SystemExit("缺列：name=%s spec=%s price=%s" % (idx_name, idx_spec, idx_price))

    hits, sampled, seen, total, priced = [], [], set(), 0, 0
    for row in wb["ws"].iter_rows(min_row=header_row + 1, values_only=True):
        if not row or row[idx_name] in (None, ""):
            continue
        total += 1
        price = to_num(row[idx_price])
        if price is None:
            continue
        if idx_div is not None:
            div = to_num(row[idx_div])
            if not div or div <= 0:
                continue
            price = price / div
        priced += 1
        name = str(row[idx_name]).strip()
        spec = str(row[idx_spec] or "").strip()
        if args.mult_from_spec:
            price = price / pack_mult(spec)
        if idx_mult is not None:
            price = price / pack_mult(row[idx_mult])
        form = str(row[idx_form] or "").strip() if idx_form is not None else ""
        unit_cell = row[idx_unit] if idx_unit is not None else ""
        item = {
            "name": name,
            "generic_name": name,
            "spec": spec,
            "manufacturer": str(row[idx_mfr] or "").strip() if idx_mfr is not None else "",
            "province": args.province,
            "city": "",
            "channel": "公立医院",
            "price_type": args.price_type,
            "price": round(price, 4),
            "unit": unit_of(form, unit_cell),
            "dosage_form": form,
            "code": str(row[idx_code] or "").strip() if idx_code is not None else "",
            "source": args.source,
            "source_url": args.url,
            "captured_at": args.captured,
            "note": "最小制剂价格" if idx_unit is not None else "公布价",
        }
        if (norm(name), norm(spec)) in keys:
            hits.append(item)
        elif name not in seen and len(sampled) < args.sample:
            seen.add(name)
            sampled.append(item)

    items = hits + sampled
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / (args.key + ".json")
    payload = {
        "meta": {
            "province": args.province,
            "source": args.source,
            "source_url": args.url,
            "captured_at": args.captured,
            "price_type": args.price_type,
            "raw_rows": total,
            "priced_rows": priced,
            "imported": len(items),
            "comparable_hits": len(hits),
            "sampled": len(sampled),
        },
        "items": items,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print("wrote", out, len(items), "items; hits", len(hits), "sampled", len(sampled),
          "priced", priced, "/", total)


if __name__ == "__main__":
    main()
