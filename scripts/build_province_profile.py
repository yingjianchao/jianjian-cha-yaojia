# -*- coding: utf-8 -*-
"""为每个省份生成「干什么便宜 / 干什么贵」的画像。

输入：data/medical_compare.json 的 code_baskets（同国家码跨省可比篮子）
输出：data/province_profile.json

方法
----
1. 同一个国家码 = 同一个医疗项目，取各省价格的中位数当「全国中位价」。
2. 按项目名把项目归到老百姓能听懂的类别（做检查、开刀、看牙、生娃、透析……）。
3. 对每个省 × 每个类别：把「本省价 ÷ 全国中位价」做几何平均 ×100，
   就是该类目的相对水平（100 = 全国中位，85 = 便宜 15%）。
   样本少于 MIN_SAMPLES 个项目的类别不出结论（避免一两个项目带偏）。
4. 取最便宜 / 最贵的几类，各配一个最有代表性的项目当例子。
"""
import json
import os
import re
import statistics
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'data', 'medical_compare.json')
OUT = os.path.join(ROOT, 'data', 'province_profile.json')

MIN_SAMPLES = 8       # 一个类别至少多少个可比项目才下结论
RATIO_LO, RATIO_HI = 0.2, 5.0   # 极端比值不进均值（同码不同内涵的残留）
MAX_SPREAD = 3.0       # 同码篮子内省际价差超过 3 倍 = 国家码合并了不同旧子项，剔除

# 分类规则：先匹配的优先（越具体越靠前）
RULES = [
    ('生娃产科', '生娃、产科分娩', r'分娩|剖宫|接生|产程|胎心|新生儿|助产|引产|催产|会阴|母乳'),
    ('透析净化', '透析、血液净化', r'透析|血滤|灌流|血浆置换|血液净化'),
    ('看牙口腔', '看牙、口腔治疗', r'牙|口腔|义齿|正畸|龋|龈|种植体|颌|托槽'),
    ('中医理疗', '中医针灸推拿', r'针[灸刺]|艾灸|推拿|拔罐|正骨|穴位|刮痧|熏蒸|中药|中医|耳穴|敷贴|捏脊|点穴'),
    ('康复训练', '康复训练', r'康复|理疗|运动疗法|作业疗法|言语训练|功能训练|评定'),
    ('心理精神', '心理、精神科', r'精神|心理|量表|智力测|认知|行为矫正|催眠'),
    ('麻醉镇痛', '麻醉、镇痛', r'麻醉|镇痛|椎管内|神经阻滞'),
    ('护理注射', '住院护理、打针输液', r'护理|吸痰|导尿|灌肠|换药|注射|输液|静滴|静脉|皮下|肌肉注射|备皮|鼻饲|口腔护理|擦浴|翻身'),
    ('床位住院', '住院床位、监护', r'床位|住院|病房|监护|陪护|取暖|空调费'),
    ('挂号诊查', '挂号、门诊诊查', r'诊查|挂号|门诊|急诊|出诊|会诊|健康咨询|病历'),
    ('检查检验', '做检查（化验、CT、核磁、B超）', r'检查|检验|测定|检测|试验|镜|超声|造影|摄片|拍片|CT|磁共振|核磁|心电图|脑电图|肌电|肺功能|病理|培养|染色|免疫|抗体|抗原|基因|染色体|血型|血气|酶|蛋白|细胞|细菌|病毒|标本|穿刺|活检|监护仪|扫描|显像|同位素|放射'),
    ('开刀手术', '开刀做手术', r'术$|术（|切除术|吻合|修补|成形|植皮|引流|缝合|结扎|固定|复位|移植|切开|摘除|拔除|置换|截肢|内镜|腔镜'),
]

CAT_ORDER = [c for c, _, _ in RULES]

