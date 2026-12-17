# -*- coding: utf-8 -*-
"""省级药品价格采集器（通用）

用法：
  python scripts/harvest_prov.py <省名> <key> <url> --type 挂网价 [--kw 关键词] [--max 6] [--merge]

页面模式：抓页面里的附件（xlsx/xls/csv/pdf）与 HTML 表格，逐个解析。
文件模式：url 直接是 xlsx/xls/csv/pdf。
结果合并写入 data/drug_caps/<key>.json
"""
import io
import json
import re
import ssl
import sys
import urllib.parse
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings()

# 有些省级站点仍用旧版 TLS 重新协商，默认被 Python 拒绝，这里放开
try:
    import urllib3.util.ssl_ as _u3ssl

    _orig_u3 = _u3ssl.create_urllib3_context

    def _u3ctx(*a, **k):
        c = _orig_u3(*a, **k)
        try:
            c.options |= 0x4  # OP_LEGACY_SERVER_CONNECT
        except Exception:
            pass
        return c

    _u3ssl.create_urllib3_context = _u3ctx
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT.parent / "dl" / "drug"
OUT = ROOT / "data" / "drug_caps"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
EXT = (".xlsx", ".xls", ".csv", ".pdf", ".zip")

NAME_KEYS = ("药品通用名", "通用名", "药品名称", "产品名称", "品种名称", "注册名称", "药品名", "名称")
SPEC_KEYS = ("药品规格", "制剂规格", "规格型号", "规格")
# 价格列优先级：包装价（整盒）> 挂网价 > 申报价 > 中选价 > 支付标准 > 制剂价（单价，需乘数量）
PRICE_PRIORITY = (
    ("包装价", 100), ("包装价格", 100),
    ("挂网价", 90), ("挂网价格", 90), ("拟挂网价", 88),
    ("申报价", 80), ("申报价格", 80),
    ("中选价", 70), ("中选价格", 70),
    ("医保支付标准", 60), ("支付标准", 60),
    ("最高销售限价", 55), ("挂网限价", 55), ("最高限价", 50),
    ("调整后价格", 45), ("联动后价格", 45),
    ("制剂价", 30), ("价格（元）", 20), ("价格(元)", 20), ("价格", 10),
)
BAD_PRICE = ("原", "现", "差", "降幅", "降", "幅度", "来源", "比例", "系数", "省份", "备注")
QTY_KEYS = ("最小包装数量", "包装数量", "转换系数", "包装比")


def clean(c):
    return re.sub(r"[ \t\r\n\u00a0\u3000]+", " ", str(c if c is not None else "")).strip()


