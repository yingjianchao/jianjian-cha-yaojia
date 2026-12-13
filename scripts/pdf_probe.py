import sys, pdfplumber
p = sys.argv[1]
cfg = {
    "vertical_strategy": "text",
    "horizontal_strategy": "text",
    "text_tolerance": 3,
    "intersection_tolerance": 5,
}
with pdfplumber.open(p) as pdf:
    for i in range(min(3, len(pdf.pages))):
        pg = pdf.pages[i]
        print("PAGE", i, "words", len(pg.extract_words()))
        t1 = pg.extract_tables()
        t2 = pg.extract_tables(cfg)
        print("  default tables", len(t1), "text tables", len(t2))
        for t in t2[:1]:
            for row in t[:5]:
                print("   ", [(c or "").replace("\n", "")[:14] for c in row])
