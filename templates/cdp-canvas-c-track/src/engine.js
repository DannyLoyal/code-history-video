(function () {
  'use strict';
  try {
    const theme = window.videoTheme;
    if (!theme) throw new Error('theme.js 未加载');
    const {canvas: dimensions, colors, fonts, typeScale} = theme;
    const stage = document.getElementById('stage');
    const canvas = document.getElementById('map-canvas');
    const ctx = canvas.getContext('2d', {alpha: false});
    if (!ctx) throw new Error('Canvas 2D 不可用');
    Object.entries(colors).forEach(([key, value]) => stage.style.setProperty(`--${key}`, value));
    Object.entries(fonts).forEach(([key, value]) => stage.style.setProperty(`--font-${key}`, value));
    Object.entries(typeScale).forEach(([key, value]) => stage.style.setProperty(`--${key}`, `${value}px`));
    const nodes = Object.fromEntries(['clock', 'distance', 'supply', 'phase', 'progress-track', 'progress-fill', 'zoom', 'scale-caption', 'scale-bar'].map(id => [id, document.getElementById(id)]));
    const R = 6371.0088;
    const RAD = Math.PI / 180;
    const BASE_SCALE = 1500;
    const DURATION = 8;
    // Fictional coast geometry in lon/lat. No external assets or political borders.
    const coast = [[121, 52], [142, 56], [151, 49], [148, 43], [158, 39], [156, 32], [163, 26], [153, 18], [145, 22], [140, 31], [131, 29], [124, 40], [121, 52]];
    const islands = [[[171, 42], [175, 44], [178, 39], [175, 35], [171, 42]], [[167, 19], [173, 22], [175, 17], [170, 15], [167, 19]]];
    const mercatorY = lat => Math.log(Math.tan(Math.PI / 4 + Math.max(-80, Math.min(80, lat)) * RAD / 2));
    const wrapRadians = angle => ((angle + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    const lerp = (a, b, p) => a + (b - a) * p;
    const project = (lon, lat, camera) => [
      1140 + wrapRadians((lon - camera.lon) * RAD) * BASE_SCALE * camera.zoom,
      560 - (mercatorY(lat) - mercatorY(camera.lat)) * BASE_SCALE * camera.zoom,
    ];
    function path(points, camera, close = false) {
      ctx.beginPath();
      points.forEach(([lon, lat], index) => {
        const [x, y] = project(lon, lat, camera);
        if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      if (close) ctx.closePath();
    }
    function land(camera) {
      ctx.beginPath();
      [coast, ...islands].forEach(polygon => {
        polygon.forEach(([lon, lat], i) => {
          const [x, y] = project(lon, lat, camera);
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.closePath();
      });
    }
    function unit(lon, lat, camera, kind, name, hostile = false) {
      const [x, y] = project(lon, lat, camera);
      const w = 62, h = 40;
      ctx.save();
      ctx.translate(x, y);
      ctx.fillStyle = colors.hudBg;
      ctx.strokeStyle = hostile ? colors.secondaryFaction : colors.primaryFaction;
      ctx.lineWidth = 3;
      ctx.beginPath();
      // APP-6 simplified affiliation: friendly rectangle, hostile diamond.
      if (hostile) {
        ctx.moveTo(0, -h * 0.7); ctx.lineTo(w * 0.65, 0); ctx.lineTo(0, h * 0.7); ctx.lineTo(-w * 0.65, 0); ctx.closePath();
      } else ctx.rect(-w / 2, -h / 2, w, h);
      ctx.fill(); ctx.stroke();
      ctx.beginPath();
      if (kind === 'armor') ctx.ellipse(0, 0, w * 0.29, h * 0.25, 0, 0, Math.PI * 2);
      else {ctx.moveTo(-18, -12); ctx.lineTo(18, 12); ctx.moveTo(-18, 12); ctx.lineTo(18, -12);}
      ctx.stroke();
      ctx.fillStyle = colors.textPrimary;
      ctx.textAlign = 'center'; ctx.font = `18px ${fonts.mono}`;
      ctx.fillText('II', 0, -h / 2 - 12);
      ctx.fillText(name, 0, h / 2 + 30);
      ctx.restore();
    }
    function fit() {
      const scale = Math.min(window.innerWidth / dimensions.width, window.innerHeight / dimensions.height);
      stage.style.transform = `scale(${scale})`;
      stage.style.left = `${(window.innerWidth - dimensions.width * scale) / 2}px`;
      stage.style.top = `${(window.innerHeight - dimensions.height * scale) / 2}px`;
    }
    window.__DURATION__ = DURATION;
    window.__CAPTURE_MODE__ = 'auto'; // Intentionally exercises mixed-HTML HUD auto detection.
    window.__canvas = canvas;
    window.__SEEK__ = function (sec) {
      if (!Number.isFinite(sec)) throw new TypeError('__SEEK__ requires finite seconds');
      const t = Math.max(0, Math.min(DURATION, sec));
      const p = t / DURATION;
      const camera = {lon: lerp(153, 157, p), lat: 30, zoom: lerp(1, 1.28, p)};
      // Every property and path is overwritten from t; no previous-frame state.
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
      ctx.fillStyle = colors.ocean;
      ctx.fillRect(0, 0, dimensions.width, dimensions.height);
      ctx.strokeStyle = colors.coastline; ctx.lineWidth = 1; ctx.globalAlpha = 0.35;
      for (let lon = 100; lon <= 200; lon += 5) {path([[lon, -10], [lon, 70]], camera); ctx.stroke();}
      for (let lat = -10; lat <= 70; lat += 5) {path([[100, lat], [200, lat]], camera); ctx.stroke();}
      ctx.globalAlpha = 1;
      land(camera); ctx.fillStyle = colors.landBase; ctx.fill();
      ctx.strokeStyle = colors.coastline; ctx.lineWidth = 2; ctx.stroke();
      const advance = p * 6;
      const front = [[143 + advance, 24], [145 + advance, 29], [143.5 + advance, 34], [145.5 + advance, 39], [144 + advance, 44]];
      // Clip territorial wash/front to the same land path, never spill into sea.
      ctx.save(); land(camera); ctx.clip();
      path([[120, 20], ...front, [120, 50]], camera, true);
      ctx.fillStyle = colors.primaryFaction; ctx.globalAlpha = 0.2; ctx.fill(); ctx.globalAlpha = 1;
      path(front, camera); ctx.strokeStyle = colors.accent; ctx.lineWidth = 5; ctx.stroke();
      ctx.restore();
      const supplyLine = [[135, 32], [140 + advance * 0.4, 32], [145 + advance * 0.75, 31]];
      path(supplyLine, camera); ctx.strokeStyle = colors.primaryFaction; ctx.lineWidth = 3;
      ctx.setLineDash([14, 10]); ctx.lineDashOffset = -t * 24; ctx.stroke(); ctx.setLineDash([]); ctx.lineDashOffset = 0;
      unit(142 + advance * 0.8, 36, camera, 'infantry', 'INF 01');
      unit(144 + advance * 0.8, 28, camera, 'armor', 'ARM 02');
      unit(151 + advance * 0.2, 40, camera, 'infantry', 'OPFOR', true);
      const ring = project(145 + advance, 31, camera);
      ctx.beginPath(); ctx.arc(ring[0], ring[1], 20 + (t % 1) * 28, 0, Math.PI * 2);
      ctx.strokeStyle = colors.primaryFaction; ctx.globalAlpha = 0.65 * (1 - t % 1); ctx.lineWidth = 2; ctx.stroke(); ctx.globalAlpha = 1;
      nodes.clock.textContent = `T+${t.toFixed(2).padStart(5, '0')}`;
      // Great-circle longitude distance at the fixed center latitude (spherical Earth).
      const distanceKm = 2 * R * Math.asin(Math.cos(camera.lat * RAD) * Math.sin(advance * RAD / 2));
      nodes.distance.textContent = `${Math.round(distanceKm)} KM`;
      nodes.supply.textContent = `${Math.round(100 - p * 46)}%`;
      nodes.phase.textContent = p < 0.3 ? '建立补给线' : p < 0.7 ? '沿岸推进中' : '补给约束：稳住防线';
      nodes['progress-fill'].style.width = `${(p * 100).toFixed(3)}%`;
      nodes['progress-track'].setAttribute('aria-valuenow', String(Math.round(p * 100)));
      nodes.zoom.textContent = `缩放 ×${camera.zoom.toFixed(2)}`;
      const pixelsPerKm = BASE_SCALE * camera.zoom / (R * Math.cos(camera.lat * RAD));
      const limitKm = 190 / pixelsPerKm;
      const decade = 10 ** Math.floor(Math.log10(limitKm));
      const km = [1, 2, 5, 10].map(n => n * decade).filter(n => n <= limitKm).pop();
      nodes['scale-bar'].style.width = `${km * pixelsPerKm}px`;
      nodes['scale-caption'].textContent = `中心纬度 ${camera.lat.toFixed(1)}° · ${km} KM`;
    };
    fit(); window.addEventListener('resize', fit);
    window.__SEEK__(0);
    // System fonts only; resolve readiness after any font initialization.
    Promise.resolve(document.fonts && document.fonts.ready).then(function () {
      window.__SEEK__(0);
      if (!window.__bootFailed) window.__ready = true;
    }).catch(function (error) {window.__bootFailed = String(error);});
  } catch (error) {
    window.__bootFailed = error instanceof Error ? error.message : String(error);
    const box = document.getElementById('boot-error');
    if (box) box.textContent = window.__bootFailed;
  }
}());
