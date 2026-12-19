# 站点逻辑说明（数据 → 构建 → 页面）

这份文档回答一个问题：**打开网页看到的东西，是从哪来的、怎么算出来的、哪些环节可能出错。**
数据来源与逐省核查结论另见 `data/province_sources.md` 和页面里的“覆盖核查”表。

---

## 1. 三层结构

```
data/（原始采集 + 中间结果）      scripts/（采集与构建）          app/（前端，纯静态）
├── drug_caps/<省>.json    ←── import_drug_caps / import_<省>.py ──┐
├── medical_services/      ←── import_medical_* / harvest_prov ────┤
├── prices.json / extra_prices.json                               ├──→ build_* 产出 → app/data/*.json
└── index.json / overview.json / medical_compare.json ...  ←───────┘        → 三个页面 fetch 渲染
```

- **只在采集层改事实**：新增一个省，就是往 `data/drug_caps/` 或 `data/medical_services/` 加一个 json，再改 `build_drug_coverage.py` 里的 `SRC` 状态表。
- **构建层只做聚合与打分**，不联网、不猜数；任何缺失都显式写成 `null` 并在页面上标“未收录”。
- **前端不写死数字**：所有结论（排名、相关、倍数）都由页面从 json 现算，换数据即换结论。

## 2. 页面职责

| 页面 | 回答的问题 | 数据 |
|---|---|---|
| `index.html` 地形图 | 全国哪里贵、哪里便宜，**时间轴上怎么变** | `overview.json`、`index.json`、`provinces/*.json` |
| `medical.html?tab=A` 全国对比 | 同一个**医疗服务项目**各省收多少、价差多大 | `medical_compare.json` |
| `medical.html?tab=B` 单省明细 | 某省具体有哪些项目、各多少钱 | `medical_services/<省>.json` |
| `medical.html?tab=C` 药品限价 | 药品挂网价 / 集采中选价 / 医保支付标准 | `drug_caps.json`、`drug_coverage.json` |
| `medical.html?tab=D` 花费验证 | 药价贵的省，是不是人均医疗花费也高 | `percapita_health.json` + `index.json` |

地形图的三个口径（顶栏“综合 / 医疗服务 / 药品”）不是三套数据，而是同一套省价的三种加权：
综合 = 医疗服务与药品按可比值数量加权；医疗服务 / 药品 = 只用该口径的可比值。

## 3. 数据文件字典

| 文件 | 生成脚本 | 内容 |
|---|---|---|
| `data/prices.json` | `harvest.py` / `import_province.py` | 最早期的人工抽检价格（保留兼容，逐渐被下面两套替代） |
| `data/drug_caps/<省>.json` | `import_*.py` | 单省药品价格记录：药名、规格、口径、价格、来源 |
| `data/drug_caps.json` | `build_drug_caps.py` | 上面各省级文件的合并，供页面搜索 |
| `data/drug_coverage.json` | `build_drug_coverage.py` | **31 省逐省状态表**：`ok` / `blocked`，条数、口径、官方页面、卡点原因 |
| `data/medical_services/<省>.json` | `import_medical_*.py`、`harvest_prov.py` | 单省医疗服务项目价（编码、名称、计价单位、价格） |
| `data/medical_compare.json` | `build_medical_compare.py` | 同码/同名跨省比价篮子、各省价格水平指数、TOP 价差 |
| `data/index.json` | `build_index.py` | 省级综合指数、排名、1980–2026 时间序列（`history`） |
| `data/overview.json` | `build_overview.py` | 页面总览：收录省数、记录数、篮子数、方法说明 |
| `data/percapita_health.json` | `build_percapita.py` | 分省人均卫生总费用（2022、2023）＋ 全国数，用于交叉验证 |

## 4. 指标口径（容易混的三个）

