"""省级医疗服务价格批量导入器（通用）

用法：
    python scripts/import_medical_prov.py <省名> <拼音key> <页面URL|文件URL> [--kw 关键词] [--max 12] [--cat 类别]

流程：抓页面 → 找附件（xlsx/xls/pdf/doc，标题含“价格项目/价格表/价格”）→ 下载 → 解析
     → data/medical_services/<key>.json
"""
import json
import re
import sys
from pathlib import Path
import urllib.parse

import requests

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT.parent / "dl" / "med"
OUT = ROOT / "data" / "medical_services"

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
EXT = (".xlsx", ".xls", ".pdf", ".csv", ".doc", ".docx")
CODE = re.compile(r"^\d{9,15}$")
NUM = re.compile(r"^-?\d+(?:\.\d+)?$")
UNITS = {"次", "日", "小时", "项", "部位", "每个", "每侧", "每牙", "每牙位", "每人", "每人次",
         "每疗程", "每支", "每例", "每张", "每片", "每孔", "每区", "每野", "每10分钟",
         "每分钟", "每日", "每24小时", "每夜", "每瓶", "每袋", "每只", "每套", "每件",
         "人次", "天", "周", "月", "每根", "每管", "每管·日", "每点", "每个部位", "每侧次",
         "每次", "每床位日", "每牙·次", "每功能单位", "每基因", "每靶点", "每毫升", "每支·次",
         "胎·次", "每侧·次", "每床日", "每病区", "每例次", "每疗程·次", "每小时"}
PDF_CFG = {"vertical_strategy": "text", "horizontal_strategy": "text",
           "text_tolerance": 3, "intersection_tolerance": 5}


def clean(c):
    if c is None:
        return ""
    return re.sub(r"\s+", " ", str(c)).strip()


def find_attachments(url, kw=None):
    r = requests.get(url, headers=UA, timeout=45, verify=False)
    r.encoding = r.apparent_encoding or "utf-8"
    html = r.text
    out, seen = [], set()
    for m in re.finditer(r'href\s*=\s*["\']([^"\']+)["\']', html, re.I):
        href = m.group(1)
        low = href.lower()
        if not (low.endswith(EXT) or "download" in low or "filename=" in low):
            continue
        absu = urllib.parse.urljoin(r.url, href)
        if absu in seen:
            continue
        seen.add(absu)
        tail = html[m.end():m.end() + 300]
        text = clean(re.sub(r"<[^>]+>", " ", tail))[:80]
        if kw and kw not in text and kw not in absu:
            continue
        if "废止" in text or "停用" in text or "取消" in text or "删除" in text:
            continue
        out.append((absu, text))

    fl = re.search(r"fLinks\s*=\s*'([^']+)'", html)
    fn = re.search(r"fNames\s*=\s*'([^']+)'", html)
    if fl:
        urls = [u.strip() for u in fl.group(1).split(",") if u.strip()]
        names = [n.strip() for n in fn.group(1).split(",")] if fn else []
        for i, u in enumerate(urls):
            absu = urllib.parse.urljoin(r.url, u)
            if absu in seen:
                continue
            seen.add(absu)
            out.append((absu, names[i] if i < len(names) else absu.split("/")[-1]))

    for m in re.finditer(r"https?://[^\"'\s,;>]+\.(?:pdf|xlsx|xls|csv)", html, re.I):
        absu = m.group(0)
        if absu in seen:
            continue
        seen.add(absu)
        tail = html[m.end():m.end() + 160]
        out.append((absu, clean(re.sub(r"<[^>]+>", " ", tail))[:60]))
    return out, r.url


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 2000:
        return dest
    with requests.get(url, headers=UA, timeout=180, stream=True, verify=False) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(65536):
                f.write(chunk)
    return dest


