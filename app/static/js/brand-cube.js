/* ==========================================================================
   brand-cube.js — 旋转魔方网络
   左上角 Logo 背后的品牌魔方，以及首页生产闭环中心的放大魔方。
   3D 线框立方体 + 发光节点 + 外围数据点，使用主题青绿/青色/紫色。
   ========================================================================== */
(() => {
  const VERTICES = [
    [-1, -1, -1],
    [1, -1, -1],
    [1, 1, -1],
    [-1, 1, -1],
    [-1, -1, 1],
    [1, -1, 1],
    [1, 1, 1],
    [-1, 1, 1],
  ];
  const EDGES = [
    [0, 1], [1, 2], [2, 3], [3, 0],
    [4, 5], [5, 6], [6, 7], [7, 4],
    [0, 4], [1, 5], [2, 6], [3, 7],
  ];
  const SATELLITES = [
    [-1.9, 0.2, 0.4],
    [1.8, -0.5, 0.7],
    [0.5, 1.9, -0.4],
    [-0.4, -1.7, -0.8],
  ];
  const teal = [45, 212, 191];
  const cyan = [34, 211, 238];
  const violet = [167, 139, 250];

  function initCube(canvas, options = {}) {
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const scaleFactor = options.scaleFactor ?? 0.3;
    const lineScale = options.lineScale ?? 1;
    const radiusScale = options.radiusScale ?? 1;
    const shadowScale = options.shadowScale ?? 1;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let rafId = 0;
    let running = false;
    let lastTime = 0;

    function resize() {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(1, rect.width);
      height = Math.max(1, rect.height);
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reduceMotion) draw(1200);
    }

    function rotatePoint(point, ax, ay, az) {
      let [x, y, z] = point;

      let cos = Math.cos(ay);
      let sin = Math.sin(ay);
      [x, z] = [x * cos + z * sin, -x * sin + z * cos];

      cos = Math.cos(ax);
      sin = Math.sin(ax);
      [y, z] = [y * cos - z * sin, y * sin + z * cos];

      cos = Math.cos(az);
      sin = Math.sin(az);
      [x, y] = [x * cos - y * sin, x * sin + y * cos];

      return { x, y, z };
    }

    function project(point, angles, scale) {
      const rotated = rotatePoint(point, angles.ax, angles.ay, angles.az);
      const perspective = 4.6 / (4.6 + rotated.z);
      return {
        x: width / 2 + rotated.x * scale * perspective,
        y: height / 2 + rotated.y * scale * perspective,
        z: rotated.z,
        perspective,
      };
    }

    function draw(now) {
      ctx.clearRect(0, 0, width, height);

      const scale = Math.min(width, height) * scaleFactor;
      const time = now * 0.001;
      const angles = {
        ax: 0.48 + Math.sin(time * 0.55) * 0.18,
        ay: time * 0.52,
        az: Math.sin(time * 0.33) * 0.22,
      };

      // 背景径向微光
      const glow = ctx.createRadialGradient(
        width / 2, height / 2, 0,
        width / 2, height / 2, width * 0.52
      );
      glow.addColorStop(0, 'rgba(34, 211, 238, 0.14)');
      glow.addColorStop(1, 'rgba(34, 211, 238, 0)');
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, width, height);

      const projectedVertices = VERTICES.map((point) => project(point, angles, scale));
      const projectedSatellites = SATELLITES.map((point) => project(point, angles, scale));

      // 外围数据点到最近顶点
      for (let i = 0; i < projectedSatellites.length; i += 1) {
        const satellite = projectedSatellites[i];
        let nearest = projectedVertices[0];
        let nearestDistance = Infinity;
        for (let j = 0; j < projectedVertices.length; j += 1) {
          const dx = satellite.x - projectedVertices[j].x;
          const dy = satellite.y - projectedVertices[j].y;
          const distance = dx * dx + dy * dy;
          if (distance < nearestDistance) {
            nearestDistance = distance;
            nearest = projectedVertices[j];
          }
        }
        const alpha = 0.12 + ((satellite.z + 2) / 4) * 0.18;
        ctx.strokeStyle = `rgba(103, 232, 249, ${alpha})`;
        ctx.lineWidth = 0.7 * lineScale;
        ctx.beginPath();
        ctx.moveTo(satellite.x, satellite.y);
        ctx.lineTo(nearest.x, nearest.y);
        ctx.stroke();
      }

      // 立方体 12 条边
      for (let i = 0; i < EDGES.length; i += 1) {
        const a = projectedVertices[EDGES[i][0]];
        const b = projectedVertices[EDGES[i][1]];
        const depth = (a.z + b.z) / 2;
        const alpha = 0.32 + (1 - (depth + 1.8) / 3.6) * 0.58;
        const color = i % 3 === 0 ? cyan : teal;
        ctx.strokeStyle = `rgba(${color[0]}, ${color[1]}, ${color[2]}, ${alpha})`;
        ctx.lineWidth = (depth < 0 ? 1.35 : 0.9) * lineScale;
        ctx.shadowBlur = 5 * shadowScale;
        ctx.shadowColor = `rgba(34, 211, 238, ${alpha * 0.75})`;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }

      ctx.shadowBlur = 0;

      // 立方体顶点
      for (let i = 0; i < projectedVertices.length; i += 1) {
        const point = projectedVertices[i];
        const pulse = 0.72 + Math.sin(time * 2.1 + i * 0.8) * 0.28;
        const color = i % 4 === 0 ? violet : cyan;
        const alpha = (0.45 + (1 - (point.z + 1.8) / 3.6) * 0.5) * pulse;

        ctx.fillStyle = `rgba(${color[0]}, ${color[1]}, ${color[2]}, ${alpha * 0.22})`;
        ctx.beginPath();
        ctx.arc(point.x, point.y, 3.6 * radiusScale, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = `rgba(${color[0]}, ${color[1]}, ${color[2]}, ${alpha})`;
        ctx.beginPath();
        ctx.arc(point.x, point.y, 1.35 * radiusScale, 0, Math.PI * 2);
        ctx.fill();
      }

      // 外围数据点
      for (let i = 0; i < projectedSatellites.length; i += 1) {
        const point = projectedSatellites[i];
        const alpha = 0.3 + Math.sin(time * 1.6 + i) * 0.18;
        ctx.fillStyle = `rgba(103, 232, 249, ${alpha})`;
        ctx.beginPath();
        ctx.arc(point.x, point.y, 1.05 * radiusScale, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    function tick(now) {
      if (!running) return;
      draw(now);
      lastTime = now;
      rafId = window.requestAnimationFrame(tick);
    }

    function start() {
      if (reduceMotion || running) return;
      running = true;
      lastTime = 0;
      rafId = window.requestAnimationFrame(tick);
    }

    function stop() {
      running = false;
      window.cancelAnimationFrame(rafId);
    }

    window.addEventListener('resize', () => {
      window.clearTimeout(resize._timer);
      resize._timer = window.setTimeout(() => {
        resize();
        if (!reduceMotion && !running) start();
      }, 120);
    });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) stop();
      else start();
    });

    if ('ResizeObserver' in window) {
      new ResizeObserver(() => {
        resize();
        draw(lastTime || 1200);
      }).observe(canvas);
    }

    resize();
    if (reduceMotion) draw(1200);
    else start();
  }

  const brandCanvas = document.getElementById('brand-cube');
  if (brandCanvas) initCube(brandCanvas);

  const heroCanvas = document.getElementById('prod-cube');
  if (heroCanvas) {
    initCube(heroCanvas, {
      scaleFactor: 0.26,
      lineScale: 1.55,
      radiusScale: 1.55,
      shadowScale: 1.8,
    });
  }
})();
