"""省级药品限价/挂网价导入器

用法：
  python scripts/import_drug_caps.py <省名> <key> <url|文件url> --type 挂网价 [--kw 关键词] [--max 6] [--title 文件标题]
页面模式：抓页面找附件；文件模式：直接解析。
输出 data/drug_caps/<key>.json
"""
import json
import re
import sys
import urllib.parse
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT.parent / "dl" / "drug"
OUT = ROOT / "data" / "drug_caps"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
EXT = (".xlsx", ".xls", ".pdf", ".csv", ".zip")
NUM = re.compile(r"^\d+(?:\.\d+)?$")
NAME_COLS = ("药品名称", "药品通用名", "通用名", "注册名称", "产品名称", "品种名称", "药品")
SPEC_COLS = ("规格", "制剂规格", "药品规格")
PRICE_HINT = ("挂网价", "承诺价", "支付标准", "中选价", "挂网价格", "价格", "限价", "拟挂网")


def clean(c):
    return re.sub(r"\s+", " ", str(c if c is not None else "")).strip()


def find_attachments(url, kw=None):
    r = requests.get(url, headers=UA, timeout=45, verify=False)
    r.encoding = r.apparent_encoding or "utf-8"
    html = r.text
    out, seen = [], set()
    for m in re.finditer(r'href\s*=\s*["\']([^"\']+)["\']', html, re.I):
        href = m.group(1)
        low = href.lower()
        if not (low.endswith(EXT) or "downfile.jsp" in low or "download" in low):
            continue
        absu = urllib.parse.urljoin(r.url, href).replace("&amp;", "&")
        if absu in seen:
            continue
        seen.add(absu)
        text = clean(re.sub(r"<[^>]+>", " ", html[m.end():m.end() + 220]))[:70]
        if kw and kw not in text and kw not in urllib.parse.unquote(absu):
            continue
        if "废止" in text or "停用" in text:
            continue
        out.append((absu, text))
    return out, r.url


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    with requests.get(url, headers=UA, timeout=180, stream=True, verify=False) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(65536):
                f.write(chunk)
    return dest


def parse_rows(rows, want_type):
    head_i, cols = None, {}
    for i, row in enumerate(rows[:60]):
        cells = [clean(c) for c in row]
        j = "".join(cells)
        if any(c in j for c in NAME_COLS) and any(p in j for p in PRICE_HINT):
            head_i = i
            for k, c in enumerate(cells):
                if any(c == n or c.endswith(n) for n in NAME_COLS) and "name" not in cols and "生产企业" not in c and "企业" not in c:
                    cols["name"] = k
                elif any(c.startswith(n) for n in SPEC_COLS) and "spec" not in cols:
                    cols["spec"] = k
                elif any(h in c for h in PRICE_HINT) and "价格" and "price" not in cols:
                    if any(x in c for x in ("原", "现", "差", "来源")):
                        continue
                    cols["price"] = k
                elif ("生产企业" in c or "企业名称" in c or "申报企业" in c) and "mfr" not in cols:
                    cols["mfr"] = k
            if "price" in cols:
                cols["price_label"] = cells[cols["price"]]
            break
    if head_i is None or "name" not in cols or "price" not in cols:
        return []
    out = []
    for row in rows[head_i + 1:]:
        cells = [clean(c) for c in row]
        need = max(v for v in cols.values() if isinstance(v, int)) + 1
        if len(cells) < need:
            cells += [""] * (need - len(cells))
        name = cells[cols["name"]]
        if len(name) < 2 or name in ("药品名称", "合计", "小计"):
            continue
        pv = cells[cols["price"]].replace(",", "").replace("元", "").strip()
        pv = re.sub(r"[^\d.]", "", pv)
        if not pv or not NUM.match(pv):
            continue
        price = float(pv)
        if price <= 0:
            continue
        out.append({
            "name": name,
            "spec": cells[cols["spec"]] if "spec" in cols else "",
            "mfr": cells[cols["mfr"]] if "mfr" in cols else "",
            "price": price,
            "type": want_type,
            "col": cols.get("price_label", ""),
        })
    return out


