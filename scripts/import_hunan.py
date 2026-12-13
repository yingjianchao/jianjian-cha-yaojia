# -*- coding: utf-8 -*-
"""把湖南省医保局「药品价格信息公布表」xlsx 转成站点可用的省级数据。

数据来源：湖南省医疗保障局《湖南省2026年三季度药品挂网和不同销售渠道价差情况》
附件1（https://ybj.hunan.gov.cn/ybj/first113541/firstF/info1/202611/t20261120_34107436.html）

用法：
    python scripts/import_hunan.py <xlsx 路径>

输出：data/provinces/hunan.json
    { meta: {...}, items: [ 与 data/prices.json 同构的记录 ] }

抽样规则（原始 122,323 行不会全部入库，避免首屏/仓库体积失控）：
1. 只取「最小制剂价格」有值的行（价格保密或议价未定价的行价格为 * / 备案采购，跳过）。
2. 保留全部能与已有省份构成可比篮子（通用名+规格+单位一致）的行。
3. 再按品种去重补足若干个常见品种样本，使总条数与最大省份（湖北 2804 条）同量级，
   保证模型里「集采覆盖」口径不被单省样本量放大。
"""
import json
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "prices.json"
OUT = ROOT / "data" / "provinces" / "hunan.json"

SOURCE = "湖南省医疗保障局·2026年三季度药品挂网价格公布表"
SOURCE_URL = "https://ybj.hunan.gov.cn/ybj/first113541/firstF/info1/202611/t20261120_34107436.html"
CAPTURED = "2026-11-20"
SAMPLE_TARGET = 2800          # 与最大已采集省份（湖北）同量级
UNIT_BY_FORM = [
    ("注射", "支"), ("输液", "瓶"), ("滴眼", "支"), ("滴鼻", "支"), ("喷雾", "瓶"),
    ("片", "片"), ("胶囊", "粒"), ("丸", "丸"), ("颗粒", "袋"), ("散", "袋"), ("粉", "袋"),
    ("口服液", "支"), ("合剂", "瓶"), ("糖浆", "瓶"), ("凝胶", "支"), ("软膏", "支"),
    ("乳膏", "支"), ("贴", "贴"), ("栓", "枚"), ("气雾", "瓶"), ("吸入", "支"),
]


def norm(s):
    s = "" if s is None else str(s).strip()
    s = s.translate(str.maketrans("：（）［］，、；／×＊　", ":()[].,;/x* "))
    s = re.sub(r"\s+", "", s.lower())
    return s.replace("毫克", "mg").replace("毫升", "ml").replace("克", "g")


def unit_of(form, pack):
    for k, v in UNIT_BY_FORM:
        if k in form:
            return v
    p = str(pack or "")
    tail = re.sub(r"[0-9]+", "", p.split("×")[-1]).strip()
    tail = tail.split("/")[0].strip()
    return tail if len(tail) <= 2 else ""


def main(xlsx_path):
    rows = json.loads(SRC.read_text(encoding="utf-8"))
    if isinstance(rows, dict):
        rows = rows.get("items") or []
    existing = {(norm(r.get("generic_name") or r.get("name")), norm(r.get("spec")))
                for r in rows}

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]

    picked, basket_hits = [], []
    seen_names = set()
    total = priced = 0
    for r in ws.iter_rows(min_row=5, values_only=True):
        if not r or r[0] is None:
            continue
        total += 1
        try:
            price = float(str(r[18]).strip())          # 最小制剂价格（每支/片/粒）
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        priced += 1
        name = str(r[1]).strip()
        spec = str(r[7]).strip().replace("：", ":")
        form = str(r[6] or "").strip()
        unit = unit_of(form, r[8])
        item = {
            "name": name,
            "generic_name": name,
            "spec": spec,
            "manufacturer": str(r[9] or "").strip(),
            "province": "湖南",
            "city": "",
            "channel": "公立医院",
            "price_type": "医保平台挂网价",
            "price": round(price, 4),
            "unit": unit,
            "code": str(r[3] or "").strip(),
            "dosage_form": form,
            "quality_level": str(r[11] or "").strip(),
            "source": SOURCE,
            "source_url": SOURCE_URL,
            "captured_at": CAPTURED,
            "note": "最小制剂价格（医保平台挂网价折算）；集采中选" if str(r[13] or "").strip() == "是" else "最小制剂价格（医保平台挂网价折算）",
        }
        if (norm(name), norm(spec)) in existing:
            basket_hits.append(item)
        elif name not in seen_names and len(picked) < SAMPLE_TARGET:
            seen_names.add(name)
            picked.append(item)

    items = basket_hits + picked
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "province": "湖南",
            "source": SOURCE,
            "source_url": SOURCE_URL,
            "captured_at": CAPTURED,
            "raw_rows": total,
            "priced_rows": priced,
            "imported": len(items),
            "comparable_hits": len(basket_hits),
            "sampled": len(picked),
            "note": "原始表 122,323 条挂网记录；入库为可比篮子全部行 + 按品种抽样，非全量",
        },
        "items": items,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print("wrote", OUT, len(items), "items; basket_hits", len(basket_hits), "sampled", len(picked),
          "priced_rows", priced, "raw_rows", total)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "hn.xlsx")