def parse_sheet(rows, category):
    head_i, cols = None, {}
    for i, row in enumerate(rows[:60]):
        cells = [clean(c) for c in row]
        joined = "".join(cells)
        if ("项目编码" in joined or "项目代码" in joined or "国家编码" in joined) and "项目名称" in joined:
            head_i = i
            for j, c in enumerate(cells):
                if c in ("项目编码", "项目代码", "国家项目编码", "医疗服务项目编码", "编码",
                         "国家编码", "国家医保编码", "国码", "医疗服务项目代码", "国家结算编码") and "code" not in cols:
                    cols["code"] = j
                elif c in ("项目名称", "国家医疗服务项目名称", "医疗服务项目名称") and "name" not in cols:
                    cols["name"] = j
                elif ("价格" in c or "限价" in c or "收费标准" in c) and "构成" not in c:
                    score = 3 if ("限价" in c or "元" in c or "收费" in c) else (1 if "价格" in c else 0)
                    if cols.get("_pscore", -1) < score:
                        cols["price"], cols["_pscore"] = j, score
                elif c in ("三级", "二级", "一级", "一类价", "二类价", "三类价", "三甲", "三级甲等", "省定", "省级价格") \
                        and cols.get("_pscore", -1) < 2:
                    cols["price"], cols["_pscore"] = j, 2
                elif c in ("计价单位", "单位", "计量单位") and "unit" not in cols:
                    cols["unit"] = j
                elif ("计价说明" in c or c == "说明") and "note" not in cols:
                    cols["note"] = j
            break
    if head_i is None or "code" not in cols or "price" not in cols:
        return []
    out = []
    for row in rows[head_i + 1:]:
        cells = [clean(c) for c in row]
        need = max(cols.values()) + 1
        if len(cells) < need:
            cells += [""] * (need - len(cells))
        code = re.sub(r"\D", "", cells[cols["code"]])
        if not (9 <= len(code) <= 15):
            continue
        pv = cells[cols["price"]].replace(",", "").replace("元", "").replace("—", "").replace("－", "").strip()
        pv = re.sub(r"[^\d.]", "", pv)
        price = float(pv) if pv and NUM.match(pv) else None
        out.append({
            "code": code,
            "name": cells[cols["name"]],
            "unit": cells[cols["unit"]] if "unit" in cols else "",
            "price": price,
            "note": cells[cols["note"]] if "note" in cols else "",
            "category": category,
        })
    return out


def parse_xlsx(path, category):
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    allrows = []
    for ws in wb.worksheets:
        rows = [[clean(c) for c in r] for r in ws.iter_rows(values_only=True)]
        allrows += parse_sheet(rows, category)
    wb.close()
    return allrows


def parse_xls(path, category):
    import xlrd
    bk = xlrd.open_workbook(str(path))
    allrows = []
    for sh in bk.sheets():
        rows = [[clean(sh.cell_value(r, c)) for c in range(sh.ncols)] for r in range(sh.nrows)]
        allrows += parse_sheet(rows, category)
    return allrows


def rows_from_table(t):
    out = []
    for row in t:
        cells = [clean(c) for c in row]
        ci = next((i for i, c in enumerate(cells) if CODE.match(c)), None)
        if ci is None:
            continue
        rest = cells[ci + 1:]
        name = next((c for c in rest if c and not NUM.match(c) and c not in UNITS
                     and not c.startswith("（") and len(c) > 1), "")
        unit = next((c for c in rest if c in UNITS), "")
        price = None
        if unit and unit in rest:
            after = rest[rest.index(unit) + 1:]
            price = next((float(c) for c in after if NUM.match(c)), None)
        if price is None:
            nums = [float(c) for c in rest if NUM.match(c)]
            if nums:
                price = nums[0]
        out.append({"code": cells[ci], "name": name, "unit": unit, "price": price,
                    "note": next((c for c in rest if c and not NUM.match(c) and c not in UNITS
                                  and c != name), "")})
    return out


def parse_pdf(path, category):
    import pdfplumber
    found = {}
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            for cfg in (None, PDF_CFG):
                try:
                    tables = page.extract_tables() if cfg is None else page.extract_tables(cfg)
                except Exception:
                    continue
                for t in tables:
                    for r in rows_from_table(t):
                        cur = found.get(r["code"])
                        if cur is None or (cur.get("price") is None and r.get("price") is not None):
                            r["category"] = category
                            found[r["code"]] = r
    return list(found.values())


