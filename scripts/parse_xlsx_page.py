"""通用：抓一个通知页里的全部 xlsx/xls，自动找“编码/名称/计价单位/限价”表头并抽取

用法: parse_xlsx_page.py <省名> <key> <URL> [--merge]
"""
import io, json, re, sys
from pathlib import Path
import requests, urllib3
from openpyxl import load_workbook

urllib3.disable_warnings()
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "medical_services"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
     "Accept-Language": "zh-CN,zh;q=0.9"}

prov, key, page = sys.argv[1], sys.argv[2], sys.argv[3]
merge = "--merge" in sys.argv

base = page.rsplit("/", 1)[0] + "/"
html = requests.get(page, headers=H, timeout=30, verify=False).content.decode("utf-8", "ignore")
files = re.findall(r'href="\.?/?([^"]+\.(?:xlsx|xls))"', html, re.I)
files = [f for f in dict.fromkeys(files)]
print(f"{prov}: {len(files)} 个 xlsx")

out = SRC / f"{key}.json"
items, seen = [], set()
if merge and out.exists():
    old = json.loads(out.read_text(encoding="utf-8")).get("items") or []
    items = old
    seen = {(i.get("code") or i.get("name")) for i in old}
    print("已有", len(items))

for name in files:
    url = name if name.startswith("http") else base + name.lstrip("./")
    try:
        raw = requests.get(url, headers=H, timeout=90, verify=False).content
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as e:
        print("  skip", name, type(e).__name__)
        continue
    got = 0
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        head_i = ci = ni = ui = pi = None
        for i, r in enumerate(rows[:12]):
            cells = [re.sub(r"\s+", "", str(c)) if c is not None else "" for c in r]
            joined = "|".join(cells)
            if "名称" in joined and ("编码" in joined or "代码" in joined):
                head_i = i
                for j, c in enumerate(cells):
                    if ci is None and ("编码" in c or "代码" in c) and "医保" not in c:
                        ci = j
                    elif ni is None and c.endswith("名称"):
                        ni = j
                    elif ui is None and ("计价单位" in c or c == "单位"):
                        ui = j
                    elif pi is None and ("价格" in c or "限价" in c or "基准价" in c) and "构成" not in c:
                        pi = j
                break
        if head_i is None or ni is None or pi is None:
            continue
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
    print(f"  {name} -> +{got}")

priced = sum(1 for i in items if i.get("price") is not None)
meta = {"province": prov, "key": key, "source": f"{prov}医疗保障局/政府门户网站 医疗服务价格项目通知（附件）",
        "url": page, "count": len(items), "priced": priced}
out.write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False), encoding="utf-8")
print(f"== {prov}: {len(items)} 项 / {priced} 有价 -> {out.name}")