# 举例子时避开生育/性病/隐私类项目：不是价格问题，是容易让人不舒服
SENSITIVE = re.compile(r'阴茎|阴道|子宫|宫颈|卵巢|睾丸|精液|精子|前列腺|肛门|肛周|性病|梅毒|淋病|流产|人流|引产|乳房|乳腺|包皮|性功能|勃起|妊娠|孕|避孕|结扎')


def classify(name, code):
    for key, _, pat in RULES:
        if re.search(pat, name):
            return key
    # 编码兜底：0133 手术、0122 检验/影像、0112 诊查、0141 护理
    pre = code[:4]
    if pre == '0133':
        return '开刀手术'
    if pre in ('0122', '0123', '0124'):
        return '检查检验'
    if pre in ('0111', '0112', '0113'):
        return '挂号诊查'
    if pre == '0141':
        return '护理注射'
    if pre == '0153':
        return '中医理疗'
    return '其他'


def geo_mean(vals):
    import math
    return math.exp(sum(math.log(v) for v in vals) / len(vals))


def main():
    d = json.load(open(SRC, encoding='utf-8'))
    prov_names = {p['key']: p['province'] for p in d['provinces']}
    baskets = d['code_baskets']

    # 省 × 类别 -> [比值...]
    ratios = defaultdict(lambda: defaultdict(list))
    # 用于挑典型例子：省 × 类别 -> [(比值, 项目名, 本省价, 中位价, 单位)]
    cases = defaultdict(lambda: defaultdict(list))
    cat_items = defaultdict(int)

    used = 0
    step1 = 0
    used_names = set()
    for b in baskets:
        p = b.get('p') or {}
        vals = [v for v in p.values() if isinstance(v, (int, float)) and v > 0]
        if len(vals) < 5:
            continue
        med = statistics.median(vals)
        if med <= 0:
            continue
        if max(vals) / min(vals) > MAX_SPREAD:
            continue          # 同码不同内涵，剔除
        used += 1
        step1 += 1
        used_names.add(b.get('name') or '')
        cat = classify(b.get('name') or '', b.get('code') or '')
        cat_items[cat] += 1
        unit = b.get('umain') or ''
        for k, v in p.items():
            if not isinstance(v, (int, float)) or v <= 0:
                continue
            r = v / med
            if not (RATIO_LO <= r <= RATIO_HI):
                continue
            ratios[k][cat].append(r)
            cases[k][cat].append((r, b.get('name'), v, med, unit))

    # 同名项目补充：同码篮子只覆盖了部分项目，同名（≥5 省、价差≤3 倍）再补一遍，
    # 已由同码算过的项目名跳过，避免重复计权
    step2 = 0
    for b in d.get('name_baskets') or []:
        name = b.get('name') or ''
        if not name or name in used_names:
            continue
        p2 = b.get('p') or {}
        vals = [v for v in p2.values() if isinstance(v, (int, float)) and v > 0]
        if len(vals) < 5:
            continue
        med = statistics.median(vals)
        if med <= 0 or max(vals) / min(vals) > MAX_SPREAD:
            continue
        if b.get('mixed_unit') or (b.get('u') and len(set(v for v in b['u'].values() if v)) > 1):
            continue          # 同名但计量单位不同（次/天/小时）不比
        step2 += 1
        cat = classify(name, '')
        cat_items[cat] += 1
        unit = b.get('umain') or ''
        for k, v in p2.items():
            if not isinstance(v, (int, float)) or v <= 0:
                continue
            r = v / med
            if not (RATIO_LO <= r <= RATIO_HI):
                continue
            ratios[k][cat].append(r)
            cases[k][cat].append((r, name, v, med, unit))

    out = {'meta': {
        'title': '各省「什么便宜、什么贵」画像',
        'method': '同类项目本省价 ÷ 全国中位价的几何平均 ×100；100 = 全国中位，85 = 比全国便宜 15%',
        'baskets_used': used,
        'baskets_code': step1,
        'baskets_name': step2,
        'min_samples': MIN_SAMPLES,
        'index_guard': {'max_spread': MAX_SPREAD},
        'note': '只统计同国家码、省际价差 3 倍以内的可比项目，不代表该省全部项目',
    }, 'categories': {c: {'label': lbl, 'items': cat_items.get(c, 0)} for c, lbl, _ in RULES},
        'provinces': {}}

    for k, per_cat in ratios.items():
        cats = []
        for cat, rs in per_cat.items():
            if len(rs) < MIN_SAMPLES:
                continue
            cats.append({'cat': cat, 'n': len(rs), 'idx': round(geo_mean(rs) * 100, 1)})
        cats.sort(key=lambda x: x['idx'])
        if not cats:
            continue
        cats_eff = [c for c in cats if c['cat'] != '其他']
        # 只报「看得出差别」的类别，差 3 个点以内算持平，不硬凑
        cheap = [c for c in cats_eff if c['idx'] <= 97][:2]
        dear = [c for c in cats_eff[::-1] if c['idx'] >= 103][:2]

        def examples(cat, cheap_side):
            lst = cases[k].get(cat) or []
            if cheap_side:
                lst = sorted(lst, key=lambda x: (x[0], -x[2]))
            else:
                lst = sorted(lst, key=lambda x: (-x[0], -x[2]))
            picked, seen = [], set()
            for r, name, v, med, unit in lst:
                if name in seen:
                    continue
                if v < 30 or v > 1500:
                    continue
                if not (0.5 <= r <= 2.0):
                    continue
                if abs(r - 1) < 0.12:      # 和全国中位几乎一样，举了也没信息量
                    continue
                if SENSITIVE.search(name or ''):
                    continue
                seen.add(name)
                picked.append({'name': name, 'price': v, 'median': round(med, 1),
                               'unit': unit, 'ratio': round(r, 2)})
                if len(picked) >= 2:
                    break
            return picked

        for c in cheap:
            c['examples'] = examples(c['cat'], True)
        for c in dear:
            c['examples'] = examples(c['cat'], False)

        label = {c: lbl for c, lbl, _ in RULES}
        def phrase(c):
            lvl = c['idx']
            gap = abs(lvl - 100)
            return {'cat': c['cat'], 'label': label.get(c['cat'], c['cat']),
                    'idx': c['idx'], 'gap': round(gap, 1), 'examples': c['examples']}

        out['provinces'][k] = {
            'name': prov_names.get(k, k),
            'cats': [c for c in cats if c['cat'] != '其他'],
            'cheap': [phrase(c) for c in cheap],
            'dear': [phrase(c) for c in dear],
            # 相对最便宜 / 最贵的两个类别（不管比全国贵还是便宜），用于「全省普遍偏贵」时的补充说明
            'low': [{'cat': c['cat'], 'label': {x: l for x, l, _ in RULES}.get(c['cat'], c['cat']), 'idx': c['idx']}
                    for c in cats_eff[:2]] if False else [{'cat': c['cat'], 'label': {x: l for x, l, _ in RULES}.get(c['cat'], c['cat']), 'idx': c['idx']} for c in [x for x in cats if x['cat'] != '其他'][:2]],
            'high': [{'cat': c['cat'], 'label': {x: l for x, l, _ in RULES}.get(c['cat'], c['cat']), 'idx': c['idx']} for c in [x for x in cats if x['cat'] != '其他'][::-1][:2]],
        }

    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('篮子使用', used, '省', len(out['provinces']))
    for k in list(out['provinces'])[:3]:
        p = out['provinces'][k]
        print(k, p['name'], '便宜', [(c['label'], c['idx']) for c in p['cheap']],
              '贵', [(c['label'], c['idx']) for c in p['dear']])
    print('分类样本', dict(sorted(cat_items.items(), key=lambda x: -x[1])))


if __name__ == '__main__':
    main()
