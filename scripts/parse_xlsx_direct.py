"""直接从 xlsx 链接解析（一个文件可含多 sheet），用法: parse_xlsx_direct.py <省名> <key> <url> [<url2> ...]"""
import io, json, re, sys
from pathlib import Path
import requests, urllib3
from openpyxl import load_workbook

urllib3.disable_warnings()
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "medical_services"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

prov, key, urls = sys.argv[1], sys.argv[2], sys.argv[3:]
items, seen = [], set()
for u in urls:
    raw = requests.get(u, headers=H, timeout=300, verify=False).content
    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        head_i = ci = ni = ui = pi = None
        for i, r in enumerate(rows[:15]):
            cells = [re.sub(r"\s+", "", str(c)) if c is not None else "" for c in r]
            joined = "|".join(cells)
            if "项目名称" in joined or ("名称" in joined and ("编码" in joined or "代码" in joined)):
                head_i = i
                for j, c in enumerate(cells):
                    if ci is None and ("项目编码" in c or c == "编码" or "项目代码" in c):
                        ci = j
                    elif ni is None and c.endswith("项目名称"):
                        ni = j
                    elif ui is None and ("计价单位" in c or c == "单位"):
                        ui = j
                    elif pi is None and "价格" in c and "构成" not in c:
                        pi = j
                if ni is not None and pi is not None:
                    break
        if head_i is None or ni is None or pi is None:
            print("  跳过 sheet", ws.title)
            continue
        got = 0
        for r in rows[head_i + 1:]:
            cells = list(r)

            def g(k):
                return "" if k is None or k >= len(cells) or cells[k] is None else str(cells[k]).strip()

            nm = re.sub(r"\s+", "", g(ni))
            if len(nm) < 2:
                continue
            m = re.search(r"\d+(?:\.\d+)?", g(pi).replace(",", ""))
            if not m:
                continue
            code = re.sub(r"[^0-9A-Za-z]", "", g(ci))[:20]
            k = code or nm
            if k in seen:
                continue
            seen.add(k)
            items.append({"code": code, "name": nm, "unit": re.sub(r"\s+", "", g(ui))[:10],
                          "price": float(m.group(0)), "note": "", "category": ws.title[:20]})
            got += 1
        print("  ", ws.title, "+", got)

priced = sum(1 for i in items if i.get("price") is not None)
meta = {"province": prov, "key": key, "source": f"{prov} 医疗服务价格项目汇总表（官方附件）",
        "url": urls[0], "count": len(items), "priced": priced}
(OUT / f"{key}.json").write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False), encoding="utf-8")
print(f"== {prov}: {len(items)} 项 / {priced} 有价")