1. **省级药价指数（100 = 全国中位）**：取跨省“同药篮子”（同通用名 + 同规格），算单省价 ÷ 全国中位价的比值，对 0.2–5 倍区间内的比值取几何均值 × 100。可比值少于 5 项不计指数，只列记录。
2. **医疗服务价格水平指数**：同上，但篮子换成“同编码项目”（国家 15 位医疗服务编码）；老目录用“同名项目”。所以它衡量的是**同样的动作**各省收费高低。
3. **人均卫生总费用（元/人）**：筹资口径，一年内全省医疗花费 ÷ 常住人口，含政府、社会、个人三块。**不等于**居民自付的“人均医疗保健消费支出”（后者约是前者的 1/3，全国 2024 年为 2547 元）。

第 3 项与第 1 项的关系就是 `tab=D` 那张散点：Pearson r ≈ 0.06、Spearman ρ ≈ 0.08（31 省），**基本不相关**——花费高低解释不了药价高低，这本身是“限价 + 集采在起作用”的旁证。

## 5. 构建顺序（有依赖，不能乱）

```bash
python scripts/build_drug_caps.py       # 省级药品 → 合并
python scripts/build_drug_coverage.py   # 省级覆盖状态表（内含 SRC 31 行）
python scripts/build_medical_compare.py # 医疗服务比价（依赖 medical_services/）
python scripts/build_index.py           # 省级指数 + 时间序列（依赖上面两者）
python scripts/build_overview.py        # 总览（依赖 index + drug_caps）
python scripts/build_percapita.py       # 人均卫生总费用（依赖外部年鉴文本）
python scripts/check_frontend.py        # 前端脚本语法闸门（node --check）
python scripts/validate.py data/prices.json
```

CI 在 `deploy-pages.yml` 里重跑上面这些，再把结果 `cp` 到 `app/data/`（该目录被 gitignore，不入库）。

## 6. 已知边界

- **药品分省只到“能公开抓到价格数字”的程度**：8 个省（北京、天津、上海、内蒙古、安徽、福建、海南、新疆）的带价表在需登录的招采子系统里，或页面纯 JS 渲染且接口不对外，覆盖表里标 `blocked` 并给官方链接。
- **药品口径混杂**：挂网价（价格上限）、集采中选价（实际成交）、申报价（企业报价，未必中选）不是一回事，页面上按 `price_type` 分开标，做比价时优先用挂网价。
- **医疗项目编码跨省不统一**：国家 15 位编码覆盖的省才能同码比价，老目录只能同名比价，所以“省数”列会明显不同。
- **人均卫生总费用滞后一年**：2025 卷收录 2023 年决算数；2024 年分省数要等 2026 卷。

## 7. 省码 → 国码：只认官方映射关系表

各省价格目录编码自成一套（9/11/8 位），只有 15 位才是国家立项指南编码。把老码并进同码比价的唯一可信办法，
是各省医保局在落地立项指南时公开发布的《XX类医疗服务价格项目映射关系表》——里面逐行给出「国码 ↔ 本省原编码/原名称」。

- `scripts/build_code_dict.py`：扫 `../map/dl/<prov>/` 下的 xlsx/xls/pdf，按"表头含编码列 + 行内 15 位纯数字为目标国码"的语义规则解析，
  汇总成 `data/name_code_dict.json`（归一化项目名 → 国码，仅保留唯一映射）。**该 json 入库，映射表原件不入库**（体积大、且属第三方附件）。
- `scripts/build_medical_compare.py` 读到这张字典后，非 15 位码记录按名称查字典换成国码并入同码篮子（真实国码优先，映射值只补缺位），
  `meta.diag.mapped` 输出映射条数、覆盖省数、字典规模。

已验证的映射表来源：浙江（27 张，`ybj.zj.gov.cn/col/col1229225636/art/2026/art_8582231b...html`，xlsx，含"我省原编码"列）、
山东（省政府公报 PDF 附件 19–27）、云南（`ylbz.yn.gov.cn` 7 个附件，编码级）、安徽（皖医保发〔2026〕13 号 附件 9，名称级 .doc，需 soffice 先转 docx）。

