"""江苏省：逐列解析（13 列版式，价格在第 10 列“三类医院价格”）"""
import json, re, sys
from pathlib import Path
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
PDF = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-14\new-chat\work\dl\med\jiangsu\00_3a5e5c39e4f94fb7910a9c89d9c4d52e.pdf")
OUT = ROOT / "data" / "medical_services" / "jiangsu.json"


def clean(s):
    if s is None:
        return ""
    return re.sub(r"\s+", "", str(s))


def num(s):
    s = clean(s)
    if not s:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


items, seen = [], set()
with pdfplumber.open(PDF) as pdf:
    for page in pdf.pages:
        for tab in page.extract_tables():
            for row in tab:
                if len(row) < 12:
                    continue
                code = clean(row[1])
                name = clean(row[2])
                gcode = clean(row[3])
                unit = clean(row[8])
                price = num(row[9])
                alt = num(row[10])
                if not name or not re.match(r"^\d{6,}", code or ""):
                    continue
                if name.startswith(("一、", "二、", "(一)", "（一）")) or "类" == name[-1:]:
                    continue
                if price is None and alt is not None:
                    price = alt
                key = (code, name)
                if key in seen:
                    continue
                seen.add(key)
                items.append({
                    "code": code.replace("-", "").replace("b", ""),
                    "name": name,
                    "unit": unit,
                    "price": price,
                    "note": clean(row[12])[:200] if len(row) > 12 else "",
                    "category": "医疗服务价格项目",
                    "gcode": gcode,
                    "pay_class": clean(row[7]),
                })

priced = sum(1 for i in items if i["price"] is not None)
meta = {
    "province": "江苏",
    "key": "jiangsu",
    "source": "江苏省医疗保障局 江苏省基本医疗保险诊疗项目和医疗服务设施范围及支付标准（20260108）公示",
    "url": "https://ybj.jiangsu.gov.cn/attach/0/3a5e5c39e4f94fb7910a9c89d9c4d52e.pdf",
    "count": len(items),
    "priced": priced,
    "note": "价格取“三类医院价格”，市定价/市场调节价留空",
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False), encoding="utf-8")
print(meta["count"], priced)
for s in items[:3]:
    print(s)
