/* 页面编排：加载指数与省界、驱动地图、排名、时间轴、明细表 */
(function () {
  'use strict';

  var state = {
    indexData: null,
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

  /* ---------------- 排名榜 ---------------- */
  function renderRank() {
    var data = state.indexData.provinces;
    var measured = data.filter(function (p) { return p.measured; }).slice()
      .sort(function (a, b) {
        if (!!a.low_sample !== !!b.low_sample) return a.low_sample ? 1 : -1;
        return valueOf(a) - valueOf(b);
      });
    var est = data.filter(function (p) { return !p.measured && p.index != null; }).slice()
      .sort(function (a, b) { return valueOf(a) - valueOf(b); });

    var rankedN = measured.filter(function (p) { return p.rank; }).length;
    $('rankSub').textContent = '共 ' + measured.length + ' 个省份有可比报价 · ' + rankedN + ' 个进入排名'
      + (state.year === 2026 ? '' : ' · ' + state.year + ' 推演');

    var html = measured.map(function (p, i) {
      var v = valueOf(p);
      var w = Math.max(6, Math.min(100, v));
      var no = p.rank ? p.rank : '·';
      var tag = p.low_sample
        ? '<span class="tag">样本不足</span>'
        : (p.solo_basis ? '<span class="tag">无同口径省份</span>' : '');
      return '<li class="rank-item' + (p.low_sample ? ' est' : '') + '" data-name="' + p.province + '" data-measured="1">' +
        '<span class="no">' + no + '</span>' +
        '<span class="nm">' + p.province + tag + '</span>' +
        '<span class="val" style="color:' + colorOf(v) + '">' + fmt(v) + '</span>' +
        '<span class="bar"><i style="width:' + w + '%;background:' + colorOf(v) + '"></i></span>' +
        '</li>';
    }).join('');

    if (state.estimate) {
      html += est.map(function (p) {
        return '<li class="rank-item est" data-name="' + p.province + '" data-measured="0">' +
          '<span class="no">·</span>' +
          '<span class="nm">' + p.province + '<span class="tag">估算</span></span>' +
          '<span class="val">' + fmt(p.index) + '</span>' +
          '<span class="bar"><i style="width:' + Math.max(6, Math.min(100, p.index)) + '%;background:#7d8fa8"></i></span>' +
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
  function showTip(d, x, y, pinned) {
    if (!d) return;
    var idx = d.index;
    if (d.measured && d.history && d.history[String(state.year)] != null) idx = d.history[String(state.year)];
    var yearTag = d.measured
      ? (state.year === 2026 ? '实测' : '推演')
      : (state.year === 2026 ? '估算' : '推演·估算');

    var rows = '';
    if (d.measured) {
      rows += '<div class="row">对比全国均价 <b>' + (d.vs_national_pct > 0 ? '+' : '') + fmt(d.vs_national_pct) + '%</b></div>';
      rows += '<div class="row">可比品种 <b>' + (d.comparable_items || 0) + '</b></div>';
      rows += '<div class="row">记录数 <b>' + d.records + '</b></div>';
      if (d.price_basis) rows += '<div class="row">数据口径 <b>' + d.price_basis + '</b></div>';
      rows += '<div class="row">数据可信度 <b>' + fmt(d.confidence) + '</b></div>';
    } else {
      rows += '<div class="row">采集记录 <b>0</b></div>';
      rows += '<div class="row">估算依据 <b>' + (d.estimate_basis || '—') + '</b></div>';
    }
    var hint = d.measured
      ? (d.solo_basis
        ? '该省数据口径（' + (d.price_basis || '') + '）暂无第二个省份，价格水平按中位 50 处理，不参与排名'
        : (d.low_sample
          ? '可比篮子只有 ' + d.comparable_items + ' 个，样本不足，未进正式排名（指数已向 50 收缩）'
          : '压力指数 ' + fmt(d.index) + '；在 ' + state.indexData.ranked_count + ' 个已入排名省份中排第 ' + d.rank + '（越靠前越「夯」）'))
      : '未采集到该省可比报价，数值为参考估算，不计入排名';

    tipEl.innerHTML =
      '<h3><span>' + d.province + '</span><span style="color:' + colorOf(idx) + '">' + yearTag + '</span></h3>' +
      '<div class="big" style="color:' + colorOf(idx) + '">' + fmt(idx) + '</div>' +
      rows +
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

  function hideTip() { tipEl.classList.remove('show'); }

  /* ---------------- 时间轴 ---------------- */
  function renderTimeline() {
    var years = state.indexData.years;
    state.years = years;
    $('yearSlider').max = String(years.length - 1);
    $('yearSlider').value = String(years.length - 1);
    $('ticks').innerHTML = years.map(function (y, i) {
      return '<span data-i="' + i + '">' + y.year + '</span>';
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

  /* ---------------- 口径弹窗 ---------------- */
  $('btnMethod').addEventListener('click', function () {
    var d = state.indexData;
    if (!d) return;
    var w = d.weights;
    $('methodBody').innerHTML =
      '<p>本页把全省药价压缩成一个 <b>0—100 的压力指数</b>：数值越低越「夯」（相对便宜、价差小、集采覆盖广），越高越「拉」。地图柱高与颜色都按这个指数映射，颜色从绿到红。</p>' +
      '<h3>指数怎么来</h3><ol>' + d.method.map(function (m) { return '<li>' + m + '</li>'; }).join('') + '</ol>' +
      '<h3>当前权重</h3><p>价格水平 ' + Math.round(w.price_score * 100) + '% ＋ 价格分散度 ' + Math.round(w.dispersion * 100) + '% ＋ 集采覆盖缺口 ' + Math.round(w.coverage_gap * 100) + '%</p>' +
      '<h3>数据规模</h3><p>收录 ' + d.total_records + ' 条记录，其中药品 ' + d.drug_records + ' 条；可用于跨省比较的品种组合 ' + d.comparable_baskets + ' 个；有实测排名的省份 ' + d.ranked_count + ' 个。</p>' +
      '<h3>时间轴</h3><p>只有 <b>' + d.years[d.years.length - 1].year + '</b> 年有实测数据（且仅覆盖已采集省份）。1980—2020 为按政策阶段做的模型推演，用于观察趋势，不能当作历史价格引用。</p>' +
      '<div class="warn">注意：跨省可比样本主要来自药品集采中选价，不等于你在药店或医院实际支付的零售价；未采集省份一律标记为估算，不参与正式排名。本页不构成购药建议。</div>';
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
    fetch('china-provinces.json').then(function (r) { if (!r.ok) throw new Error('china-provinces.json ' + r.status); return r.json(); })
  ]).then(function (res) {
    state.indexData = res[0];
    renderRank();
    renderTimeline();
    updateColumns();
    state.map = window.ChinaPriceMap.create({
      canvas: $('gl'),
      labels: $('labels'),
      geojson: res[1],
      data: state.indexData.provinces,
      showEstimate: state.estimate,
      theme: state.theme,
      onHover: function (d, name, x, y) { showTip(d, x, y, false); },
      onMove: function (x, y) { moveTip(x, y); },
      onLeave: function () { hideTip(); },
      onSelect: function (d, name) {
        Array.prototype.forEach.call(document.querySelectorAll('.rank-item'), function (x) {
          x.classList.toggle('active', x.dataset.name === name);
        });
        state.map.setHighlight(name);
      }
    });
    state.map.setYear(state.year);

    // 支持 ?year=1990 直接定位年代、?view=table 直接展开明细
    var params = new URLSearchParams(location.search);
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
