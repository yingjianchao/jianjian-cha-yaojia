"""修补两处解析错位的数据：
1) 广西 2021 版：部分行 name 落成了编码串，真实名称在 note 里 → 互换
2) 青海 14 类汇总 PDF：列完全错位（价格是编码拼接）→ 剔除，不留脏数据
"""
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "medical_services"

CODEISH = re.compile(r"^[0-9A-Z][0-9A-Z\-]{10,}$")

gx = SRC / "guangxi.json"
d = json.loads(gx.read_text(encoding="utf-8"))
fixed = 0
for it in d["items"]:
    nm = it.get("name") or ""
    note = it.get("note") or ""
    if CODEISH.match(nm) and 3 <= len(note) <= 30 and not CODEISH.match(note):
        it["name"], it["note"] = note, ""
        fixed += 1
    elif CODEISH.match(nm):
        it["name"], it["note"] = "", ""
kept = [it for it in d["items"] if it.get("name")]
d["items"] = kept
d["meta"]["count"] = len(kept)
d["meta"]["priced"] = sum(1 for it in kept if it.get("price"))
d["meta"]["category"] = "综合诊查/超声/血液/康复等（广西 2021 版项目规范与价格）"
kept.sort(key=lambda x: x.get("code") or "")
gx.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding="utf-8")
print(f"广西：修正 {fixed} 行名称，保留 {len(kept)} 项 / {d['meta']['priced']} 有价")

qh = SRC / "qinghai.json"
if qh.exists():
    bad = SRC / "_rejected"
    bad.mkdir(exist_ok=True)
    shutil.move(str(qh), str(bad / "qinghai.json"))
    print("青海：列错位，已移出（见 data/medical_services/_rejected/qinghai.json）")
