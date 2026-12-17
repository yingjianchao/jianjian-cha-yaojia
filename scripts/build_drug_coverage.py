# -*- coding: utf-8 -*-
"""生成 data/drug_coverage.json，并同步修正 data/drug_caps.json 里的 provinces[] 元信息。

覆盖表口径：31 个省级单位，逐个标注
  status = ok（已入库带价清单） / blocked（官网只有系统内数据、附件无价或被拦）
每个省份都带一个可点开的官方页面，方便任何人对账。
"""
import json, os, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

# prov, 名称, 状态, 口径说明, 官方页面, 备注
SRC = [
    ("hunan", "湖南", "ok", "季度《药品挂网和不同销售渠道价差情况》挂网价/销售均价表",
     "http://hunan.gov.cn", "挂网价为主，含医院销售均价"),
    ("sichuan", "四川", "ok", "省药械采购平台集采中选价表（xlsx）",
     "https://www.scbid.com", "集采中选价"),
    ("liaoning", "辽宁", "ok", "公共资源交易网《执行××等N个药品主动降价结果的通知》，页面自带表格（全省调整后价格）",
     "https://ggzy.ln.gov.cn/yphc/jjgg/yp/", "2026-06 至 2026-11 十余批次"),
    ("jilin", "吉林", "ok", "公共资源交易中心《全国联审通办药品增补挂网省级最低价》《三同四同价格联动》公布表（确认制剂价/确认包装价）",
     "https://www.ggzyzx.jl.gov.cn", "附件走 SSO4Web 下载通道"),
    ("chongqing", "重庆", "ok", "月度《挂网医保药品信息表》xlsx（医保支付标准）",
     "https://ylbzj.cq.gov.cn", "医保支付标准"),
    ("ningxia", "宁夏", "ok", "宁夏医药采购平台月度阳光挂网结果、中药配方颗粒挂网结果",
     "https://nxyp.ylbz.nx.gov.cn/cms/detail.html?CatalogId=2", "2026 年 10—11 月五批"),
    ("guangxi", "广西", "ok", "月度《纳入挂网采购药品汇总表》xlsx（申报价格）",
     "https://ybj.gxzf.gov.cn", "挂网价"),
    ("guizhou", "贵州", "ok", "批次《药品价格调整表》xlsx",
     "https://ylbzj.guizhou.gov.cn", "挂网价调整"),
    ("hebei", "河北", "ok", "集采中选价 xlsx",
     "https://ylbzj.hebei.gov.cn", "集采中选价"),
    ("guangdong", "广东", "ok", "《省平台同步药品挂网数据信息表》xlsx（包装挂网价）",
     "https://gdmede.com.cn", "挂网价"),
    ("shanxi", "山西", "ok", "国谈/竞价药品医保支付标准（元/片、支、瓶）+ 集采中选价",
     "https://ybj.shanxi.gov.cn", "医保支付标准 / 集采中选价"),
    ("jiangxi", "江西", "ok", "集采中选价表",
     "https://ybj.jiangxi.gov.cn", "集采中选价（旧 TLS 站点）"),
    ("hubei", "湖北", "ok", "集采中选价表",
     "https://ybj.hubei.gov.cn", "集采中选价"),
    ("shaanxi", "陕西", "ok", "集采中选价表",
     "https://ybj.shaanxi.gov.cn", "集采中选价"),
    ("qinghai", "青海", "ok", "集采中选价表",
     "https://ybj.qinghai.gov.cn", "集采中选价"),
    ("shandong", "山东", "ok", "集采中选价表",
     "http://ybj.shandong.gov.cn", "集采中选价"),
    ("henan", "河南", "ok", "集采中选价表",
     "https://ylbz.henan.gov.cn", "集采中选价"),
    ("jiangsu", "江苏", "ok", "阳光采购挂网产品公布表、挂网价格调整表、承诺价挂网表",
     "http://ybj.jiangsu.gov.cn", "挂网价，样本偏少"),
    ("yunnan", "云南", "ok", "省级常态化挂网批次表 + 州市（玉溪）挂网审核结果 xlsx",
     "https://www.ynyyzb.com.cn", "省级平台附件需登录，仅取到州市批次"),
    ("zhejiang", "浙江", "ok", "月度 zip：挂网清单 PDF + 联动降价 PDF",
     "https://ybj.zj.gov.cn", "清单本体检出价格少"),
    ("xizang", "西藏", "ok", "自治区药械集中采购平台公示附件 xlsx：药品挂网清单（挂网价/西藏最高限价列）、国采与省际联盟中选结果",
     "https://ggfw.ylbzj.xizang.gov.cn/webPortal/showListZCFG.html?catalogId=2", "catalogId=2 全 200 篇公示附件解析"),
    ("beijing", "北京", "blocked", "挂网随申随办，结果只回招采子系统，官网不公布价格表",
     "https://ybj.beijing.gov.cn", "需登录招采子系统导出"),
    ("tianjin", "天津", "blocked", "仅公开 2021 版《支付信息明细表》PDF（1618 页，含最高医保支付标准），2026 年联动结果只在系统内",
     "https://ylbz.tj.gov.cn", "老版可解析，但不代表 2026 现价"),
    ("shanghai", "上海", "blocked", "阳光采购平台需药企/医院账号登录，公开页只有短缺药全国平均价、饮片动态调整",
     "https://www.smpaa.cn", "需登录"),
    ("neimenggu", "内蒙古", "blocked", "批次《药品价格联动结果》只挂附件给系统内用户，公开页无价",
     "https://ylbzj.nmg.gov.cn", "需登录"),
    ("heilongjiang", "黑龙江", "ok", "《黑龙江省药品常态挂网结果公示》月度 xlsx（打包在 .rar 里，含申报价格、状态）",
     "https://ggzyjyw.hlj.gov.cn/jyfwdt/003002/003002005/003002005004/", "2026 年 4/6/8/9/10/11/12 月七批"),
    ("anhui", "安徽", "blocked", "《全国最低挂网价确认》属企业端操作，公开附表不带价格列，站点多次连接超时",
     "https://www.ahyycg.cn", "需登录"),
    ("fujian", "福建", "blocked", "公示 PDF 只有“拟新增挂网名单”，无价格列",
     "https://ybj.fujian.gov.cn", "PDF 无价"),
    ("hainan", "海南", "blocked", "集采“供应清单”xlsx 只有“中选”标注，无价格列",
     "https://ybj.hainan.gov.cn", "表格无价"),
    ("gansu", "甘肃", "ok", "省公共资源交易中心《药品新增阳光挂网形式复核结果公示表》xls（申报最小包装价格）",
     "https://ylbz.gansu.gov.cn/ylbzj/c107125/ypzbcg_list.shtml", "2025—2026 七批，站点有瑞数 WAF，正文经渲染抓取、附件走对象存储直链"),
    ("xinjiang", "新疆", "blocked", "价格联动处置表只列“最低价省份/审核结论”，不含金额",
     "http://ylbzj.xinjiang.gov.cn", "表格无价"),
]

