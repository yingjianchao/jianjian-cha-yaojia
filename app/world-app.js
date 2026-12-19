/* 全球医疗费用地形图的前端逻辑 */
(function () {
  'use strict';

  var LOG_LO = 3, LOG_HI = 3000;
  var MODE_NAME = {
    che: '人均医疗支出',
    drug: '人均药品支出',
    oop: '个人自付占比',
    che_gdp: '卫生支出占 GDP'
  };
  var MODE_UNIT = {
    che: '美元/人（现价）',
    drug: 'PPP 美元/人',
    oop: '%（自付占卫生总费用）',
    che_gdp: '%（占 GDP）'
  };

  var state = { data: null, year: 2024, mode: 'che', years: [], map: null, theme: 'light' };
  var $ = function (id) { return document.getElementById(id); };
  var tipEl = $('tip');

  function logT(v) {
    if (v == null || v <= 0) return null;
    return (Math.log(v) - Math.log(LOG_LO)) / (Math.log(LOG_HI) - Math.log(LOG_LO));
  }
  function colorOf(v) {
    var t = logT(v);
    if (t == null) return '#5d6b80';
    var c = window.WorldPriceMap.rampColor(Math.max(0, Math.min(1, t)));
    return '#' + c.getHexString();
  }
  function fmt(v) {
    if (v == null) return '—';
    if (v >= 1000) return Math.round(v).toLocaleString();
    if (v >= 10) return v.toFixed(1).replace(/\.0$/, '');
    return v.toFixed(1);
  }

  /* ---------- 取某国某年的值 ---------- */
  function idxOf(c, y) {
    var h = c.index && c.index[state.mode];
    return h ? h[String(y)] : null;
  }
  function rawOf(c, y) {
    var h = c.history && c.history[state.mode];
    return h ? h[String(y)] : null;
  }

  /* ---------- 排名榜 ---------- */
  function renderRank() {
    var y = state.year;
    var rows = state.data.countries
      .map(function (c) { return { c: c, v: idxOf(c, y) }; })
      .filter(function (r) { return r.v != null; })
      .sort(function (a, b) { return a.v - b.v; });

    $('rankSub').textContent = MODE_NAME[state.mode] + ' · ' + y + ' 年 · 共 ' + rows.length + ' 国';

    var html = rows.map(function (r, i) {
      var v = r.v;
      var w = Math.max(6, Math.min(100, 12 * Math.log10(Math.max(1, v)) + 40));
      var raw = rawOf(r.c, y);
      return '<li class="rank-item" data-iso="' + r.c.iso3 + '">' +
        '<span class="no">' + (i + 1) + '</span>' +
        '<span class="nm">' + r.c.name + '</span>' +
        '<span class="val" style="color:' + colorOf(v) + '">' + fmt(v) +
        (raw != null ? ' <em style="opacity:.55;font-style:normal;font-size:11px">(' + fmt(raw) + ')</em>' : '') + '</span>' +
        '<i class="bar" style="width:' + w + '%;background:' + colorOf(v) + '"></i>' +
        '</li>';
    }).join('');
    $('rankList').innerHTML = html;
  }

  /* ---------- 时间轴 ---------- */
  function renderTimeline() {
    var years = state.data.years;
    state.years = years;
    $('yearSlider').max = String(years.length - 1);
    var last = years.length - 1;
    $('yearSlider').value = String(last);
    $('ticks').innerHTML = years.filter(function (y, i) {
      return (y % 5 === 0) || i === 0 || i === years.length - 1;
    }).map(function (y) {
      return '<span data-i="' + years.indexOf(y) + '">' + y + '</span>';
    }).join('');
    setYearIndex(last);
  }

  function setYearIndex(i) {
    var years = state.years;
    i = Math.max(0, Math.min(years.length - 1, i));
    var y = years[i];
    state.year = y;
    $('yearSlider').value = String(i);
    $('yearLabel').textContent = y;
    var latest = latestYearOf(state.mode);
    $('eraLabel').textContent = (latest && y >= latest) ? '最新数据年' : '历史年份';
    $('yearBadge').textContent = (latest && y >= latest) ? '实测数据' : '历史存档';
    Array.prototype.forEach.call($('ticks').children, function (s, k) {
      s.classList.toggle('on', Number(s.dataset.i) === i);
    });
    if (state.map) state.map.setYear(y);
    renderRank();
    hideTip();
  }

  // 某口径下真实存在数据的最新年份（药品只到 2024，医疗到 2024，不能拿总年份表最后一年当最新）
  function latestYearOf(mode) {
    var mx = null;
    state.data.countries.forEach(function (c) {
      var h = c.index && c.index[mode];
      if (!h) return;
      Object.keys(h).forEach(function (k) {
        if (h[k] != null && (mx == null || Number(k) > mx)) mx = Number(k);
      });
    });
    return mx;
  }

  /* ---------- tooltip ---------- */
  function showTip(c, x, y, pin) {
    var y2 = state.year;
    var rows = [
      ['人均医疗支出', c.history.che && c.history.che[String(y2)] != null ? fmt(c.history.che[String(y2)]) + ' 美元' : '无数据'],
      ['人均药品支出', c.history.drug && c.history.drug[String(y2)] != null ? fmt(c.history.drug[String(y2)]) + ' PPP 美元' : '无数据'],
      ['自付占比', c.history.oop && c.history.oop[String(y2)] != null ? fmt(c.history.oop[String(y2)]) + ' %' : '无数据'],
      ['卫生支出占 GDP', c.history.che_gdp && c.history.che_gdp[String(y2)] != null ? fmt(c.history.che_gdp[String(y2)]) + ' %' : '无数据']
    ];
    var v = idxOf(c, y2);
    tipEl.innerHTML = '<h3>' + c.name + '<span class="iso">' + c.iso3 + '</span></h3>' +
      '<p class="big" style="color:' + colorOf(v) + '">' + (v == null ? '该口径无数据' : fmt(v) + '<small> 指数（100＝全球中位）</small>') + '</p>' +
      '<dl>' + rows.map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + r[1] + '</dd>'; }).join('') + '</dl>';
    tipEl.classList.add('show');
    var w = tipEl.offsetWidth || 240, h = tipEl.offsetHeight || 180;
    tipEl.style.left = Math.min(window.innerWidth - w - 12, Math.max(12, x + 16)) + 'px';
    tipEl.style.top = Math.min(window.innerHeight - h - 12, Math.max(12, y - h / 2)) + 'px';
  }
  function hideTip() { tipEl.classList.remove('show'); }

  /* ---------- 口径 ---------- */
  function applyMode(mode) {
    state.mode = mode;
    Array.prototype.forEach.call(document.querySelectorAll('.modes .mode'), function (b) {
      b.classList.toggle('on', b.dataset.mode === mode);
    });
    if (state.map) state.map.setMode(mode);
    renderRank();
  }

  /* ---------- 主题 ---------- */
  function applyTheme(t) {
    state.theme = t;
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('jjcyj_theme', t); } catch (e) {}
    $('themeBtn').textContent = t === 'dark' ? '☀️ 亮色' : '🌙 暗色';
    if (state.map) state.map.setTheme(t);
  }

  /* ---------- 启动 ---------- */
  Promise.all([
    fetch('data/world.json').then(function (r) { if (!r.ok) throw new Error('world.json ' + r.status); return r.json(); }),
    fetch('world-countries.json').then(function (r) { if (!r.ok) throw new Error('countries ' + r.status); return r.json(); })
  ]).then(function (res) {
    state.data = res[0];
    // 默认停在「医疗支出口径有数据的最新一年」，药品口径最后一年可能只有 36 国
    var latest = 2024;
    renderTimeline();
    var li = state.years.indexOf(latest);
    if (li >= 0) setYearIndex(li);
    state.map = window.WorldPriceMap.create({
      canvas: $('gl'),
      labels: $('labels'),
      geojson: res[1],
      data: state.data.countries,
      theme: state.theme,
      onHover: function (d, name, x, y) { showTip(d, x, y); },
      onMove: function (x, y) { var c = state.data.countries.filter(function (k) { return k.name === lastHoverName; })[0]; if (c) showTip(c, x, y); },
      onLeave: function () { hideTip(); },
      onSelect: function (d) { lastHoverName = d.name; }
    });
    state.map.setYear(state.year);
    state.map.setMode(state.mode);
    renderRank();
  }).catch(function (e) {
    document.body.insertAdjacentHTML('beforeend', '<div class="tip show" style="left:50%;top:50%;transform:translate(-50%,-50%)">数据加载失败：' + e.message + '</div>');
  });

  var lastHoverName = null;

  /* ---------- 事件 ---------- */
  $('yearSlider').addEventListener('input', function (e) { stopPlay(); setYearIndex(Number(e.target.value)); });
  $('ticks').addEventListener('click', function (e) {
    var s = e.target.closest('span[data-i]');
    if (!s) return;
    stopPlay();
    setYearIndex(Number(s.dataset.i));
  });
  var playTimer = null;
  function stopPlay() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    $('playBtn').textContent = '▶';
  }
  $('playBtn').addEventListener('click', function () {
    if (playTimer) { stopPlay(); return; }
    $('playBtn').textContent = '❚❚';
    var i = Number($('yearSlider').value);
    if (i >= state.years.length - 1) i = 0;
    playTimer = setInterval(function () {
      i++;
      if (i >= state.years.length) { stopPlay(); return; }
      setYearIndex(i);
    }, 520);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') { stopPlay(); setYearIndex(Number($('yearSlider').value) + 1); }
    if (e.key === 'ArrowLeft') { stopPlay(); setYearIndex(Number($('yearSlider').value) - 1); }
  });
  Array.prototype.forEach.call(document.querySelectorAll('.modes .mode'), function (b) {
    b.addEventListener('click', function () { applyMode(b.dataset.mode); });
  });
  $('themeBtn').addEventListener('click', function () { applyTheme(state.theme === 'dark' ? 'light' : 'dark'); });
  $('rankList').addEventListener('click', function (e) {
    var li = e.target.closest('.rank-item');
    if (!li) return;
    var c = state.data.countries.filter(function (k) { return k.iso3 === li.dataset.iso; })[0];
    if (!c || !state.map) return;
    lastHoverName = c.name;
    state.map.focus(c);
    showTip(c, window.innerWidth * 0.6, window.innerHeight * 0.42);
  });
  $('rankClose').addEventListener('click', function () { $('rankPanel').style.display = 'none'; });
  $('btnRank').addEventListener('click', function () {
    var p = $('rankPanel');
    p.style.display = p.style.display === 'none' ? '' : 'none';
  });

  $('btnMethod').addEventListener('click', function () {
    var m = state.data.meta;
    $('methodBody').innerHTML =
      '<p>这张图把 <b>' + m.countries + ' 个国家</b>的医疗费用压成「<b>100 ＝ 当年全球中位</b>」的水平值：越低碳越「夯」，越高越「拉」。</p>' +
      '<h3>四个口径</h3><ul>' +
      '<li><b>人均医疗支出</b>：' + MODE_UNIT.che + '，覆盖 ' + m.countries + ' 国、' + m.years[0] + '—' + m.years[1] + '。</li>' +
      '<li><b>药品支出</b>：' + MODE_UNIT.drug + '，只覆盖 OECD 及伙伴国 36 个，其他国家没有公开可比值，显示灰色。</li>' +
      '<li><b>自付占比</b>：' + MODE_UNIT.oop + '，越高说明个人掏得越多。</li>' +
      '<li><b>占 GDP</b>：' + MODE_UNIT.che_gdp + '，反映一个国家整体投入强度。</li>' +
      '</ul>' +
      '<h3>为什么用对数刻度</h3><p>美国人均医疗支出是全球中位的 <b>28 倍</b>，尼日利亚只有 <b>1/16</b>，差 400 倍以上。线性刻度下除了美国全是一片绿，所以柱高和颜色都按对数映射：<b>每上升一档颜色，代表贵一倍左右</b>。</p>' +
      '<h3>数据来源</h3><ol>' + m.sources.map(function (s) { return '<li>' + s + '</li>'; }).join('') + '</ol>' +
      '<h3>怎么读</h3><ol>' + m.method.map(function (s) { return '<li>' + s + '</li>'; }).join('') + '</ol>' +
      '<div class="warn">跨国比较受汇率、购买力平价、统计口径（是否含长期护理、自费、商业保险）影响，看量级不看小数点。人均支出高不等于「药贵」，还要看自付占比和药品那一栏。本图不构成就医建议。</div>';
    $('methodModal').classList.add('open');
  });
  $('methodClose').addEventListener('click', function () { $('methodModal').classList.remove('open'); });
  $('methodModal').addEventListener('click', function (e) {
    if (e.target === $('methodModal')) $('methodModal').classList.remove('open');
  });

  applyTheme(state.theme);
})();