注意事项（已踩过）：
- 云南映射表的"原编码"是 2021 版 9 位码，而站内云南价格数据是 2003 版 1xxxxxx 码，**两代不同，命中率 0.1%**；映射表只覆盖"本轮整合的类别"，未整合的护理/诊查等项目没有映射。
- 安徽 .doc 走 `soffice -env:UserInstallation=file:///tmp/lo1 --headless --convert-to docx` 才能转（不加 UserInstallation 会报 no export filter）。
- 浙江附件通过 `api-gateway/jpaas-web-server/download?fileUrl=<加密串>` 提供，需带 Referer 并 `html.unescape` 还原 `&amp;`。
- 全省普遍现象：同码 ≠ 同内涵。浙江把 M 型超声按单项收 5 元，黑龙江按打包收 230 元，倍数榜里 >20 倍的先看单位列与备注。

## 8. 检验类：为什么有些项目只有几个省，以及怎么补

「搜维生素 / 过敏原只有 67 条」的根因有两层，都已处理：

1. **搜索口径错**：`medical_compare.json` 里的 `code_baskets` / `name_baskets` 只装「跨省可比」的项目（同码 ≥3 省、同名 ≥4 省），
   拿它当搜索池，命中数被硬性压到几十条。现在新增 `scripts/build_medical_index.py` → `data/medical_index.json`
   （按项目名归并，1 省也收，43,686 条有价记录 → 12,794 个项目名），`medical.html` 的搜索框**先搜全量索引、再补可比篮子**，
   条目上直接标「N 省 · 全量索引 / 可比篮子」。
2. **检验类数据本身缺口**：国家医保局 2026-08-14 才发《检验类医疗服务价格项目立项指南（试行）》
   （662 主项目 + 114 加收 + 7 扩展，共 783 项），各省在 2026 年底到 2027 年陆续落地。已落地的省才有"新国码检验价格"。

已导入检验类价格的省（脚本 `scripts/import_lab_tests.py`，新增省用 `parse_generic` 按列语义自动识别）：

| 省 | 来源 | 条数 | 价格口径 |
|---|---|---|---|
| 湖南 | ybj.hunan.gov.cn 2026-12-10 公示 | 783 | 在长部省属医疗机构价格 |
| 江苏 | ybj.jiangsu.gov.cn 2026-12-15 公示 | 783 | 公示稿拟定价格 |
| 江西 | ybj.jiangxi.gov.cn 征求意见 | 603 | 在昌省直医院价格 |
| 宁夏 | ylbz.nx.gov.cn 2026-12-14 征求意见 | 783 | A 类（三级甲等最高限价） |
| 青海 | ybj.qinghai.gov.cn 2026-11-18 通知 | 782 | 拟定价格（三级） |
| 安徽 | ybj.ah.gov.cn 2026-10-16 征求意见 | 737 | 整合后价格（征求意见稿） |
| 山东 | 山东省公立医疗机构价格(2023版) 检验章 | 378 | 驻济省属公立最高价 |
| 河南 | ylbz.henan.gov.cn 2026-12-02 征求意见 | 658 | 拟定省级三甲价格 |

另有 4 省（浙江、重庆、广西、海南）站内本来就有老目录 25 章检验项目价格，合计 3,000+ 条。
统一口径下 **12 个省有检验价格**（`medical_index.json` 的 `meta.lab_coverage`）。

尚未公布检验类立项指南价格的省（19 个）：北京、天津、河北、山西、内蒙古、辽宁、吉林、黑龙江、上海、福建、湖北、广东、四川、贵州、云南、西藏、陕西、甘肃、新疆。
其中广东（`hsa.gd.gov.cn/hdjlpt/yjzj/answer/mobile/54681`，2026-12-10）与贵州（`ylbzj.guizhou.gov.cn/opinion/202612/tOpinion_22373.html`）
已发征求意见稿但附件由前端 JS 动态取（页面 `attachments:[]`），直链拿不到；湖北、陕西只发过消化/病理/药学等类，检验类未单独发文。