caps = json.load(open(os.path.join(DATA, "drug_caps.json"), encoding="utf-8"))
entries = caps.get("entries", [])

cnt = collections.Counter(e["prov"] for e in entries)
tps = collections.defaultdict(collections.Counter)
for e in entries:
    tps[e["prov"]][e.get("type", "")] += 1

rows, prov_meta = [], []
for key, cn, status, policy, url, note in SRC:
    n = cnt.get(key, 0)
    types = " / ".join(f"{k} {v:,}" for k, v in tps[key].most_common())
    rows.append({
        "prov": key, "province": cn, "status": "ok" if n else status,
        "entries": n, "types": types, "policy": policy, "url": url, "note": note,
    })
    prov_meta.append({
        "province": cn, "key": key, "policy": policy, "title": policy,
        "url": url, "note": note, "count": n, "data": types,
    })

rows.sort(key=lambda r: (r["status"] != "ok", -r["entries"]))
ok = [r for r in rows if r["status"] == "ok"]
prov_meta.sort(key=lambda p: -p["count"])

cov = {
    "meta": {
        "title": "全国 31 省药品价格公开数据覆盖核查",
        "as_of": "2026-12-17",
        "total_provinces": len(rows),
        "with_data": len(ok),
        "entries": sum(r["entries"] for r in rows),
        "note": "口径为各省医保局/公共资源交易平台公开的挂网价、集采中选价、医保支付标准；"
                "标“blocked”的省份不是没有价格，而是价格只存在于招采子系统内或附件不带价格列，"
                "已在备注里写明具体卡点和官方入口。",
    },
    "rows": rows,
}

json.dump(cov, open(os.path.join(DATA, "drug_coverage.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
caps["provinces"] = [p for p in prov_meta if p["count"] > 0]
json.dump(caps, open(os.path.join(DATA, "drug_caps.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
print("coverage ok:", len(ok), "/", len(rows), "entries", cov["meta"]["entries"])
for r in rows:
    print(f'  {r["province"]:<4} {r["status"]:<8} {r["entries"]:>6}  {r["note"]}')
