/* 三维全球医疗费用地形图：国家拉伸 + 时间轴
   柱高 / 颜色 = 该国医疗费用相对当年全球中位（100 = 全球中位）。
   因为国家间差 300 倍以上（美国 2800、尼日利亚 6），色带和柱高都走对数刻度。 */
(function () {
  'use strict';

  var LOG_LO = 3, LOG_HI = 3000;          // 对数刻度的上下限（指数值）
  var H_MIN = 0.5, H_MAX = 9.0;
  var K = 0.62;                            // 世界尺度系数
  var LON0 = 8, LAT0 = 10;
  var COS = Math.cos(12 * Math.PI / 180);

  var STOPS = [
    [0.00, 0x0b7a4b],
    [0.30, 0x46ab35],
    [0.52, 0xc9c02a],
    [0.72, 0xe08a1c],
    [0.88, 0xd8481c],
    [1.00, 0xb31a17]
  ];

  function project(lon, lat, y) {
    return new THREE.Vector3((lon - LON0) * COS * K, y || 0, -(lat - LAT0) * K);
  }

  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }

  function logT(v) {
    if (v == null || v <= 0) return null;
    return (Math.log(v) - Math.log(LOG_LO)) / (Math.log(LOG_HI) - Math.log(LOG_LO));
  }

  function rampColor(t) {
    t = clamp(t, 0, 1);
    for (var i = 1; i < STOPS.length; i++) {
      if (t <= STOPS[i][0]) {
        var a = STOPS[i - 1], b = STOPS[i];
        var k = (t - a[0]) / (b[0] - a[0] || 1);
        return new THREE.Color(a[1]).lerp(new THREE.Color(b[1]), k);
      }
    }
    return new THREE.Color(STOPS[STOPS.length - 1][1]);
  }

  function heightOf(v) {
    var t = logT(v);
    if (t == null) return 0.18;
    return H_MIN + clamp(t, 0, 1) * (H_MAX - H_MIN);
  }

  var PAL = {
    dark: { base: 0x5d6b80, minor: 0x465263, outline: 0xa9c7ef, outlineOn: 0xffffff, sideMult: 0.42 },
    light: { base: 0xbfc9d7, minor: 0xd2dae4, outline: 0x6f8098, outlineOn: 0x0d1622, sideMult: 0.74 }
  };

  // 只给这些国家挂常显标签，避免 177 国标签糊成一片
  var LABEL_ISO = ['CHN', 'USA', 'JPN', 'DEU', 'IND', 'BRA', 'RUS', 'FRA', 'AUS', 'CAN', 'MEX', 'NGA', 'ZAF'];
  // 手机上横向空间只有桌面的一半，欧洲小国标签会糊成一团，只留几个大国
  var LABEL_ISO_NARROW = ['CHN', 'USA', 'IND', 'BRA'];
  function labelSet() {
    return window.innerWidth < 700 ? LABEL_ISO_NARROW : LABEL_ISO;
  }

  function create(opts) {
    var canvas = opts.canvas;
    var geojson = opts.geojson;
    var labelHost = opts.labels;
    var dataList = opts.data || [];
    var byIso = {};
    dataList.forEach(function (d) { byIso[d.iso3] = d; });
    var theme = opts.theme === 'dark' ? 'dark' : 'light';
    var minorMeshes = [];

    var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(window.innerWidth, window.innerHeight, false);

    var scene = new THREE.Scene();
    var camera = new THREE.PerspectiveCamera(30, window.innerWidth / window.innerHeight, 1, 2000);

    scene.add(new THREE.AmbientLight(0x9fb8dd, 0.5));
    scene.add(new THREE.HemisphereLight(0xcfe1ff, 0x0a1220, 0.35));
    var key = new THREE.DirectionalLight(0xffffff, 0.8);
    key.position.set(60, 160, 100);
    scene.add(key);
    var fill = new THREE.DirectionalLight(0x6ea8ff, 0.3);
    fill.position.set(-110, 60, -90);
    scene.add(fill);

    var root = new THREE.Group();
    root.rotation.x = -Math.PI / 2;
    scene.add(root);

    var countries = [];
    var meshes = [];

    geojson.features.forEach(function (f) {
      var iso = f.properties && f.properties.iso3;
      var zh = (f.properties && f.properties.name_zh) || (f.properties && f.properties.name) || iso;
      var geom = f.geometry;
      if (!geom || !iso) return;

      var polys = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
      var shapes = [];
      var minorShapes = [];
      var outlinePts = [];
      polys.forEach(function (rings) {
        if (!rings || !rings.length) return;
        var outer = new THREE.Shape();
        var pts = [];
        var minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9;
        rings[0].forEach(function (pt, i) {
          var x = (pt[0] - LON0) * COS * K, y = (pt[1] - LAT0) * K;
          pts.push([x, y]);
          if (x < minX) minX = x; if (x > maxX) maxX = x;
          if (y < minY) minY = y; if (y > maxY) maxY = y;
          if (i === 0) outer.moveTo(x, y); else outer.lineTo(x, y);
        });
        for (var r = 1; r < rings.length; r++) {
          var hole = new THREE.Path();
          rings[r].forEach(function (pt, i) {
            var x = (pt[0] - LON0) * COS * K, y = (pt[1] - LAT0) * K;
            if (i === 0) hole.moveTo(x, y); else hole.lineTo(x, y);
          });
          outer.holes.push(hole);
        }
        var area = (maxX - minX) * (maxY - minY);
        if (polys.length > 1 && area < 0.6) { minorShapes.push(outer); return; }
        shapes.push(outer);
        for (var j = 0; j < pts.length - 1; j++) {
          outlinePts.push(new THREE.Vector3(pts[j][0], pts[j][1], 1), new THREE.Vector3(pts[j + 1][0], pts[j + 1][1], 1));
        }
      });

      if (minorShapes.length) {
        var mg = new THREE.ExtrudeGeometry(minorShapes, { depth: 1, bevelEnabled: false, curveSegments: 1 });
        var minor = new THREE.Mesh(mg, new THREE.MeshBasicMaterial({
          color: PAL[theme].minor, transparent: true, opacity: 0.75
        }));
        minor.scale.z = 0.12;
        minorMeshes.push(minor);
        root.add(minor);
      }
      if (!shapes.length) return;

      var geo = new THREE.ExtrudeGeometry(shapes, { depth: 1, bevelEnabled: false, curveSegments: 1 });
      geo.computeVertexNormals();

      var data = byIso[iso] || { iso3: iso, name: zh, measured: false };
      data.name = data.name || zh;
      var capMat = new THREE.MeshBasicMaterial({
        color: PAL[theme].base, transparent: true, opacity: data.measured ? 1 : 0.9
      });
      var sideMat = new THREE.MeshBasicMaterial({
        color: 0x222831, transparent: true, opacity: data.measured ? 1 : 0.5
      });

      var mesh = new THREE.Mesh(geo, [capMat, sideMat]);
      mesh.userData.name = data.name;
      mesh.userData.data = data;

      var group = new THREE.Group();
      group.add(mesh);

      var outline = null;
      if (outlinePts.length) {
        outline = new THREE.LineSegments(
          new THREE.BufferGeometry().setFromPoints(outlinePts),
          new THREE.LineBasicMaterial({ color: PAL[theme].outline, transparent: true, opacity: 0.26 })
        );
        group.add(outline);
      }

      root.add(group);
      meshes.push(mesh);

      geo.computeBoundingBox();
      var center = geo.boundingBox.getCenter(new THREE.Vector3());
      var worldCenter = root.localToWorld(center.clone());

      var label = null;
      if (labelHost && labelSet().indexOf(iso) >= 0) {
        label = document.createElement('div');
        label.className = 'map-label';
        label.innerHTML = '<b>' + data.name + '</b><span></span>';
        labelHost.appendChild(label);
      }

      countries.push({
        iso: iso, name: data.name, group: group, mesh: mesh, cap: capMat, side: sideMat, outline: outline,
        data: data, label: label, center: center, worldCenter: worldCenter,
        curH: 0.02, tgtH: 0.02,
        curColor: new THREE.Color(0x39434f), tgtColor: new THREE.Color(0x39434f),
        curOpacity: data.measured ? 0 : 0.5, tgtOpacity: data.measured ? 1 : 0.5
      });
    });

    /* ---------- 相机 ---------- */
    function baseDist() {
      var aspect = window.innerWidth / Math.max(1, window.innerHeight);
      // 竖屏（手机）横向视野窄，必须退得更远才能看到整张世界地图
      return clamp(330 * Math.pow(1.6 / Math.max(0.4, aspect), 0.66), 250, 760);
    }

    function basePitch() { return window.innerWidth < 700 ? 0.54 : 0.62; }
    // 竖屏上半屏被顶栏占掉、下半屏留白，抬高相机目标点把地图压到视觉中间
    function baseTy() { return window.innerWidth < 700 ? 5.4 : 1.2; }
    // 桌面上左侧排名榜会压住美洲，把地图中心右移一点让开
    function baseTx() { return window.innerWidth >= 700 ? -20 : 0; }
    var view = { yaw: -0.05, pitch: basePitch(), dist: baseDist() };
    var target = new THREE.Vector3(0, 1.2, 4);
    var goal = { yaw: view.yaw, pitch: view.pitch, dist: view.dist, tx: target.x + baseTx(), ty: target.y + (baseTy() - 1.2), tz: target.z };
    var focusIso = null;

    function applyCamera() {
      var sp = Math.sin(view.pitch), cp = Math.cos(view.pitch);
      camera.position.set(
        target.x + view.dist * sp * Math.sin(view.yaw),
        target.y + view.dist * cp,
        target.z + view.dist * sp * Math.cos(view.yaw)
      );
      camera.lookAt(target);
    }

    /* ---------- 交互 ---------- */
    var dragging = false, moved = false, lastX = 0, lastY = 0, pointers = {};
    var pinchStart = 0, pinchDist = 0;
    var raycaster = new THREE.Raycaster();
    var pointer = new THREE.Vector2(-2, -2);
    var hovered = null;

    canvas.addEventListener('pointerdown', function (e) {
      pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
      var n = Object.keys(pointers).length;
      if (n === 1) {
        dragging = true; moved = false;
        lastX = e.clientX; lastY = e.clientY;
        canvas.classList.add('dragging');
        try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
      } else if (n === 2) {
        var ids = Object.keys(pointers);
        var a = pointers[ids[0]], b = pointers[ids[1]];
        pinchStart = Math.hypot(a.x - b.x, a.y - b.y);
        pinchDist = view.dist;
      }
    });

    canvas.addEventListener('pointermove', function (e) {
      pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;

      if (pointers[e.pointerId]) pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(pointers);

      if (ids.length >= 2) {
        var a = pointers[ids[0]], b = pointers[ids[1]];
        var d = Math.hypot(a.x - b.x, a.y - b.y);
        if (pinchStart > 0 && d > 0) {
          view.dist = clamp(pinchDist * pinchStart / d, 140, 1300);
          goal.dist = view.dist;
        }
        return;
      }

      if (dragging) {
        var dx = e.clientX - lastX, dy = e.clientY - lastY;
        if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
        view.yaw -= dx * 0.004;
        view.pitch = clamp(view.pitch + dy * 0.003, 0.3, 1.32);
        goal.yaw = view.yaw; goal.pitch = view.pitch;
        lastX = e.clientX; lastY = e.clientY;
        hideTip();
        return;
      }
      updateHover(e.clientX, e.clientY);
    });

    function endPointer(e) {
      delete pointers[e.pointerId];
      if (Object.keys(pointers).length === 0) {
        canvas.classList.remove('dragging');
        if (dragging && !moved) {
          var hit = pick();
          if (hit) {
            opts.onSelect && opts.onSelect(hit.userData.data, hit.userData.name);
            focus(hit.userData.data);
            hovered = null;
            opts.onHover && opts.onHover(hit.userData.data, hit.userData.name, e.clientX, e.clientY);
          } else {
            focus(null);
            hideTip();
          }
        }
        dragging = false;
      }
      if (Object.keys(pointers).length < 2) pinchStart = 0;
    }
    canvas.addEventListener('pointerup', endPointer);
    canvas.addEventListener('pointercancel', endPointer);
    canvas.addEventListener('pointerleave', function () { hideTip(); });

    canvas.addEventListener('wheel', function (e) {
      e.preventDefault();
      var k = Math.exp((e.deltaY || 0) * 0.0012);
      view.dist = clamp(view.dist * k, 140, 1300);
      goal.dist = view.dist;
    }, { passive: false });

    function pick() {
      raycaster.setFromCamera(pointer, camera);
      var hits = raycaster.intersectObjects(meshes, false);
      return hits.length ? hits[0].object : null;
    }

    function updateHover(x, y) {
      var hit = pick();
      if (!hit) { hideTip(); return; }
      if (hovered === hit) { opts.onMove && opts.onMove(x, y); return; }
      hovered = hit;
      opts.onHover && opts.onHover(hit.userData.data, hit.userData.name, x, y);
    }

    function hideTip() {
      if (!hovered) { opts.onLeave && opts.onLeave(); return; }
      hovered = null;
      opts.onLeave && opts.onLeave();
    }

    function focus(data) {
      var iso = data && data.iso3;
      focusIso = iso;
      setHighlight(iso);
      if (!iso) {
        goal.tx = baseTx(); goal.ty = baseTy(); goal.tz = 4; goal.dist = baseDist();
        return;
      }
      var p = countries.filter(function (x) { return x.iso === iso; })[0];
      if (!p) return;
      var c = p.worldCenter;
      goal.tx = clamp(c.x, -70, 70) * 0.85;
      goal.ty = 2.0;
      goal.tz = clamp(c.z, -50, 50) * 0.85;
      goal.dist = 110;
    }

    /* ---------- 年份 / 颜色 ---------- */
    var currentYear = null;
    var mode = 'che';

    function valueOf(d) {
      var h = d.index && d.index[mode];
      if (!h) return null;
      if (currentYear != null && h[String(currentYear)] != null) return h[String(currentYear)];
      return null;
    }

    function refreshColors() {
      countries.forEach(function (p) {
        var d = p.data;
        var value = valueOf(d);
        if (value != null) {
          var t = logT(value);
          p.tgtColor = rampColor(t == null ? 0.5 : t);
          p.tgtH = heightOf(value);
          p.tgtOpacity = 1;
        } else {
          p.tgtColor = new THREE.Color(PAL[theme].base);
          p.tgtH = 0.16;
          p.tgtOpacity = 0.55;
        }
        if (p.label) {
          p.label.lastChild.textContent = value == null ? '' : ' ' + Math.round(value);
        }
      });
    }

    function setYear(year) { currentYear = year; refreshColors(); }
    function setMode(m) { mode = m; refreshColors(); }

    function setTheme(t) {
      theme = t === 'dark' ? 'dark' : 'light';
      var pal = PAL[theme];
      minorMeshes.forEach(function (m) { m.material.color.setHex(pal.minor); });
      countries.forEach(function (p) {
        if (p.outline && !(focusIso && p.iso === focusIso)) p.outline.material.color.setHex(pal.outline);
      });
      refreshColors();
    }

    function setHighlight(iso) {
      countries.forEach(function (p) {
        var on = p.iso === iso;
        if (p.outline) p.outline.material.opacity = on ? 0.9 : 0.24;
        if (p.outline) p.outline.material.color.setHex(on ? PAL[theme].outlineOn : PAL[theme].outline);
        if (p.label) p.label.classList.toggle('active', on);
      });
    }

    /* ---------- 渲染 ---------- */
    var tmp = new THREE.Vector3();
    function updateLabels() {
      if (!labelHost) return;
      for (var i = 0; i < countries.length; i++) {
        var p = countries[i];
        if (!p.label) continue;
        tmp.set(p.center.x, p.center.y, p.curH + 0.5);
        tmp.applyMatrix4(root.matrixWorld);
        var v = tmp.clone().project(camera);
        var visible = v.z < 1 && v.z > -1;
        p.label.style.display = visible ? 'block' : 'none';
        if (!visible) continue;
        var x = (v.x * 0.5 + 0.5) * window.innerWidth;
        var y = (-v.y * 0.5 + 0.5) * window.innerHeight;
        p.label.style.transform = 'translate(-50%,-50%) translate(' + x + 'px,' + y + 'px)';
        p.label.style.opacity = String(clamp(0.5 + (1 - v.z) * 0.8, 0.35, 1));
      }
    }

    function tick() {
      view.yaw += (goal.yaw - view.yaw) * 0.12;
      view.pitch += (goal.pitch - view.pitch) * 0.12;
      view.dist += (goal.dist - view.dist) * 0.08;
      target.x += (goal.tx - target.x) * 0.08;
      target.y += (goal.ty - target.y) * 0.08;
      target.z += (goal.tz - target.z) * 0.08;
      applyCamera();
      root.updateMatrixWorld();

      for (var i = 0; i < countries.length; i++) {
        var p = countries[i];
        p.curH += (p.tgtH - p.curH) * 0.14;
        p.group.scale.z = p.curH;
        p.curColor.lerp(p.tgtColor, 0.14);
        p.cap.color.copy(p.curColor);
        p.side.color.copy(p.curColor).multiplyScalar(PAL[theme].sideMult);
        var o = p.cap.opacity + (p.tgtOpacity - p.cap.opacity) * 0.12;
        p.cap.opacity = o;
        p.side.opacity = o * 0.95;
      }
      updateLabels();
      renderer.render(scene, camera);
      requestAnimationFrame(tick);
    }

    function resize() {
      var w = window.innerWidth, h = window.innerHeight;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      if (!focusIso) { goal.dist = baseDist(); goal.pitch = basePitch(); goal.ty = baseTy(); goal.tx = baseTx(); }
    }
    window.addEventListener('resize', resize);

    applyCamera();
    refreshColors();
    countries.forEach(function (p) {
      p.curH = p.tgtH;
      p.curColor.copy(p.tgtColor);
      p.cap.color.copy(p.curColor);
      p.cap.opacity = p.tgtOpacity;
      p.side.opacity = p.tgtOpacity * 0.95;
    });
    tick();

    return {
      setYear: setYear,
      setMode: setMode,
      refresh: function () { refreshColors(); },
      setTheme: setTheme,
      focus: focus,
      setHighlight: setHighlight,
      rampColor: rampColor,
      DOMAIN: [LOG_LO, LOG_HI]
    };
  }

  window.WorldPriceMap = { create: create, rampColor: rampColor };
})();