def parse_file(path, want_type):
    low = path.name.lower()
    rows_all = []
    if low.endswith(".zip"):
        import shutil
        import zipfile
        out = path.with_suffix("")
        try:
            with zipfile.ZipFile(path) as z:
                if out.exists():
                    shutil.rmtree(out, ignore_errors=True)
                z.extractall(out)
        except Exception as e:
            print("   ZIP失败", path.name, repr(e)[:80])
            return []
        for f in sorted(out.rglob("*")):
            if f.is_file() and f.suffix.lower() in (".xlsx", ".xls", ".pdf", ".csv"):
                got = parse_file(f, want_type)
                print(f"     · {f.name[:40]:42s} rows={len(got):5d}", flush=True)
                rows_all += got
        return rows_all
    try:
        if low.endswith(".xlsx"):
            import openpyxl
            wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
            for ws in wb.worksheets:
                rows_all += parse_rows([[clean(c) for c in r] for r in ws.iter_rows(values_only=True)], want_type)
            wb.close()
        elif low.endswith(".xls"):
            import xlrd
            bk = xlrd.open_workbook(str(path))
            for sh in bk.sheets():
                rows_all += parse_rows([[clean(sh.cell_value(r, c)) for c in range(sh.ncols)] for r in range(sh.nrows)], want_type)
        elif low.endswith(".pdf"):
            import pdfplumber
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages[:400]:
                    try:
                        tables = page.extract_tables()
                    except Exception:
                        continue
                    for t in tables:
                        rows_all += parse_rows([[clean(c) for c in row] for row in t], want_type)
    except Exception as e:
        print("   ERR", path.name, repr(e)[:120])
    return rows_all


def main():
    province, key, url = sys.argv[1], sys.argv[2], sys.argv[3]
    want_type = "挂网价"
    kw, mx, title = None, 6, ""
    if "--type" in sys.argv:
        want_type = sys.argv[sys.argv.index("--type") + 1]
    if "--kw" in sys.argv:
        kw = sys.argv[sys.argv.index("--kw") + 1]
    if "--max" in sys.argv:
        mx = int(sys.argv[sys.argv.index("--max") + 1])
    if "--title" in sys.argv:
        title = sys.argv[sys.argv.index("--title") + 1]

    if re.search(r"\.(xlsx|xls|pdf|csv)$", urllib.parse.unquote(url).lower()) or "downfile.jsp" in url:
        atts, final = [(url, title or url.split("/")[-1][:50])], url
    else:
        atts, final = find_attachments(url, kw)
    print(f"{province}: {len(atts)} 个候选附件 <- {final}")
    entries, used = [], []
    for idx, (u, text) in enumerate(atts[:mx]):
        nm = urllib.parse.unquote(u.split("filename=")[-1].split("/")[-1]) or "f.pdf"
        nm = re.sub(r"[^\w\u4e00-\u9fa5.]+", "_", nm)[-70:]
        if not nm.lower().endswith(EXT):
            nm += (Path(urllib.parse.urlparse(u).path).suffix or ".pdf")
        nm = f"{idx:02d}_{nm}"
        try:
            p = download(u, DL / key / nm)
        except Exception as e:
            print("   DL失败", nm, repr(e)[:90])
            continue
        rows = parse_file(p, want_type)
        print(f"   {nm[:44]:46s} rows={len(rows):5d}", flush=True)
        if rows:
            for r in rows:
                r["src"] = nm
            entries += rows
            used.append({"file": nm, "url": u, "rows": len(rows)})

    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{key}.json"
    if "--merge" in sys.argv and target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        seen = {(e["name"], e["spec"], e["price"]) for e in entries}
        for e in old.get("entries") or []:
            if (e["name"], e["spec"], e["price"]) not in seen:
                entries.append(e)
        used = (old.get("meta", {}).get("files") or []) + used
    payload = {"meta": {"province": province, "key": key, "type": want_type, "url": final,
                        "title": title, "files": used, "count": len(entries)},
               "entries": entries}
    (OUT / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"== {province}: {len(entries)} 条 {want_type} -> {key}.json")

if __name__ == "__main__":
    main()
