# 健健查药价

输入药品或医疗服务项目名称，跨省份、跨渠道查看**公开可核实**的价格。

> 非实时报价，不是购药建议。实际价格以药店、医院或平台页面为准。

## 大家怎么查看

1. **GitHub Pages 网页版（直接点开）**：[https://yingjianchao.github.io/jianjian-cha-yaojia/](https://yingjianchao.github.io/jianjian-cha-yaojia/) — 打开后直接搜索药名。
2. **GitHub 仓库**：查看 `data/prices.json`、数据源清单与采集脚本。
3. **本地运行**：

```bash
git clone https://github.com/yingjianchao/jianjian-cha-yaojia.git
cd jianjian-cha-yaojia
python -m http.server 8000
# 浏览器打开 http://localhost:8000/app/
```

## 数据范围

当前已收录 4455 条公开记录（合并去重后），来自政府价格公示、医院公示、国家和省级药品集中带量采购明细、互联网药店公开页面，覆盖湖北、河北、青海、陕西、贵州、江西、山西、山东、浙江、河南、全国线上、全国集采等渠道与地区。未收录的省份在页面上明确显示为「暂无公开数据」，**不会编造价格**。

每条记录包含：名称、通用名、规格、厂家、省份、城市、渠道、价格类型、价格、单位、医保编码、来源、来源 URL、采集日期、备注；并保留各来源原始字段（`raw` / `raw_sources`）与合并来源列表（`sources`）。

## 项目结构

- `data/prices.json` — 主数据
- `data/schema.json` — 字段校验规则
- `data/sources.yaml` — 数据源清单
- `data/summary.json` / `data/summary.md` — 总条数与各来源条数统计
- `data/summary.json` / `data/summary.md` — 总条数与各来源条数统计
- `data/summary.json` / `data/summary.md` — 总条数与各来源条数统计
- `data/summary.json` / `data/summary.md` — 总条数与各来源条数统计
- `data/summary.json` / `data/summary.md` — 总条数与各来源条数统计
- `app/` — GitHub Pages 静态前端
- `scripts/` — 校验、归一化与采集模板

## 参与贡献

新增数据必须附**来源 URL**和**采集日期**。详见 `CONTRIBUTING.md`。

## 许可证

- 代码：MIT，见 `LICENSE`
- 数据：CC BY 4.0，见 `LICENSE-DATA`