def parse_doc(path, category):
    import subprocess
    txt = path.with_suffix(".txt")
    if not txt.exists() or txt.stat().st_size < 500:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(Path(__file__).with_name("doc2txt.ps1")),
                        "-In", str(path), "-Out", str(txt)], check=False, timeout=300)
    if not txt.exists():
        return []
    raw = None
    for enc in ("utf-16", "gbk", "utf-8"):
        try:
            raw = txt.read_text(encoding=enc)
            if raw and "\ufffd" not in raw[:2000]:
                break
        except Exception:
            continue
    if raw is None:
        return []
    rows = [re.split(r"\t+", ln.rstrip("\r\n")) for ln in raw.splitlines()]
    return parse_sheet(rows, category)


def parse_file(path, category):
    low = path.name.lower()
    try:
        if low.endswith(".xlsx"):
            return parse_xlsx(path, category)
        if low.endswith(".xls"):
            return parse_xls(path, category)
        if low.endswith(".pdf"):
            return parse_pdf(path, category)
        if low.endswith(".doc") or low.endswith(".docx"):
            return parse_doc(path, category)
    except Exception as e:
        print("   ERR", path.name, repr(e)[:120])
    return []


def main():
    province, key, url = sys.argv[1], sys.argv[2], sys.argv[3]
    kw = None
    mx = 14
    force_cat = None
    if "--kw" in sys.argv:
        kw = sys.argv[sys.argv.index("--kw") + 1]
    if "--max" in sys.argv:
        mx = int(sys.argv[sys.argv.index("--max") + 1])
    if "--cat" in sys.argv:
        force_cat = sys.argv[sys.argv.index("--cat") + 1]

    if re.search(r"\.(xlsx|xls|pdf|csv|docx?)$", urllib.parse.unquote(url).lower()):
        atts, final = [(url, url.split("/")[-1][:60])], url
    else:
        atts, final = find_attachments(url, kw)
    print(f"{province}: {len(atts)} 个候选附件 <- {final}")
    items, used = [], []
    for idx, (u, text) in enumerate(atts[:mx]):
        name = urllib.parse.unquote(u.split("filename=")[-1].split("/")[-1]) or "f"
        name = re.sub(r"[^\w\u4e00-\u9fa5.]+", "_", name)[-80:]
        if not name.lower().endswith(EXT):
            name += Path(urllib.parse.urlparse(u).path).suffix or ".xlsx"
        name = f"{idx:02d}_{name}"
        cat = re.sub(r"(省|市|区|自治区)?(医疗)?服务?价格?(项目)?(表|清单|明细表)?", "", text)[:20] or "未分类"
        if force_cat:
            cat = force_cat
        try:
            p = download(u, DL / key / name)
        except Exception as e:
            print("   DL失败", name, repr(e)[:100])
            continue
        rows = parse_file(p, cat)
        priced = sum(1 for r in rows if r.get("price") is not None)
        print(f"   {name[:40]:42s} rows={len(rows):5d} priced={priced:5d}", flush=True)
        if priced:
            items += rows
            used.append({"file": name, "url": u, "rows": len(rows), "priced": priced})

    dedup = {}
    for r in items:
        cur = dedup.get(r["code"])
        if cur is None or (cur.get("price") is None and r.get("price") is not None):
            dedup[r["code"]] = r
    items = list(dedup.values())

    target = OUT / f"{key}.json"
    if "--merge" in sys.argv and target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        have = {it["code"] for it in items}
        for it in old.get("items", []):
            if it.get("code") not in have:
                items.append(it)
        used = (old.get("meta", {}).get("files") or []) + used
        final = old.get("meta", {}).get("url", final) + " | " + final
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "province": province,
            "source": f"{province}医疗保障局 医疗服务价格项目公示",
            "url": final,
            "scope": "医疗服务价格：诊疗/检查/手术/护理等项目收费，不是药品价格",
            "count": len(items),
            "priced": sum(1 for r in items if r.get("price") is not None),
            "files": used,
        },
        "items": items,
    }
    (OUT / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"== {province}: {len(items)} 项 / {payload['meta']['priced']} 有价 -> {key}.json")


if __name__ == "__main__":
    main()
