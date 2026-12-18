#!/usr/bin/env python3
"""按列坐标重修安徽医疗服务价格：只取「价格（元）」列的数字。

背景：安微省医保局这份 PDF 表头是
  项目编码 | 项目名称 | 项目内涵 | 除外内容 | 计价单位 | 价格（元） | 计价说明 | 支付分类 | 统计分类
通用解析器取的是“计价单位后第一个数字”，而大量项目价格栏是空的（未定价），
于是把后面的「支付分类」1/2/3 当成了价格 —— 这就是满榜“安徽 3 元”的来源。
这里改用 pdfplumber 的词坐标：价格列右界 = 表头「支付」词的 x0，左界 = 单位列右侧。
价格列为空就老老实实写 null。
"""
import json
import re
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parent.parent
PDF = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "ahpdf" / "ah.pdf"
OUT = ROOT / "data" / "medical_services" / "anhui.json"
CODE = re.compile(r"^\d{9,15}$")
NUM = re.compile(r"^\d+(?:\.\d+)?$")


def page_cols(words):
    """返回 (price_left, price_right)，取不到返回 (None, None)"""
    pay = [w["x0"] for w in words if w["text"].startswith("支付")]
    unit = [w["x1"] for w in words if w["text"] in ("单位", "计价单位", "计价")]
    if not pay:
        return None, None
    right = min(pay) - 8
    left = min(unit) + 2 if unit else right - 120
    return left, right


def main():
    prices = {}
    with pdfplumber.open(str(PDF)) as pdf:
        for pi, page in enumerate(pdf.pages):
            words = page.extract_words()
            left, right = page_cols(words)
            if left is None:
                continue
            rows = {}
            for w in words:
                rows.setdefault(round(w["top"] / 3), []).append(w)
            for key, ws in rows.items():
                ws.sort(key=lambda w: w["x0"])
                code = next((w["text"] for w in ws if CODE.match(w["text"])), None)
                if not code:
                    continue
                cells = [w["text"] for w in ws if left <= w["x0"] < right]
                val = None
                for c in cells:
                    c2 = c.replace(",", "").replace("元", "").replace("，", "")
                    if NUM.match(c2):
                        val = float(c2)
                        break
                # 同一编码在多页/多行出现时，优先保留非空价
                if code not in prices or (prices[code] is None and val is not None):
                    prices[code] = val
            if pi % 100 == 0:
                print(f"  page {pi}/{len(pdf.pages)} codes={len(prices)}", flush=True)

    doc = json.loads(OUT.read_text(encoding="utf-8"))
    items = doc["items"]
    filled = cleared = 0
    for it in items:
        code = it.get("code")
        if code in prices:
            new = prices[code]
            if it.get("price") is not None and new is None:
                cleared += 1
            if new is not None:
                filled += 1
            it["price"] = new
        else:
            if it.get("price") is not None:
                cleared += 1
            it["price"] = None
    doc["meta"]["count"] = len(items)
    doc["meta"]["priced"] = sum(1 for i in items if i.get("price") is not None)
    doc["meta"]["parse_note"] = "价格按 PDF 列坐标取「价格（元）」列；空价写 null，不再把支付分类 1/2/3 当价格"
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"items={len(items)} priced={doc['meta']['priced']} cleared={cleared}")


if __name__ == "__main__":
    main()
