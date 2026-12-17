#!/usr/bin/env python3
"""前端脚本语法闸门：抓 app/ 下所有内联 <script> 与独立 .js，逐个 node --check。

2026-12 出现过一次事故：medical.html 末尾两个 .catch 挂错位置，整个 IIFE
SyntaxError 直接不执行，但页面照样能打开（只是永远“加载中”）。数据校验查不出
这类问题，所以单独加一道闸。

无 node 时打印 SKIP 并以 0 退出，避免本地环境缺失导致阻断。
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "app")

node = shutil.which("node")
if not node:
    print("SKIP: node not found, frontend syntax check skipped")
    sys.exit(0)

targets = []
for html in sorted(glob.glob(os.path.join(APP, "*.html"))):
    src = open(html, encoding="utf-8").read()
    for i, js in enumerate(re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script>", src)):
        if not js.strip():
            continue
        targets.append((f"{os.path.basename(html)}#{i}", js))
for js in sorted(glob.glob(os.path.join(APP, "*.js"))):
    targets.append((os.path.basename(js), open(js, encoding="utf-8").read()))

bad = 0
for name, code in targets:
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(code)
        tmp = fh.name
    r = subprocess.run([node, "--check", tmp], capture_output=True, text=True)
    os.unlink(tmp)
    if r.returncode != 0:
        bad += 1
        print(f"SYNTAX ERROR in {name}:\n{r.stderr.strip()[:800]}\n")

print(f"FRONTEND CHECK {'FAILED' if bad else 'OK'}: {len(targets)} scripts, {bad} broken")
sys.exit(1 if bad else 0)
