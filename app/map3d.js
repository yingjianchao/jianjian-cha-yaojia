/* 三维中国药价地形图：省域拉伸 + 时间轴插值
   柱高 = 药价压力指数（越低越便宜），颜色 绿→黄→红。 */
(function () {
  'use strict';

  var DOMAIN = [40, 72];
  var H_MIN = 0.55, H_MAX = 7.4;
  var K = 1.0;
  var LON0 = 104, LAT0 = 35.5;
  var COS = Math.cos(35.5 * Math.PI / 180);

  var STOPS = [
    [0.00, 0x0b8a4b],
    [0.34, 0x4fae2f],
    [0.55, 0xdfa71f],
    [0.78, 0xe4571c],
    [1.00, 0xc4241a]
  ];

  function shortName(full) {
    if (!full) return '';
    var map = {
      '内蒙古自治区': '内蒙古', '广西壮族自治区': '广西', '西藏自治区': '西藏',
      '宁夏回族自治区': '宁夏', '新疆维吾尔自治区': '新疆',
      '香港特别行政区': '香港', '澳门特别行政区': '澳门'
    };
    if (map[full]) return map[full];
    return full.replace(/(省|市)$/, '');
  }

  function project(lon, lat, y) {
    return new THREE.Vector3((lon - LON0) * COS * K, y || 0, -(lat - LAT0) * K);
  }

  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }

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

  function heightOf(index) {
    var t = (clamp(index, DOMAIN[0], DOMAIN[1]) - DOMAIN[0]) / (DOMAIN[1] - DOMAIN[0]);
    return H_MIN + t * (H_MAX - H_MIN);
  }

  var PAL = {
    dark: { base: 0x66748a, minor: 0x4e5a6c, outline: 0xbcd9ff, outlineOn: 0xffffff, sideMult: 0.42 },
    light: { base: 0xc2cbd8, minor: 0xd3dbe5, outline: 0x76879d, outlineOn: 0x101820, sideMult: 0.74 }
  };

  function create(opts) {
    var canvas = opts.canvas;
    var geojson = opts.geojson;
    var labelHost = opts.labels;
    var dataList = opts.data || [];
    var byName = {};
    dataList.forEach(function (d) { byName[d.province] = d; });
    var theme = opts.theme === 'dark' ? 'dark' : 'light';
    var minorMeshes = [];

    var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(window.innerWidth, window.innerHeight, false);

    var scene = new THREE.Scene();
    var camera = new THREE.PerspectiveCamera(31, window.innerWidth / window.innerHeight, 1, 900);

    scene.add(new THREE.AmbientLight(0x9fb8dd, 0.5));
    scene.add(new THREE.HemisphereLight(0xcfe1ff, 0x0a1220, 0.35));
    var key = new THREE.DirectionalLight(0xffffff, 0.8);
    key.position.set(30, 80, 50);
    scene.add(key);
    var fill = new THREE.DirectionalLight(0x6ea8ff, 0.3);
    fill.position.set(-55, 30, -45);
    scene.add(fill);

    var root = new THREE.Group();
    root.rotation.x = -Math.PI / 2;
    scene.add(root);

    var provinces = [];
    var meshes = [];

    geojson.features.forEach(function (f) {
      var name = shortName(f.properties && f.properties.name);
      var geom = f.geometry;
      if (!geom) return;
      if (!name) { return; } // 南海诸岛界线不参与拉伸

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
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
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
        if (polys.length > 1 && area < 0.35) {
          minorShapes.push(outer);   // 零散小岛，不参与价格高度
          return;
        }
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

      var data = byName[name] || { province: name, index: null, measured: false, estimate: true, records: 0 };
      var capMat = new THREE.MeshBasicMaterial({
        color: PAL[theme].base, transparent: true, opacity: data.measured ? 1 : 0.9
      });
      var sideMat = new THREE.MeshBasicMaterial({
        color: 0x222831,
        transparent: true, opacity: data.measured ? 1 : 0.5
      });

      var mesh = new THREE.Mesh(geo, [capMat, sideMat]);
      mesh.userData.name = name;
      mesh.userData.data = data;

      var group = new THREE.Group();
      group.add(mesh);

      var outline = null;
      if (outlinePts.length) {
        outline = new THREE.LineSegments(
          new THREE.BufferGeometry().setFromPoints(outlinePts),
          new THREE.LineBasicMaterial({ color: PAL[theme].outline, transparent: true, opacity: data.measured ? 0.34 : 0.2 })
        );
        group.add(outline);
      }

      root.add(group);
      meshes.push(mesh);

      // 质心（局部坐标，用于镜头聚焦与文字标签）
      geo.computeBoundingBox();
      var center = geo.boundingBox.getCenter(new THREE.Vector3());
      var worldCenter = root.localToWorld(center.clone());

      var label = null;
      if (labelHost && data.measured) {
        label = document.createElement('div');
        label.className = 'map-label';
        label.innerHTML = '<b>' + name + '</b><span></span>';
        labelHost.appendChild(label);
      }

      provinces.push({
        name: name, group: group, mesh: mesh, cap: capMat, side: sideMat, outline: outline,
        data: data, label: label, center: center, worldCenter: worldCenter,
        curH: 0.02, tgtH: 0.02,
        curColor: new THREE.Color(0x39434f), tgtColor: new THREE.Color(0x39434f),
        curOpacity: data.measured ? 0 : 0.5, tgtOpacity: data.measured ? 1 : 0.5
      });
    });

    /* ---------- 相机 ---------- */
    function baseDist() {
      var aspect = window.innerWidth / Math.max(1, window.innerHeight);
      // 竖屏横向视野窄，退远些才装得下整个中国，否则省份标签糊成一团
      return clamp(62 * Math.pow(1.35 / Math.max(0.4, aspect), 1.12), 62, 300);
    }

    var view = { yaw: -0.18, pitch: 0.72, dist: baseDist() };
    var target = new THREE.Vector3(-3.2, 1.6, 2.2);
    var goal = { yaw: view.yaw, pitch: view.pitch, dist: view.dist, tx: target.x, ty: target.y, tz: target.z };
    var focusName = null;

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
      // 手一按就要把射线坐标更新到位：手机上常常「按下即抬起」，没有 pointermove，
      // 不更新的话 pick() 用的是上一次的旧坐标，点了没反应
      pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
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
          view.dist = clamp(pinchDist * pinchStart / d, 40, 260);
          goal.dist = view.dist;
        }
        return;
      }

      if (dragging) {
        var dx = e.clientX - lastX, dy = e.clientY - lastY;
        if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
        view.yaw -= dx * 0.005;
        view.pitch = clamp(view.pitch + dy * 0.004, 0.32, 1.34);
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
            focus(hit.userData.name);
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
      view.dist = clamp(view.dist * k, 40, 260);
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

    function focus(name) {
      focusName = name;
      setHighlight(name);
      if (!name) {
        goal.tx = -3.2; goal.ty = 1.6; goal.tz = 2.2; goal.dist = baseDist();
        return;
      }
      var p = provinces.filter(function (x) { return x.name === name; })[0];
      if (!p) return;
      var c = p.worldCenter;
      goal.tx = clamp(c.x, -12, 12) * 0.7;
      goal.ty = 1.8;
      goal.tz = clamp(c.z, -12, 12) * 0.7;
      goal.dist = 52;
    }

    /* ---------- 年份 / 颜色 ---------- */
    var currentYear = null;

    function refreshColors() {
      provinces.forEach(function (p) {
        var d = p.data;
        var value = null;
        if (d.measured) {
          value = d.index;
          if (currentYear != null && d.history && d.history[String(currentYear)] != null) value = d.history[String(currentYear)];
          var t = (clamp(value, DOMAIN[0], DOMAIN[1]) - DOMAIN[0]) / (DOMAIN[1] - DOMAIN[0]);
          p.tgtColor = rampColor(t);
          p.tgtH = heightOf(value);
          p.tgtOpacity = 1;
        } else if (opts.showEstimate && d.index != null) {
          var te = (clamp(d.index, DOMAIN[0], DOMAIN[1]) - DOMAIN[0]) / (DOMAIN[1] - DOMAIN[0]);
          var ec = rampColor(te);
          var hsl = { h: 0, s: 0, l: 0 };
          ec.getHSL(hsl);
          ec.setHSL(hsl.h, hsl.s * 0.45, Math.min(0.6, hsl.l + 0.12));
          p.tgtColor = ec;
          p.tgtH = heightOf(d.index) * 0.5;
          p.tgtOpacity = 0.62;
        } else {
          p.tgtColor = new THREE.Color(PAL[theme].base);
          p.tgtH = 0.16;
          p.tgtOpacity = 0.9;
        }
        if (p.label) {
          var shown = value == null ? '' : Math.round(value);
          p.label.lastChild.textContent = shown === '' ? '' : ' ' + shown;
        }
      });
    }

    function setYear(year) {
      currentYear = year;
      refreshColors();
    }

    function setTheme(t) {
      theme = t === 'dark' ? 'dark' : 'light';
      var pal = PAL[theme];
      minorMeshes.forEach(function (m) { m.material.color.setHex(pal.minor); });
      provinces.forEach(function (p) {
        if (p.outline && !(focusName && p.name === focusName)) p.outline.material.color.setHex(pal.outline);
      });
      refreshColors();
    }

    function setHighlight(name) {
      provinces.forEach(function (p) {
        var on = p.name === name;
        if (p.outline) p.outline.material.opacity = on ? 0.9 : (p.data.measured ? 0.34 : 0.2);
        if (p.outline) p.outline.material.color.setHex(on ? PAL[theme].outlineOn : PAL[theme].outline);
        if (p.label) p.label.classList.toggle('active', on);
      });
    }

    /* ---------- 渲染 ---------- */
    var tmp = new THREE.Vector3();
    function updateLabels() {
      if (!labelHost) return;
      for (var i = 0; i < provinces.length; i++) {
        var p = provinces[i];
        if (!p.label) continue;
        tmp.set(p.center.x, p.center.y, p.curH + 0.4);
        tmp.applyMatrix4(root.matrixWorld);
        var v = tmp.clone().project(camera);
        var visible = v.z < 1 && v.z > -1;
        p.label.style.display = visible ? 'block' : 'none';
        if (!visible) continue;
        var x = (v.x * 0.5 + 0.5) * window.innerWidth;
        var y = (-v.y * 0.5 + 0.5) * window.innerHeight;
        p.label.style.transform = 'translate(-50%,-50%) translate(' + x + 'px,' + y + 'px)';
        p.label.style.opacity = String(clamp(0.45 + (1 - v.z) * 0.9, 0.35, 1));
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

      for (var i = 0; i < provinces.length; i++) {
        var p = provinces[i];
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
      if (!focusName) { goal.dist = baseDist(); }
    }
    window.addEventListener('resize', resize);

    applyCamera();
    refreshColors();
    provinces.forEach(function (p) {
      p.curH = p.tgtH;
      p.curColor.copy(p.tgtColor);
      p.cap.color.copy(p.curColor);
      p.cap.opacity = p.tgtOpacity;
      p.side.opacity = p.tgtOpacity * 0.95;
    });
    tick();

    return {
      setYear: setYear,
      refresh: function () { refreshColors(); },
      setEstimate: function (v) { opts.showEstimate = !!v; refreshColors(); },
      setTheme: setTheme,
      focus: focus,
      setHighlight: setHighlight,
      reset: function () { focus(null); },
      provinces: provinces
    };
  }

  window.ChinaPriceMap = { create: create, rampColor: rampColor, shortName: shortName, DOMAIN: DOMAIN };
})();




