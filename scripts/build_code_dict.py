#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把各省医保局公开的「医疗服务价格项目映射关系表」汇总成一张全国同义名字典。

背景：各省价格目录编码自成一套（9/11/8 位），只有 15 位才是国家立项指南编码。
国家立项指南落地时各省都要发「映射关系表」，把本地老项目对到国码上——
这就是官方、公开、唯一可信的编码桥。

本脚本不写死任何一省的格式，按"语义"识别：
  * 表头含「编码 / 项目代码」的列 → 候选编码列，行内取 15 位纯数字的那个作为目标国码；
  * 其余文本列 → 候选项目名（长度 ≤30、不含句号），按 、，,；;/ 换行 拆分。
输出 data/name_code_dict.json：归一化项目名 → 国码（只保留唯一映射），
供 build_medical_compare.py 把非国码记录并入同码比价。

用法：
  python3 scripts/build_code_dict.py [映射表根目录，默认 ../map]
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MAP_ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "map"

CODE_RE = re.compile(r"^\d{13,15}$")
SPLIT_RE = re.compile(r"[\n、，,；;/]+")


def norm_name(n):
    s = str(n or "")
    s = s.replace("（", "(").replace("）", ")").replace("　", "").replace(" ", "")
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"[\*＊#＃\-—]", "", s)
    s = re.sub(r"(加收|减收|加收项|减收项)$", "", s)
    return s.strip()


def good_name(n):
    s = str(n or "").strip()
    if not (2 <= len(s) <= 30):
        return False
    if "。" in s or "所定价格" in s or "涵盖" in s:
        return False
    return bool(re.search(r"[\u4e00-\u9fa5]", s))


def iter_sheets(path):
    """yield DataFrame（无表头、全字符串）"""
    try:
        if path.suffix.lower() in (".xlsx", ".xls"):
            yield pd.read_excel(path, header=None, dtype=str, sheet_name=0).fillna("")
        elif path.suffix.lower() == ".pdf":
            import pdfplumber

            with pdfplumber.open(str(path)) as pdf:
                for pg in pdf.pages:
                    for t in pg.extract_tables() or []:
                        if t and len(t) >= 2:
                            rows = [[(c or "").replace("\n", "").strip() for c in r] for r in t]
                            yield pd.DataFrame(rows, dtype=str).fillna("")
        elif path.suffix.lower() == ".docx":
            import docx

            d = docx.Document(str(path))
            if not d.tables:
                return
            for t in d.tables:
                rows = [[c.text.strip() for c in r.cells] for r in t.rows]
                if len(rows) >= 2:
                    yield pd.DataFrame(rows, dtype=str).fillna("")
    except Exception as e:  # 坏文件不影响整批
        print(f"  ! {path.name}: {e}")


def find_header(df):
    for i in range(min(12, len(df))):
        cells = [str(x).strip() for x in df.iloc[i].tolist()]
        code_cols = [j for j, c in enumerate(cells) if ("编码" in c or "代码" in c) and "名称" not in c]
        if code_cols:
            return i, code_cols
    return None, []


def parse_sheet(df, prov):
    hdr, code_cols = find_header(df)
    if hdr is None:
        return []
    out = []
    carry = None  # 合并单元格：新码向下填充
    for r in range(hdr + 1, len(df)):
        row = [str(x).strip() for x in df.iloc[r].tolist()]
        codes = [row[j] for j in code_cols if j < len(row) and CODE_RE.match(row[j]) or (j < len(row) and re.match(r"^\d{8,15}[a-zA-Z]?$", row[j]))]
        target = None
        for j in code_cols:
            if j < len(row) and re.match(r"^\d{15}$", row[j]):
                target = row[j]
                break
        if target is None and codes:
            target = codes[0]
        if target and re.match(r"^\d{15}$", target):
            carry = target
        elif carry and not re.search(r"\d{8,}", "".join(row)):
            target = None
        names = []
        for j, v in enumerate(row):
            if j in code_cols:
                continue
            for part in SPLIT_RE.split(v):
                if good_name(part):
                    names.append(part)
        tgt = target if (target and re.match(r"^\d{15}$", target)) else carry
        if not tgt:
            continue
        for nm in names:
            out.append((prov, norm_name(nm), tgt, nm))
    return out


def main():
    pairs = []
    seen_prov = {}
    for prov_dir in sorted(p for p in MAP_ROOT.glob("dl/*") if p.is_dir()):
        prov = prov_dir.name
        files = sorted([f for f in prov_dir.iterdir() if f.suffix.lower() in (".xlsx", ".xls", ".pdf")])
        conv = MAP_ROOT / "conv" / prov
        if conv.is_dir():
            files += sorted([f for f in conv.iterdir() if f.suffix.lower() == ".docx"])
        for f in files:
            n0 = len(pairs)
            for df in iter_sheets(f):
                pairs += parse_sheet(df, prov)
            print(f"  {prov}/{f.name}: +{len(pairs) - n0} 对")
        seen_prov[prov] = len(pairs)

    by_name = {}
    for prov, nm, code, raw in pairs:
        if not nm:
            continue
        by_name.setdefault(nm, {})
        by_name[nm].setdefault(code, prov)

    uniq = {k: list(v.keys())[0] for k, v in by_name.items() if len(v) == 1}
    amb = {k: list(v.keys()) for k, v in by_name.items() if len(v) > 1}
    # 同名多码但同属一个项目族（前 11 位相同）时也视为唯一
    for k, codes in amb.items():
        if len({c[:11] for c in codes}) == 1:
            uniq[k] = sorted(codes)[0]

    out = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source": "各省医保局医疗服务价格项目映射关系表（官方公开附件）",
        "stats": {
            "pairs": len(pairs),
            "names": len(by_name),
            "unique": len(uniq),
            "ambiguous": len(amb),
            "provinces": {k: v for k, v in seen_prov.items()},
        },
        "by_name": uniq,
    }
    if not pairs:
        print("没有找到映射表源文件，保留已入库的 name_code_dict.json 不动")
        return
    dst = ROOT / "data" / "name_code_dict.json"
    dst.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"写出 {dst}：{len(pairs)} 对 → {len(by_name)} 个名 → 唯一可用 {len(uniq)} 个")


if __name__ == "__main__":
    main()
