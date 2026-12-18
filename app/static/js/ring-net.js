/* ==========================================================================
   ring-net.js — 八方法中心「聚焦」的高科技网络动效
   独立小画布：节点漂移 + 近邻连线 + 脉冲闪烁，不影响页面粒子背景。
   ========================================================================== */
(() => {
  const canvas = document.getElementById('ring-net');
  if (!canvas) return;

  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const palette = [
    [103, 232, 249],
    [45, 212, 191],
    [167, 139, 250],
  ];

  let width = 0;
  let height = 0;
  let dpr = 1;
  let nodes = [];
  let rafId = 0;
  let running = false;
  let lastTime = 0;

  const rand = (min, max) => min + Math.random() * (max - min);

  function build() {
    const count = Math.max(14, Math.min(30, Math.round((width * height) / 1100)));
    nodes = Array.from({ length: count }, () => {
      const color = palette[Math.floor(Math.random() * palette.length)];
      return {
        x: rand(width * 0.1, width * 0.9),
        y: rand(height * 0.14, height * 0.86),
        vx: rand(-0.14, 0.14),
        vy: rand(-0.14, 0.14),
        r: rand(0.7, 1.8),
        alpha: rand(0.45, 0.95),
        color,
        pulse: rand(0, Math.PI * 2),
        pulseSpeed: rand(0.008, 0.026),
      };
    });
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    width = Math.max(1, rect.width);
    height = Math.max(1, rect.height);
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    build();
    if (reduceMotion) draw(0);
  }

  function draw(tick) {
    ctx.clearRect(0, 0, width, height);

    const linkDistance = Math.max(42, Math.min(82, Math.min(width, height) * 0.62));
    const link2 = linkDistance * linkDistance;

    for (let i = 0; i < nodes.length; i += 1) {
      const a = nodes[i];
      for (let j = i + 1; j < nodes.length; j += 1) {
        const b = nodes[j];
        const dx = a.x - b.x;
        const dy = a.y - b.y;
        const dist2 = dx * dx + dy * dy;
        if (dist2 > link2) continue;
        const alpha = (1 - dist2 / link2) * 0.32;
        ctx.strokeStyle = `rgba(${a.color[0]}, ${a.color[1]}, ${a.color[2]}, ${alpha})`;
        ctx.lineWidth = 0.6;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    }

    for (let i = 0; i < nodes.length; i += 1) {
      const p = nodes[i];

      if (tick) {
        p.x += p.vx * tick;
        p.y += p.vy * tick;
        p.pulse += p.pulseSpeed * tick;

        if (p.x < 6 || p.x > width - 6) p.vx *= -1;
        if (p.y < 5 || p.y > height - 5) p.vy *= -1;
        p.x = Math.max(6, Math.min(width - 6, p.x));
        p.y = Math.max(5, Math.min(height - 5, p.y));
      }

      const twinkle = 0.7 + Math.sin(p.pulse) * 0.3;
      const alpha = p.alpha * twinkle;
      const [r, g, b] = p.color;

      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${alpha * 0.24})`;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r * 5, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${alpha})`;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function tick(now) {
    if (!running) return;
    const delta = lastTime ? Math.min(now - lastTime, 48) : 16;
    lastTime = now;
    draw(delta / 16.67);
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
    new ResizeObserver(() => resize()).observe(canvas);
  }

  resize();
  if (reduceMotion) draw(0);
  else start();
})();