def norm_num(s):
    s = str(s).replace(",", "").replace("，", "").replace("元", "").strip()
    s = s.replace("￥", "").replace("¥", "")
    if not s or "%" in s:
        return None
    m = re.fullmatch(r"\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def header_map(cells):
    cols = {}
    for i, c in enumerate(cells):
        if not c:
            continue
        cs = clean(c)
        if "name" not in cols and any(k == cs or k in cs for k in NAME_KEYS) \
                and not any(x in cs for x in ("企业", "厂家", "编码", "剂型", "备注", "商品名")):
            cols["name"] = i
            continue
        if "spec" not in cols and any(cs.startswith(k) or cs == k for k in SPEC_KEYS) \
                and not any(x in cs for x in ("包装", "材质")):
            cols["spec"] = i
            continue
        if any(k in cs for k in QTY_KEYS) and "qty" not in cols:
            cols["qty"] = i
            continue
        if any(b in cs for b in BAD_PRICE):
            continue
        for key, pri in PRICE_PRIORITY:
            if key in cs:
                if "price" not in cols or pri > cols.get("pri", 0):
                    cols["price"] = i
                    cols["pri"] = pri
                    cols["plabel"] = cs
                break
    return cols


def rows_to_entries(rows, want_type, need_price=True):
    head_i, cols = None, None
    for i, row in enumerate(rows[:40]):
        cells = [clean(c) for c in row]
        joined = "".join(cells)
        if not joined:
            continue
        cm = header_map(cells)
        if "name" in cm and ("price" in cm or not need_price):
            head_i, cols = i, cm
            break
    if head_i is None or "name" not in cols or (need_price and "price" not in cols):
        return []
    out = []
    mx = max(v for v in cols.values() if isinstance(v, int))
    for row in rows[head_i + 1:]:
        cells = [clean(c) for c in row]
        if len(cells) <= mx:
            cells += [""] * (mx + 1 - len(cells))
        name = re.sub(r"\s+", "", cells[cols["name"]])
        if len(name) < 2 or len(name) > 60:
            continue
        if any(name.startswith(x) for x in ("合计", "小计", "序号", "备注", "说明", "总  计")):
            continue
        if not re.search(r"[\u4e00-\u9fa5]", name):
            continue
        price = norm_num(cells[cols["price"]]) if need_price else None
        if need_price and price is not None and "制剂价" in str(cols.get("plabel", "")) and "qty" in cols:
            q = norm_num(cells[cols["qty"]])
            if q and q >= 1:
                price = round(price * q, 4)
        if need_price and (price is None or price <= 0 or price > 5_000_000):
            continue
        out.append({"name": name,
                    "spec": cells[cols["spec"]] if "spec" in cols else "",
                    "price": price,
                    "type": want_type,
                    "col": cols.get("plabel", "")})
    return out


def parse_xlsx(data, want_type):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    rows = []
    for ws in wb.worksheets:
        rows += rows_to_entries([[clean(c) for c in r] for r in ws.iter_rows(values_only=True)], want_type)
    wb.close()
    return rows


def parse_xls(data, want_type):
    import xlrd
    bk = xlrd.open_workbook(file_contents=data)
    rows = []
    for sh in bk.sheets():
        rows += rows_to_entries([[clean(sh.cell_value(r, c)) for c in range(sh.ncols)]
                                 for r in range(sh.nrows)], want_type)
    return rows


def parse_csv(data, want_type):
    import csv
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            txt = data.decode(enc)
            break
        except Exception:
            continue
    else:
        return []
    return rows_to_entries([r for r in csv.reader(io.StringIO(txt))], want_type)


def parse_pdf(data, want_type, maxpage=800):
    import pdfplumber
    rows = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages[:maxpage]:
            try:
                tables = page.extract_tables()
            except Exception:
                continue
            for t in tables:
                rows += rows_to_entries([[clean(c) for c in row] for row in t], want_type)
    return rows


def parse_archive(data, name_hint, want_type):
    """zip/rar 里套表格的情况，用 7z 解出来再解析。"""
    import subprocess
    import tempfile
    import zipfile

    tmp = Path(tempfile.mkdtemp(prefix="arc_"))
    blob = tmp / "a.bin"
    blob.write_bytes(data)
    ok = False
    if data[:2] == b"PK":
        try:
            with zipfile.ZipFile(blob) as z:
                z.extractall(tmp / "x")
            ok = True
        except Exception:
            ok = False
    if not ok:
        seven = Path(r"C:\Program Files\7-Zip\7z.exe")
        if seven.exists():
            subprocess.run([str(seven), "x", "-y", f"-o{tmp / 'x'}", str(blob)],
                           capture_output=True, timeout=180)
            ok = (tmp / "x").exists()
    rows = []
    if ok:
        for f in sorted((tmp / "x").rglob("*")):
            if f.is_file() and f.suffix.lower() in (".xlsx", ".xls", ".csv"):
                rows += parse_any(f.read_bytes(), f.name, want_type)
                print(f"     ↳ {f.name[:36]:38s} rows={len(rows)}")
    return rows


def parse_any(data, name_hint, want_type):
    low = (name_hint or "").lower()
    head = data[:8]
    if head[:2] == b"PK" and low.endswith((".xlsx", ".zip", "")) and not low.endswith(".xlsx"):
        got = parse_archive(data, name_hint, want_type)
        if got:
            return got
    if head[:4] == b"Rar!":
        return parse_archive(data, name_hint, want_type)
    try:
        if low.endswith(".xlsx") or (not low.endswith((".xls", ".pdf", ".csv")) and head[:2] == b"PK"):
            return parse_xlsx(data, want_type)
        if low.endswith(".xls") or head[:4] == b"\xd0\xcf\x11\xe0":
            return parse_xls(data, want_type)
        if low.endswith(".csv"):
            return parse_csv(data, want_type)
        if low.endswith(".pdf") or head[:4] == b"%PDF":
            return parse_pdf(data, want_type)
    except Exception as e:
        print("   ERR", (name_hint or "")[:40], repr(e)[:100])
    return []


def html_tables(html):
    out = []
    for tm in re.finditer(r"<table[\s\S]*?</table>", html, re.I):
        rows = []
        for rm in re.finditer(r"<tr[\s\S]*?</tr>", tm.group(0), re.I):
            cells = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<t[dh][^>]*>([\s\S]*?)</t[dh]>", rm.group(0), re.I)]
            cells = [clean(urllib.parse.unquote(c)) for c in cells]
            if cells:
                rows.append(cells)
        if len(rows) >= 3:
            out.append(rows)
    return out


def find_attachments(html, base_url, kw=None):
    """抓页面里真正的下载链接（href/src/data-* + JS 里的绝对 URL），不做正文文字匹配。"""
    out, seen = [], set()
    cands = []
    for m in re.finditer(r"""(?:href|src|data-url|data-href|data-file)\s*=\s*["']([^"']+)["']""",
                         html, re.I):
        cands.append(m.group(1))
    for m in re.finditer(r"""(?:https?:)?//[^\s"'<>()\\]+?\.(?:xlsx|xls|csv|pdf|zip|rar)""", html, re.I):
        cands.append(m.group(0))
    for raw in cands:
        raw = raw.replace("&amp;", "&").strip()
        low = urllib.parse.unquote(raw).lower()
        if not raw or raw.startswith(("data:", "javascript:", "#", "mailto:")):
            continue
        if not (low.endswith((".xlsx", ".xls", ".csv", ".pdf", ".zip", ".rar"))
                or "downfile" in low or "/download" in low or "download.jsp" in low
                or "cmd=download" in low or "sso4web" in low or "filedown" in low or "attach" in low):
            continue
        absu = urllib.parse.urljoin(base_url, raw)
        if absu in seen or absu.rstrip("/") == base_url.rstrip("/"):
            continue
        seen.add(absu)
        pos = html.find(raw[:40])
        ctx = ""
        if pos > 0:
            ctx = clean(urllib.parse.unquote(re.sub(r"<[^>]+>", " ", html[max(0, pos - 250):pos + 80])))[-70:]
        if kw and kw not in ctx and kw not in urllib.parse.unquote(absu):
            continue
        if "废止" in ctx or "停用" in ctx:
            continue
        out.append((absu, ctx))
    return out


def main():
    province, key, url = sys.argv[1], sys.argv[2], sys.argv[3]
    want_type, kw, mx, merge = "挂网价", None, 6, False
    if "--type" in sys.argv:
        want_type = sys.argv[sys.argv.index("--type") + 1]
    if "--kw" in sys.argv:
        kw = sys.argv[sys.argv.index("--kw") + 1]
    if "--max" in sys.argv:
        mx = int(sys.argv[sys.argv.index("--max") + 1])
    if "--merge" in sys.argv:
        merge = True

    entries, used = [], []
    is_file = bool(re.search(r"\.(xlsx|xls|pdf|csv)(?:$|\?)", urllib.parse.unquote(url).lower()))
    if "--file" in sys.argv:
        is_file = True
    print(f"{province}: 目标 {url}")
    if is_file:
        cands = [(url, url.split("/")[-1][:40])]
    else:
        r = requests.get(url, headers=UA, timeout=60, verify=False)
        r.encoding = r.apparent_encoding or "utf-8"
        html = r.text
        cands = find_attachments(html, r.url, kw)[:mx]
        # 页面自带表格
        for ti, trows in enumerate(html_tables(html)):
            got = rows_to_entries(trows, want_type)
            if got:
                print(f"   [HTML表{ti}] rows={len(got)}")
                entries += got
                used.append({"file": f"{url}#table{ti}", "url": url, "rows": len(got)})
        print(f"   附件候选 {len(cands)} 个")

    for idx, (u, ctx) in enumerate(cands):
        nm = urllib.parse.unquote(u.split("filename=")[-1].split("/")[-1]) or "f.pdf"
        nm = re.sub(r"[^\w\u4e00-\u9fa5.]+", "_", nm)[-70:] or "f.pdf"
        dest = DL / key / f"{idx:02d}_{nm}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            if not (dest.exists() and dest.stat().st_size > 1000):
                with requests.get(u, headers=UA, timeout=180, stream=True, verify=False) as rr:
                    rr.raise_for_status()
                    dest.write_bytes(rr.content)
            data = dest.read_bytes()
        except Exception as e:
            print("   DL失败", nm[:30], repr(e)[:80])
            continue
        hint = urllib.parse.unquote(u).split("?")[0]
        got = parse_any(data, hint if re.search(r"\.(xlsx|xls|pdf|csv)$", hint.lower()) else nm, want_type)
        print(f"   {nm[:40]:42s} {len(data)//1024:6d}KB rows={len(got):6d} | {ctx[:36]}")
        if got:
            for g in got:
                g["src"] = f"{nm} {ctx[:40]}".strip()
                g["src_url"] = u
            entries += got
            used.append({"file": nm, "url": u, "rows": len(got)})

    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{key}.json"
    if merge and target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        seen = {(e["name"], e.get("spec", ""), e["price"], e.get("type")) for e in entries}
        for e in old.get("entries") or []:
            if (e["name"], e.get("spec", ""), e["price"], e.get("type")) not in seen:
                entries.append(e)
        used = (old.get("meta", {}).get("files") or []) + used
    payload = {"meta": {"province": province, "key": key, "type": want_type,
                        "url": url, "files": used, "count": len(entries)},
               "entries": entries}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"== {province}: {len(entries)} 条 {want_type} -> {key}.json")


if __name__ == "__main__":
    main()
