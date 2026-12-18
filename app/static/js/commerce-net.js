/* ==========================================================================
   commerce-net.js — 商务闭环面板的横向网络背景
   节点自左向右漂移，近邻连线 + 彗尾，形成持续的科技流动感。
   ========================================================================== */
(() => {
  const canvas = document.getElementById('commerce-net');
  if (!canvas) return;

  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const palette = [
    [45, 212, 191],
    [103, 232, 249],
    [167, 139, 250],
  ];

  let width = 0;
  let height = 0;
  let dpr = 1;
  let nodes = [];
  let packets = [];
  let rafId = 0;
  let running = false;
  let lastTime = 0;

  const rand = (min, max) => min + Math.random() * (max - min);

  function spawn(x) {
    const color = palette[Math.floor(Math.random() * palette.length)];
    return {
      x: x ?? rand(-30, width),
      y: rand(height * 0.12, height * 0.88),
      vx: rand(0.18, 0.58),
      vy: rand(-0.08, 0.08),
      r: rand(0.7, 1.7),
      alpha: rand(0.35, 0.8),
      color,
      pulse: rand(0, Math.PI * 2),
      pulseSpeed: rand(0.006, 0.02),
    };
  }

  function build() {
    const count = Math.max(18, Math.min(42, Math.round((width * height) / 8000)));
    nodes = Array.from({ length: count }, () => spawn());
    packets = Array.from({ length: 5 }, () => ({
      x: rand(0, width),
      y: rand(16, height - 16),
      vx: rand(1.1, 2.2),
      len: rand(36, 90),
      alpha: rand(0.25, 0.55),
      color: palette[Math.floor(Math.random() * palette.length)],
    }));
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

    const linkDistance = Math.max(80, Math.min(150, width * 0.09));
    const link2 = linkDistance * linkDistance;

    for (let i = 0; i < nodes.length; i += 1) {
      const a = nodes[i];
      for (let j = i + 1; j < nodes.length; j += 1) {
        const b = nodes[j];
        const dx = a.x - b.x;
        const dy = a.y - b.y;
        const dist2 = dx * dx + dy * dy;
        if (dist2 > link2) continue;
        const alpha = (1 - dist2 / link2) * 0.26;
        ctx.strokeStyle = `rgba(${a.color[0]}, ${a.color[1]}, ${a.color[2]}, ${alpha})`;
        ctx.lineWidth = 0.6;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    }

    for (let i = 0; i < packets.length; i += 1) {
      const pkt = packets[i];
      if (tick) {
        pkt.x += pkt.vx * tick;
        if (pkt.x - pkt.len > width + 20) {
          pkt.x = -20;
          pkt.y = rand(16, height - 16);
          pkt.alpha = rand(0.25, 0.55);
        }
      }
      const [r, g, b] = pkt.color;
      const trail = ctx.createLinearGradient(pkt.x - pkt.len, pkt.y, pkt.x, pkt.y);
      trail.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0)`);
      trail.addColorStop(0.7, `rgba(${r}, ${g}, ${b}, ${pkt.alpha * 0.55})`);
      trail.addColorStop(1, `rgba(${r}, ${g}, ${b}, ${pkt.alpha})`);
      ctx.strokeStyle = trail;
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      ctx.moveTo(pkt.x - pkt.len, pkt.y);
      ctx.lineTo(pkt.x, pkt.y);
      ctx.stroke();
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${pkt.alpha + 0.2})`;
      ctx.beginPath();
      ctx.arc(pkt.x, pkt.y, 1.5, 0, Math.PI * 2);
      ctx.fill();
    }

    for (let i = 0; i < nodes.length; i += 1) {
      const p = nodes[i];

      if (tick) {
        p.x += p.vx * tick;
        p.y += p.vy * tick;
        p.pulse += p.pulseSpeed * tick;

        if (p.x > width + 30) {
          const next = spawn(-30);
          p.x = next.x;
          p.y = next.y;
          p.vx = next.vx;
          p.vy = next.vy;
          p.r = next.r;
          p.alpha = next.alpha;
          p.color = next.color;
          p.pulse = next.pulse;
        }
        if (p.y < 8 || p.y > height - 8) p.vy *= -1;
      }

      const twinkle = 0.72 + Math.sin(p.pulse) * 0.28;
      const alpha = p.alpha * twinkle;
      const [r, g, b] = p.color;

      // 横向彗尾，强调从左向右的流动方向
      const trail = ctx.createLinearGradient(p.x - 18, p.y, p.x, p.y);
      trail.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0)`);
      trail.addColorStop(1, `rgba(${r}, ${g}, ${b}, ${alpha * 0.5})`);
      ctx.strokeStyle = trail;
      ctx.lineWidth = 0.8;
      ctx.beginPath();
      ctx.moveTo(p.x - 18, p.y);
      ctx.lineTo(p.x, p.y);
      ctx.stroke();

      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${alpha * 0.26})`;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r * 4.2, 0, Math.PI * 2);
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
    }, 140);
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
