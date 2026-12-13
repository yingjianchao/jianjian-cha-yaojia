# 贡献指南

## 新增一条价格

1. 在 `data/sources.yaml` 登记数据源（名称、URL、地区、渠道、许可说明）。
2. 在 `data/prices.json` 追加记录，必须填写 `source_url` 与 `captured_at`。
3. 运行 `python scripts/validate.py data/prices.json`，通过后提交 PR。
4. PR 描述里写明数据来源页面标题和采集日期。

## 纠错

直接开 Issue，模板选择「价格纠错」，附上来源链接与截图/原文。

## 不要做的事

- 不要提交没有来源的价格。
- 不要直接搬运医保比价小程序接口数据；优先使用公开公示页面。
- 不要提交 API key、token 或个人信息。
