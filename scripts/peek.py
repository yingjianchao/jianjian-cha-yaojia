"""快速窥探下载到的文件结构：xlsx / xls / pdf / zip。

用法：python scripts/peek.py <文件> [行数]
"""
import sys, os, io, zipfile

f = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
low = f.lower()

if low.endswith((".xlsx", ".xlsm")):
    import openpyxl
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    for s in wb:
        print("== SHEET", s.title, s.max_row, "x", s.max_column)
        for row in s.iter_rows(max_row=n, values_only=True):
            print([str(c)[:20] if c is not None else "" for c in row][:18])
elif low.endswith(".xls"):
    import xlrd
    b = xlrd.open_workbook(f)
    for s in b.sheets():
        print("== SHEET", s.name, s.nrows, "x", s.ncols)
        for i in range(min(n, s.nrows)):
            print([str(c)[:20] for c in s.row_values(i)][:18])
elif low.endswith(".pdf"):
    from pypdf import PdfReader
    r = PdfReader(f)
    print("pages", len(r.pages))
    print((r.pages[0].extract_text() or "")[:1200])
elif low.endswith(".zip"):
    z = zipfile.ZipFile(f)
    for i in z.infolist()[:15]:
        print(i.filename, i.file_size)
else:
    print("head", open(f, "rb").read(8))
