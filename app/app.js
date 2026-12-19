/* 页面编排：加载指数与省界、驱动地图、排名、时间轴、明细表 */
(function () {
  'use strict';

  var state = {
    indexData: null,
    overview: null,
    ovBy: null,
    mode: 'all',
    map: null,
    years: [],
    year: 2026,
    estimate: false,
    theme: document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light',
    rows: null,
    rowsLoading: false,
    list: [],
    limit: 300,
    visibleCols: new Set()
  };

  var PAGE = 300;
  var PRICE_TYPE_HELP = {
    '集采中选价': '国家或联盟药品集中带量采购的中选价格。公立医院通常按此价零差率销售，药店售价可能不同。',
    '中选价': '药品集中采购中选价格，含义同「集采中选价」。',
    '零售价': '医疗机构或药店对外公示的实际销售价格。',
    '平台页面价': '互联网药店商品页展示价，随促销、多盒装变化；处方药需凭处方购买。',
    '政府指导价': '政府制定的医疗服务项目价格标准，公立医疗机构按此执行。'
  };
  var $ = function (id) { return document.getElementById(id); };

  function fmt(x, d) {
    if (x == null || isNaN(x)) return '—';
    return Number(x).toFixed(d == null ? 1 : d);
  }

  function colorOf(index) {
    var D = window.ChinaPriceMap.DOMAIN;
    var t = Math.max(0, Math.min(1, (index - D[0]) / (D[1] - D[0])));
    var c = window.ChinaPriceMap.rampColor(t);
    return '#' + c.getHexString();
  }

  function valueOf(p) {
    if (p.measured && p.history && p.history[String(state.year)] != null) return p.history[String(state.year)];
    return p.index;
  }

  /* ---------------- 口径：综合 / 医疗服务 / 药品 ---------------- */
  var MODE_NAME = { all: '综合（医疗＋药品）', med: '医疗服务项目', drug: '药品限价/挂网价' };

  function ovOf(p) { return state.ovBy ? state.ovBy[p.province] : null; }

  function applyMode(mode, silent) {
    state.mode = mode;
    var ov = state.overview;
    if (ov && ov.meta && ov.meta.domain) {
      window.ChinaPriceMap.DOMAIN[0] = ov.meta.domain[0];
      window.ChinaPriceMap.DOMAIN[1] = ov.meta.domain[1];
    }
    state.indexData.provinces.forEach(function (p) {
      var o = ovOf(p);
      if (!o) return;
      var v = o[mode];
      p.index = v;
      p.measured = v != null;
      p.history = (o.history && o.history[mode]) || {};
      p.vs_national_pct = v == null ? null : v - 100;
    });
    Array.prototype.forEach.call(document.querySelectorAll('.modes .mode'), function (b) {
      b.classList.toggle('on', b.dataset.mode === mode);
    });
    if (ov && ov.meta && ov.meta.domain) {
      var d0 = ov.meta.domain[0], d1 = ov.meta.domain[1];
      var sc = document.getElementById('legendScale');
      if (sc) {
        sc.innerHTML = '<span>' + Math.round(d0 + (d1 - d0) * 0.1) + '</span><span>' + Math.round((d0 + d1) / 2) +
          '</span><span>' + Math.round(d0 + (d1 - d0) * 0.9) + '</span>';
      }
    }
    if (state.map) { state.map.setYear(state.year); }
    if (state.indexData) renderRank();
    if (!silent) hideTip();
  }

  /* ---------------- 排名榜 ---------------- */
  function renderRank() {
    var data = state.indexData.provinces;
    var measured = data.filter(function (p) { return p.measured; }).slice()
      .sort(function (a, b) { return valueOf(a) - valueOf(b); });
    var est = data.filter(function (p) { return !p.measured && ovOf(p); }).slice()
      .sort(function (a, b) { return valueOf(a) - valueOf(b); });

    $('rankSub').textContent = MODE_NAME[state.mode] + ' · 共 ' + measured.length + ' 个省份有数据'
      + (state.year === 2026 ? '' : ' · ' + state.year + ' 推演');

    var html = measured.map(function (p, i) {
      var v = valueOf(p);
      var w = Math.max(6, Math.min(100, v));
      var o = ovOf(p);
      var tag = '';
      if (o) {
        if (state.mode === 'all' && o.med != null && o.drug == null) tag = '<span class="tag">仅医疗</span>';
        else if (state.mode === 'all' && o.drug != null && o.med == null) tag = '<span class="tag">仅药品</span>';
        else if (state.mode === 'drug' && o.drug_low_sample) tag = '<span class="tag">样本少</span>';
      }
      return '<li class="rank-item" data-name="' + p.province + '" data-measured="1">' +
        '<span class="no">' + (i + 1) + '</span>' +
        '<span class="nm">' + p.province + tag + '</span>' +
        '<span class="val" style="color:' + colorOf(v) + '">' + fmt(v) + '</span>' +
        '<span class="bar"><i style="width:' + w + '%;background:' + colorOf(v) + '"></i></span>' +
        '</li>';
    }).join('');

    if (state.estimate) {
      html += est.map(function (p) {
        var v = valueOf(p);
        return '<li class="rank-item est" data-name="' + p.province + '" data-measured="0">' +
          '<span class="no">·</span>' +
          '<span class="nm">' + p.province + '<span class="tag">缺数据</span></span>' +
          '<span class="val">' + fmt(v) + '</span>' +
          '<span class="bar"><i style="width:' + Math.max(6, Math.min(100, v)) + '%;background:#7d8fa8"></i></span>' +
          '</li>';
      }).join('');
    }
    $('rankList').innerHTML = html;
  }

  $('rankList').addEventListener('click', function (e) {
    var li = e.target.closest('.rank-item');
    if (!li) return;
    var name = li.dataset.name;
    Array.prototype.forEach.call(document.querySelectorAll('.rank-item'), function (x) {
      x.classList.toggle('active', x === li);
    });
    if (state.map) {
      state.map.focus(name);
      state.map.setHighlight(name);
      var d = state.indexData.provinces.filter(function (p) { return p.province === name; })[0];
      if (d && !$('drawer').classList.contains('open')) showTip(d, window.innerWidth * 0.5, window.innerHeight * 0.42, true);
    }
  });

  /* ---------------- 提示框 ---------------- */
  var tipEl = $('tip');
  // 价格去掉无意义的小数尾巴：180.0 -> 180，82.5 -> 82.5
  function fmtP(v) {
    if (v == null) return '—';
    var n = Number(v);
    if (!isFinite(n)) return '—';
    return (Math.abs(n - Math.round(n)) < 0.05) ? String(Math.round(n)) : n.toFixed(1);
  }

  function profileOf(provName) {
    if (!state.profile) return null;
    if (state.provKeyByName && state.provKeyByName[provName]) return state.profile[state.provKeyByName[provName]] || null;
    var hit = null;
    Object.keys(state.profile).forEach(function (k) {
      if (state.profile[k].name === provName) hit = state.profile[k];
    });
    return hit;
  }

  // 「这省干什么便宜、干什么贵」——鼠标碰上去就能看到
  function profileHtml(provName) {
    var pf = profileOf(provName);
    if (!pf) return '';
    function cls(idx) { return idx < 100 ? 'down' : 'up'; }
    function line(tag, arr) {
      if (!arr || !arr.length) return '';
      var txt = arr.map(function (c) {
        return c.label + ' <i' + (c.idx < 100 ? ' class="down"' : ' class="up"') + '>' + fmt(c.idx) + '</i>';
      }).join('、');
      return '<div class="pc-line"><b class="t ' + tag + '">' + (tag === 'down' ? '便宜' : '贵') + '</b><span>' + txt + '</span></div>';
    }
    var out = '<div class="pc">';
    if (pf.cheap && pf.cheap.length) {
      out += line('down', pf.cheap);
    } else if (pf.low && pf.low.length) {
      var lo = pf.low[0];
      var txt = lo.idx <= 100
        ? '没有明显便宜的项目类别，最便宜的 ' + lo.label + ' 也就是持平（<i>' + fmt(lo.idx) + '</i>）'
        : '医疗项目整体偏贵，没有便宜的类别；最便宜的是 ' + lo.label + ' <i>' + fmt(lo.idx) + '</i>';
      out += '<div class="pc-line"><b class="t flat">无便宜项</b><span>' + txt + '</span></div>';
    }
    if (pf.dear && pf.dear.length) out += line('up', pf.dear);

    // 挑一条最能说明问题的项目当例子（优先贵的，冲击力更强）
    var eg = null;
    (pf.dear || []).concat(pf.cheap || []).forEach(function (c) {
      if (eg || !c.examples || !c.examples.length) return;
      eg = c.examples[0];
    });
    if (eg) {
      var unit = eg.unit ? ' 元/' + eg.unit : ' 元';
      out += '<div class="pc-eg">例：' + eg.name + ' <b>' + fmtP(eg.price) + unit + '</b>，全国中位 ' + fmtP(eg.median) + unit + '</div>';
    }
    out += '</div>';
    return out;
  }

  function showTip(d, x, y, pinned) {
    if (!d) return;
    var idx = d.index;
    if (d.measured && d.history && d.history[String(state.year)] != null) idx = d.history[String(state.year)];
    var yearTag = state.year === 2026 ? '实测' : '推演';
    var o = ovOf(d);

    var rows = '';
    if (o) {
      rows += '<div class="row">医疗服务 <b>' + (o.med == null ? '无数据' : fmt(o.med)) + '</b>' +
        (o.med_baskets ? '（' + o.med_baskets + ' 项可比）' : '') + '</div>';
      rows += '<div class="row">药品 <b>' + (o.drug == null ? '无公开价' : fmt(o.drug)) + '</b>' +
        (o.drug_records ? '（' + o.drug_records + ' 条）' : '') + '</div>';
    } else {
      rows += '<div class="row">记录数 <b>' + d.records + '</b></div>';
    }
    var pfh = profileOf(d.province);
    var hint = '100＝全国中位，越低越「夯」。';
    if (o && o.basis_note) hint += '本省口径：' + o.basis_note + '。';
    if (pfh && pfh.cats && pfh.cats.length) {
      var n = pfh.cats.map(function (c) { return c.n; }).reduce(function (a, b) { return a + b; }, 0);
      hint += '分类样本 ' + n + ' 项。';
    }
    if (state.year !== 2026) hint += '历史年份为模型推演，不是历史价。';

    tipEl.innerHTML =
      '<h3><span>' + d.province + '</span><span style="color:' + colorOf(idx) + '">' + yearTag + '</span></h3>' +
      '<div class="big" style="color:' + colorOf(idx) + '">' + fmt(idx) + '</div>' +
      rows +
      profileHtml(d.province) +
      '<div class="hint">' + hint + '</div>';
    tipEl.classList.add('show');
    tipEl.dataset.pinned = pinned ? '1' : '0';
    moveTip(x, y);
  }

  function moveTip(x, y) {
    var w = tipEl.offsetWidth, h = tipEl.offsetHeight;
    var left = x + 18, top = y + 16;
    if (left + w > window.innerWidth - 12) left = x - w - 18;
    if (top + h > window.innerHeight - 12) top = y - h - 16;
    tipEl.style.left = Math.max(12, left) + 'px';
    tipEl.style.top = Math.max(12, top) + 'px';
  }

  function hideTip() {
    // 点按钉住的提示不要被一次 pointerleave / 鼠标划过就清掉，否则手机上点了看不见
    if (tipEl.dataset.pinned === '1') return;
    tipEl.classList.remove('show');
  }

  // 重新按下地图时先解除钉住，方便拖动和继续选别的省
  (function () {
    var cv = $('gl');
    if (cv) cv.addEventListener('pointerdown', function () { tipEl.dataset.pinned = '0'; }, { passive: true });
  })();

  /* ---------------- 时间轴 ---------------- */
  function renderTimeline() {
    // 时间轴优先用 overview.json 逐年表（1980—2026 共 47 档，锚点之间线性插值），
    // 只有拿不到时才退回 index.json 的 6 个政策节点。
    var ov = state.overview;
    var years = (ov && ov.years && ov.years.length > 1) ? ov.years : state.indexData.years;
    state.years = years;
    $('yearSlider').max = String(years.length - 1);
    $('yearSlider').value = String(years.length - 1);
    // 逐年 47 档：刻度只画「逢 5」和首尾年份（11 个），否则一行挤不下、会被裁掉
    $('ticks').innerHTML = years.filter(function (y, i) {
      return (y.year % 5 === 0) || i === 0 || i === years.length - 1;
    }).map(function (y) {
      return '<span data-i="' + years.indexOf(y) + '">' + y.year + '</span>';
    }).join('');
    setYearIndex(years.length - 1, false);
  }

  function setYearIndex(i, animate) {
    var years = state.years;
    i = Math.max(0, Math.min(years.length - 1, i));
    var y = years[i];
    if (tipEl.dataset.pinned === '1') {
      tipEl.classList.remove('show');
      tipEl.dataset.pinned = '0';
    }
    state.year = y.year;
    $('yearSlider').value = String(i);
    $('yearLabel').textContent = y.year;
    $('eraLabel').textContent = y.label;
    $('eraNote').textContent = y.note;
    $('yearBadge').textContent = y.measured ? '实测数据' : '模型推演 · 非实测';
    Array.prototype.forEach.call($('ticks').children, function (s, k) {
      s.classList.toggle('on', k === i);
    });
    if (state.map) state.map.setYear(y.year);
    if (state.indexData) renderRank();
    hideTip();
  }

  $('yearSlider').addEventListener('input', function (e) {
    stopPlay();
    setYearIndex(Number(e.target.value), true);
  });

  $('ticks').addEventListener('click', function (e) {
    var s = e.target.closest('span[data-i]');
    if (!s) return;
    stopPlay();
    setYearIndex(Number(s.dataset.i), true);
  });

  var playTimer = null;
  function stopPlay() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    $('playBtn').classList.remove('playing');
    $('playBtn').textContent = '▶';
  }
  function startPlay() {
    $('playBtn').classList.add('playing');
    $('playBtn').textContent = '❚❚';
    playTimer = setInterval(function () {
      var i = Number($('yearSlider').value);
      setYearIndex((i + 1) % state.years.length, true);
    }, 2200);
  }
  $('playBtn').addEventListener('click', function () {
    if (playTimer) stopPlay(); else startPlay();
  });

  /* ---------------- 明细表 ---------------- */
  function fillSelect(sel, vals) {
    vals.forEach(function (v) {
      var o = document.createElement('option');
      o.value = v; o.textContent = v;
      sel.appendChild(o);
    });
  }

  function cell(row, key, cls) {
    var td = document.createElement('td');
    if (cls) td.className = cls;
    td.textContent = row[key] == null ? '' : row[key];
    return td;
  }

  function drugNameCell(r) {
    var td = document.createElement('td');
    var n = document.createElement('div');
    if (r.wiki_url) {
      var a = document.createElement('a');
      a.href = r.wiki_url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = r.name;
      a.title = r.wiki_direct ? '维基百科：' + (r.wiki_title || r.name) : '在维基百科搜索：' + (r.wiki_title || r.name);
      n.appendChild(a);
    } else {
      n.textContent = r.name;
    }
    td.appendChild(n);
    var m = document.createElement('div');
    m.className = 'muted';
    m.textContent = '通用名：' + (r.generic_name || '—');
    td.appendChild(m);
    return td;
  }

  function updateColumns() {
    document.querySelectorAll('th[data-col]').forEach(function (th) {
      var col = th.dataset.col;
      th.classList.toggle('col-hidden', ['code', 'city', 'captured_at', 'note'].indexOf(col) >= 0 && !state.visibleCols.has(col));
    });
    document.querySelectorAll('.col-toggle').forEach(function (btn) {
      var on = state.visibleCols.has(btn.dataset.col);
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    try { localStorage.setItem('jjcyj_cols', JSON.stringify(Array.from(state.visibleCols))); } catch (e) {}
  }

  function renderTable() {
    if (!state.rows) return;
    var q = ($('q').value || '').trim().toLowerCase();
    var pv = $('fProv').value, cv = $('fChannel').value, tv = $('fType').value;
    state.list = state.rows.filter(function (r) {
      if (pv && r.province !== pv) return false;
      if (cv && r.channel !== cv) return false;
      if (tv && r.price_type !== tv) return false;
      if (!q) return true;
      return [r.name, r.generic_name, r.spec, r.manufacturer, r.province, r.city, r.channel, r.price_type, r.note]
        .join(' ').toLowerCase().indexOf(q) >= 0;
    }).sort(function (a, b) {
      return a.price - b.price || String(a.name).localeCompare(String(b.name), 'zh-CN');
    });
    state.limit = PAGE;
    $('empty').style.display = state.list.length ? 'none' : 'block';
    $('count').textContent = '匹配 ' + state.list.length + ' 条 / 共收录 ' + state.rows.length + ' 条';
    paintRows();
  }

  function paintRows() {
    var tbody = $('tbody');
    tbody.textContent = '';
    var frag = document.createDocumentFragment();
    state.list.slice(0, state.limit).forEach(function (r) {
      var tr = document.createElement('tr');
      tr.appendChild(drugNameCell(r));
      if (state.visibleCols.has('code')) {
        var c = document.createElement('td');
        c.className = 'code';
        c.textContent = r.code || '—';
        tr.appendChild(c);
      }
      tr.appendChild(cell(r, 'spec'));
      tr.appendChild(cell(r, 'province'));
      if (state.visibleCols.has('city')) tr.appendChild(cell(r, 'city'));
      tr.appendChild(cell(r, 'channel'));
      var pt = cell(r, 'price_type');
      if (PRICE_TYPE_HELP[r.price_type]) {
        pt.className = 'has-tip';
        pt.title = PRICE_TYPE_HELP[r.price_type];
      }
      tr.appendChild(pt);
      var pc = document.createElement('td');
      pc.className = 'price';
      pc.textContent = '¥' + Number(r.price).toFixed(2) + ' / ' + (r.unit || '');
      tr.appendChild(pc);
      var cs = document.createElement('td');
      if (r.source_url) {
        var a = document.createElement('a');
        a.href = r.source_url; a.target = '_blank'; a.rel = 'noopener noreferrer';
        a.textContent = r.source || '来源链接';
        cs.appendChild(a);
      } else {
        cs.textContent = r.source || '';
      }
      tr.appendChild(cs);
      if (state.visibleCols.has('captured_at')) tr.appendChild(cell(r, 'captured_at'));
      if (state.visibleCols.has('note')) tr.appendChild(cell(r, 'note'));
      frag.appendChild(tr);
    });
    tbody.appendChild(frag);
    var btn = $('loadMore');
    btn.style.display = state.limit < state.list.length ? 'inline-block' : 'none';
    btn.textContent = '加载更多（已显示 ' + Math.min(state.limit, state.list.length) + ' / ' + state.list.length + '）';
  }

  function loadRows() {
    if (state.rows || state.rowsLoading) return;
    state.rowsLoading = true;
    $('loading').style.display = 'block';
    Promise.all([
      fetch('data/prices.json').then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }),
      fetch('data/extra_prices.json')
        .then(function (r) { return r.ok ? r.json() : []; })
        .catch(function () { return []; })
    ])
      .then(function (res) {
        var d = res[0];
        var extra = res[1];
        var extraItems = (extra && (extra.items || extra)) || [];
        if (extraItems.length) d = d.concat(extraItems);
        state.rows = d;
        state.rowsLoading = false;
        $('loading').style.display = 'none';
        fillSelect($('fChannel'), Array.from(new Set(d.map(function (r) { return r.channel; }).filter(Boolean))));
        fillSelect($('fType'), Array.from(new Set(d.map(function (r) { return r.price_type; }).filter(Boolean))));
        fillSelect($('fProv'), Array.from(new Set(d.map(function (r) { return r.province; }).filter(Boolean))));
        renderTable();
      })
      .catch(function (err) {
        state.rowsLoading = false;
        $('loading').textContent = '价格数据加载失败：' + err.message;
      });
  }

  function openDrawer() {
    tipEl.classList.remove('show');
    tipEl.dataset.pinned = '0';
    $('drawer').classList.add('open');
    $('drawer').setAttribute('aria-hidden', 'false');
    loadRows();
  }
  function closeDrawer() {
    $('drawer').classList.remove('open');
    $('drawer').setAttribute('aria-hidden', 'true');
  }

  ['q', 'fProv', 'fChannel', 'fType'].forEach(function (id) {
    $(id).addEventListener('input', renderTable);
    $(id).addEventListener('change', renderTable);
  });
  $('loadMore').addEventListener('click', function () {
    state.limit += PAGE;
    paintRows();
  });
  document.querySelectorAll('.col-toggle').forEach(function (b) {
    b.addEventListener('click', function () {
      var col = b.dataset.col;
      if (state.visibleCols.has(col)) state.visibleCols.delete(col); else state.visibleCols.add(col);
      updateColumns();
      paintRows();
    });
  });

  $('btnTable').addEventListener('click', openDrawer);
  $('drawerClose').addEventListener('click', closeDrawer);
  $('btnRank').addEventListener('click', function () {
    var p = $('rankPanel');
    if (window.innerWidth <= 860) p.classList.toggle('open');
    else p.classList.toggle('hidden');
  });
  $('rankClose').addEventListener('click', function () {
    $('rankPanel').classList.remove('open');
    $('rankPanel').classList.add('hidden');
  });
  $('toggleEstimate').addEventListener('change', function (e) {
    state.estimate = e.target.checked;
    renderRank();
    if (state.map) state.map.setEstimate(state.estimate);
    hideTip();
  });

  /* ---------------- 口径切换 ---------------- */
  Array.prototype.forEach.call(document.querySelectorAll('.modes .mode'), function (b) {
    b.addEventListener('click', function () {
      if (!state.overview) return;
      applyMode(b.dataset.mode);
      var q = new URLSearchParams(location.search);
      q.set('mode', b.dataset.mode);
      try { history.replaceState(null, '', location.pathname + '?' + q.toString()); } catch (e) {}
    });
  });

  /* ---------------- 口径弹窗 ---------------- */
  $('btnMethod').addEventListener('click', function () {
    var d = state.indexData;
    if (!d) return;
    var ov = state.overview;
    if (ov && ov.meta) {
      var m = ov.meta;
      $('methodBody').innerHTML =
        '<p>本页把全国各省的 <b>医疗费用</b>压缩成一个 <b>「100 ＝ 全国中位」的水平值</b>：医疗服务项目价 + 药品（挂网价/集采中选价/医保支付标准）。' +
        '数值越低越「夯」（相对便宜），越高越「拉」。地图柱高与颜色都按这个数映射，绿→黄→红。当前口径：<b>' + MODE_NAME[state.mode] + '</b>。</p>' +
        '<h3>两边各是什么</h3><ul>' +
        '<li><b>医疗服务</b>（' + m.med_provinces + ' 省 / ' + (m.medical_items || 0).toLocaleString() + ' 条项目，' +
        (m.medical_priced || 0).toLocaleString() + ' 条带价格）：挂号、诊查、护理、检查、手术等项目的省级最高限价，同码同名比价。</li>' +
        '<li><b>药品</b>（' + m.drug_provinces + ' 省 / ' + (m.drug_records || 0).toLocaleString() + ' 条记录）：省级挂网价、集采中选价、医保支付标准，折算到最小制剂单位后跨省比价。</li>' +
        '</ul>' +
        '<h3>怎么合成</h3><p>医疗与药品各占一半，几何平均：<b>100 × √(医疗/100 × 药品/100)</b>。某省缺一侧数据时只显示有数据的那一侧（地图提示里标「仅医疗 / 仅药品」），不猜测、不插值。</p>' +
        '<h3>口径细节</h3><ol>' + (m.method || []).map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ol>' +
        '<h3>时间轴</h3><p>只有 <b>2026</b> 是实测。1980—2020 的药品部分是按政策阶段做的<b>模型推演</b>；医疗服务没有公开历史价，按现状水平代入，所以历史曲线只反映药品侧的相对变化，<b>不能当历史价格引用</b>。</p>' +
        '<h3>为什么山东最贵／怎么复核</h3>' +
        '<p>山东是<b>结构性偏贵</b>，不是解析错误：①手术治疗类（国家码 0133）同码项目中位价高出全国约 <b>23%</b>，综合诊查类（0112）高约 <b>18%</b>；②但基础项目反而不贵，例如阑尾切除术山东 2400 元 vs 北京 1560 元属偏贵，而吸痰护理山东 10 元 vs 浙江 30 元、经胃镜食管静脉曲张治疗山东 960 元 vs 黑龙江 2160 元反而更便宜；③原先把国家码合并了多个旧子项、山东按整包报价的篮子（如「上消化道内镜检查费」370 元 vs 其他省只报旧码「硬性食管镜」45 元）排除在指数外，共剔除 <b>' + ((m.index_guard && (m.index_guard.baskets_dropped_code != null ? m.index_guard.baskets_dropped_code : m.index_guard.baskets_dropped)) || 0).toLocaleString() + '</b> 个同码篮子（另有同名篮子 1,989 个同样剔除），山东指数因此从 139 回落到 ' +
        (function () { var o = state.ovBy && state.ovBy['山东']; return o && o.med != null ? o.med : ''; })() + '。</p>' +
        '<p>另外注意：山东、山西等省的<b>药品</b>可比篮子不足 5 个，未纳入药品侧，所以它们的「综合」实际只等于「医疗服务」那一侧（地图提示会标「仅医疗」），跨省对比请切到同一口径看。</p>' +
        '<h3>「什么便宜、什么贵」是怎么算的</h3>' +
        '<p>鼠标（手机上是手指）点到某个省，会弹出该省的分项画像。做法是：把同一个国家码的项目跨省比价，取各省中位价当基准，' +
        '把「本省价 ÷ 全国中位」按<b>项目类别</b>做几何平均 ×100 —— 例：某省「做检查」这一类 <b>90</b>，表示这类项目整体比全国中位便宜 10%；' +
        '<b>129</b> 表示贵 29%。类别按项目名归并：做检查（化验/CT/核磁/B超）、开刀做手术、住院护理打针、挂号诊查、针灸推拿、看牙、生娃、麻醉、透析、康复、心理。</p>' +
        '<p>只有<b>可比项目满 8 个</b>的类别才下结论，差 3 个点以内算持平不列出；一个类别都没有低于 97 的，就直接写「没有便宜的类别」，不硬凑。' +
        '举例项目只用 30—1500 元、价差 12% 以上的常见项目，太贵的特大手术同名不同内涵，容易误读，不拿来做例子。</p>' +
        '<div class="warn">数据均来自省级医保局/招采平台公开页面，未公开的省份不做编造。跨省比较受各省公布口径（省属/三级/全省基准）影响，结论看量级不看小数点。本页不构成就医购药建议。</div>';
    } else {
      var w = d.weights;
      $('methodBody').innerHTML =
        '<p>本页把全省药价压缩成一个 <b>0—100 的压力指数</b>：数值越低越「夯」，越高越「拉」。</p>' +
        '<h3>当前权重</h3><p>价格水平 ' + Math.round(w.price_score * 100) + '% ＋ 价格分散度 ' + Math.round(w.dispersion * 100) + '% ＋ 集采覆盖缺口 ' + Math.round(w.coverage_gap * 100) + '%</p>' +
        '<h3>数据规模</h3><p>收录 ' + d.total_records + ' 条记录，其中药品 ' + d.drug_records + ' 条。</p>';
    }
    $('methodModal').classList.add('open');
  });
  $('methodClose').addEventListener('click', function () { $('methodModal').classList.remove('open'); });
  $('methodModal').addEventListener('click', function (e) {
    if (e.target === $('methodModal')) $('methodModal').classList.remove('open');
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      $('methodModal').classList.remove('open');
      closeDrawer();
    }
    if (e.key === 'ArrowRight') { stopPlay(); setYearIndex(Number($('yearSlider').value) + 1, true); }
    if (e.key === 'ArrowLeft') { stopPlay(); setYearIndex(Number($('yearSlider').value) - 1, true); }
  });

  /* ---------------- 明暗主题 ---------------- */
  function reflectTheme() {
    var dark = state.theme === 'dark';
    $('themeBtn').textContent = dark ? '☀ 亮色' : '🌙 暗色';
    $('themeBtn').setAttribute('aria-pressed', dark ? 'true' : 'false');
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', dark ? '#070b12' : '#eef3fa');
  }
  function applyTheme(t, persist) {
    state.theme = t === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', state.theme);
    if (persist) { try { localStorage.setItem('jjcyj_theme', state.theme); } catch (e) {} }
    reflectTheme();
    if (state.map) state.map.setTheme(state.theme);
  }
  $('themeBtn').addEventListener('click', function () {
    applyTheme(state.theme === 'dark' ? 'light' : 'dark', true);
  });
  reflectTheme();

  /* ---------------- 启动 ---------------- */
  try {
    state.visibleCols = new Set(JSON.parse(localStorage.getItem('jjcyj_cols') || '[]'));
  } catch (e) { state.visibleCols = new Set(); }

  Promise.all([
    fetch('data/index.json').then(function (r) { if (!r.ok) throw new Error('index.json ' + r.status); return r.json(); }),
    fetch('data/overview.json').then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }),
    fetch('china-provinces.json').then(function (r) { if (!r.ok) throw new Error('china-provinces.json ' + r.status); return r.json(); }),
    fetch('data/province_profile.json').then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
  ]).then(function (res) {
    state.indexData = res[0];
    state.overview = res[1];
    state.profile = (res[3] && res[3].provinces) ? res[3].provinces : null;
    if (state.indexData && state.indexData.prov) {
      state.provKeyByName = {};
      Object.keys(state.indexData.prov).forEach(function (k) { state.provKeyByName[state.indexData.prov[k]] = k; });
    }
    if (state.overview && state.overview.provinces) {
      state.ovBy = {};
      state.overview.provinces.forEach(function (p) { state.ovBy[p.province] = p; });
    }
    applyMode(state.mode, true);
    renderRank();
    renderTimeline();
    updateColumns();
    state.map = window.ChinaPriceMap.create({
      canvas: $('gl'),
      labels: $('labels'),
      geojson: res[2],
      data: state.indexData.provinces,
      showEstimate: state.estimate,
      theme: state.theme,
      onHover: function (d, name, x, y) {
        // 手机上刚点开的那条提示不要被随后的 pointerleave 顶掉
        if (window.innerWidth < 860 && tipEl.dataset.pinned === '1' && tipEl.classList.contains('show')) {
          moveTip(x, y);
          return;
        }
        showTip(d, x, y, false);
      },
      onMove: function (x, y) { moveTip(x, y); },
      onLeave: function () { hideTip(); },
      onSelect: function (d, name) {
        Array.prototype.forEach.call(document.querySelectorAll('.rank-item'), function (x) {
          x.classList.toggle('active', x.dataset.name === name);
        });
        state.map.setHighlight(name);
        // 手机上点一下就钉住介绍卡片（桌面靠悬停就够，不必挡地图）
        if (window.innerWidth < 860) showTip(d, window.innerWidth * 0.5, window.innerHeight * 0.44, true);
      }
    });
    state.map.setYear(state.year);

    // 支持 ?year=1990 直接定位年代、?view=table 直接展开明细、?mode=med 切换口径
    var params = new URLSearchParams(location.search);
    if (params.get('mode') && ['all', 'med', 'drug'].indexOf(params.get('mode')) >= 0) {
      applyMode(params.get('mode'));
    }
    if (params.get('year')) {
      var yi = state.years.findIndex(function (y) { return String(y.year) === params.get('year'); });
      if (yi >= 0) setYearIndex(yi, false);
    }
    if (params.get('view') === 'table') openDrawer();
    if (params.get('province')) {
      var pv = params.get('province');
      var pd = state.indexData.provinces.filter(function (p) { return p.province === pv; })[0];
      if (pd) {
        state.map.focus(pv);
        state.map.setHighlight(pv);
        if (params.get('view') !== 'table') showTip(pd, window.innerWidth * 0.62, window.innerHeight * 0.4, true);
      }
    }
    if (params.get('est') === '1') {
      $('toggleEstimate').checked = true;
      $('toggleEstimate').dispatchEvent(new Event('change'));
    }
  }).catch(function (err) {
    var n = document.createElement('div');
    n.style.cssText = 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:60;padding:18px 22px;border-radius:14px;background:rgba(120,20,20,.9);color:#fff;font-size:13px;max-width:420px;line-height:1.7';
    n.textContent = '页面数据加载失败：' + err.message;
    document.body.appendChild(n);
  });
})();
