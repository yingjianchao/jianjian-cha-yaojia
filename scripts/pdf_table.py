import sys, pdfplumber, json
p = sys.argv[1]
with pdfplumber.open(p) as pdf:
    for i, page in enumerate(pdf.pages[:3]):
        tables = page.extract_tables()
        print("PAGE", i, "tables", len(tables))
        for t in tables[:2]:
            for row in t[:8]:
                print([ (c or "").replace("\n", "")[:16] for c in row ])
        if tables:
            break
