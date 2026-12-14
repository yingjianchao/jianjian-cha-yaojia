"""湖北：从省卫健委镜像页抓全部 xlsx，逐表找“项目编码/名称/计价单位/最高限价”"""
import io, json, re, sys
from pathlib import Path
import requests, urllib3
from openpyxl import load_workbook

urllib3.disable_warnings()
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "medical_services" / "hubei.json"
PAGE = sys.argv[1] if len(sys.argv) > 1 else "http://wjw.hubei.gov.cn/zfxxgk/fdzdgknr/czzj/xzsysf/202512/t20251231_5845805.shtml"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
     "Accept-Language": "zh-CN,zh;q=0.9"}

base = PAGE.rsplit("/", 1)[0] + "/"
html = requests.get(PAGE, headers=H, timeout=30, verify=False).content.decode("utf-8", "ignore")
files = re.findall(r'href="\./([^"]+\.(?:xlsx|xls))"', html, re.I)
print("xlsx", len(files))

items, seen = [], set()
for name in files:
    url = base + name
    try:
        raw = requests.get(url, headers=H, timeout=60, verify=False).content
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as e:
        print("skip", name, type(e).__name__)
        continue
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        # 找表头行
        head_i = ci = ni = ui = pi = gi = None
        for i, r in enumerate(rows[:12]):
            cells = [re.sub(r"\s+", "", str(c)) if c is not None else "" for c in r]
            joined = "|".join(cells)
            if ("名称" in joined) and ("编码" in joined or "代码" in joined):
                head_i = i
                for j, c in enumerate(cells):
                    if ("编码" in c or "代码" in c) and ci is None and "医保" not in c:
                        ci = j
                    elif c.endswith("名称") or "项目名称" in c:
                        ni = j
                    elif "计价单位" in c or c == "单位":
                        ui = j
                    elif ("价格" in c or "限价" in c or "标准" in c) and "构成" not in c and "说明" not in c:
                        pi = j
                break
        if head_i is None or ni is None or pi is None:
            continue
        for r in rows[head_i + 1:]:
            cells = list(r)

            def g(k):
                return "" if k is None or k >= len(cells) or cells[k] is None else str(cells[k]).strip()

            nm = re.sub(r"\s+", "", g(ni))
            if not nm or len(nm) < 2:
                continue
            pr = g(pi).replace(",", "")
            m = re.search(r"\d+(?:\.\d+)?", pr)
            if not m:
                continue
            price = float(m.group(0))
            code = re.sub(r"[^0-9A-Za-z]", "", g(ci))[:20]
            if code in seen:
                continue
            seen.add(code or nm)
            items.append({"code": code, "name": nm, "unit": re.sub(r"\s+", "", g(ui))[:10],
                          "price": price, "note": "", "category": ws.title[:20]})
        print(name, ws.title, "->", len(items))

meta = {"province": "湖北", "key": "hubei", "source": "湖北省医疗保障局/省卫健委 综合诊查类等5类医疗服务项目整合与价格调整通知（附件）",
        "url": PAGE, "count": len(items), "priced": len(items), "note": "取全省最高指导价"}
OUT.write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False), encoding="utf-8")
print("total", len(items))