结论：检验类项目"只有几个省"不是抓漏，是各省价格表还没发；每落地一省，用 `parse_generic` 加一条即可并入。

## 9. 时间轴与指数口径（2026-12）

- **时间轴**：`data/overview.json` 的 `years` 为 1980—2026 **逐年 47 档**（`scripts/build_overview.py` 用 6 个政策节点 ANCHORS + 逐年线性插值 `interp()`），非锚点年在 `label` 后加「·插值」、`measured=false`，只有 2026 为实测。前端 `app.js` 的 `renderTimeline()` 优先读 overview 的逐年表，刻度只画逢 5 与首尾共 11 个。
- **药品历史轨迹**：取 `data/index.json` 各省 `history`（6 个政策节点：1980/1990/2000/2010/2020/2026）做线性插值，再等比缩放到 2026 的实测水平（`dv = drug × interp(history,y)/interp(history,2026)`），所以 2000 年前后的「招标采购阶段」药价最高。**曾误取 `history["drug"]`（恒 None）导致 1980—2025 各省数值与 2026 完全相同，已修。**
- **医疗服务历史**：没有公开历史价，各年沿用现状水平，不虚构调价 —— 因此「仅医疗」的省（山东、北京、海南等）拖时间轴时柱高不变，这是有意为之。
- **指数口径守卫**：`build_medical_compare.py` 的 `levels(max_spread=3.0)` 把「同码篮子内省际价差 > 3 倍」的篮子判为国家码合并了多个旧子项（各省报的子项不同），只展示不入指数，`meta.index_guard = {max_spread, baskets_dropped: 2668}`。山东指数因此从 139.4 回落到 123.2。
- **山东偏高核查（可直接对外）**：结构性偏贵而非解析错误 —— 手术类（0133）同码中位高 23
## 9. 时间轴与指数口径（2026-12）

- **时间轴**：`data/overview.json` 的 `years` 为 1980—2026 **逐年 47 档**（`scripts/build_overview.py` 用 6 个政策节点 ANCHORS + 逐年线性插值 `interp()`），非锚点年在 `label` 后加「·插值」、`measured=false`，只有 2026 为实测。前端 `app.js` 的 `renderTimeline()` 优先读 overview 的逐年表，刻度只画逢 5 与首尾共 11 个。
- **药品历史轨迹**：取 `data/index.json` 各省 `history`（6 个政策节点：1980/1990/2000/2010/2020/2026）做线性插值，再等比缩放到 2026 的实测水平（`dv = drug × interp(history,y)/interp(history,2026)`），所以 2000 年前后的「招标采购阶段」药价最高。曾误取 `history["drug"]`（恒 None）导致 1980—2025 各省数值与 2026 完全相同，已修。
- **医疗服务历史**：没有公开历史价，各年沿用现状水平，不虚构调价 —— 因此「仅医疗」的省（山东、北京、海南等）拖时间轴时柱高不变，这是有意为之。
- **指数口径守卫**：`build_medical_compare.py` 的 `levels(max_spread=3.0)` 把「同码篮子内省际价差 > 3 倍」的篮子判为国家码合并了多个旧子项（各省报的子项不同），只展示不入指数，`meta.index_guard = {max_spread, baskets_dropped: 2668}`。山东指数因此从 139.4 回落到 123.2。
- **山东偏高核查（可直接对外）**：结构性偏贵而非解析错误 —— 手术类（0133）同码中位高 23%、综合诊查类（0112）高 18%；个案：阑尾切除术 2400 vs 北京 1560 偏贵，吸痰护理 10 vs 浙江 30、经胃镜食管静脉曲张治疗 960 vs 黑龙江 2160 反而便宜。山东药品可比篮子 <5，综合值等于「仅医疗服务」。
