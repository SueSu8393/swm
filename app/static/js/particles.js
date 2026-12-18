/* ==========================================================================
   particles.js — 轻量粒子网络背景（Canvas 2D，无第三方依赖）
   ========================================================================== */
(() => {
  const canvas = document.getElementById('bg-particles');
  if (!canvas) return;

  const ctx = canvas.getContext('2d', { alpha: true });
  if (!ctx) return;

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const palette = [
    [34, 211, 238],
    [45, 212, 191],
    [96, 165, 250],
    [167, 139, 250],
    [251, 191, 36],
  ];

  const CONF = {
    density: 1 / 19000,
    min: 42,
    max: 120,
    link: 148,
    mouseLink: 190,
    speed: 0.22,
  };

  let width = 0;
  let height = 0;
  let dpr = 1;
  let particles = [];
  let rafId = 0;
  let running = false;
  let boost = 0;
  let lastTime = 0;

  const mouse = { x: -9999, y: -9999, active: false };

  const rand = (min, max) => min + Math.random() * (max - min);

  function makeParticle() {
    const color = palette[Math.floor(Math.random() * palette.length)];
    return {
      x: Math.random() * width,
      y: Math.random() * height,
      vx: rand(-CONF.speed, CONF.speed),
      vy: rand(-CONF.speed, CONF.speed),
      r: rand(0.6, 2.1),
      alpha: rand(0.25, 0.75),
      color,
      twinkle: Math.random() * Math.PI * 2,
      twinkleSpeed: rand(0.002, 0.008),
    };
  }

  function build() {
    const count = Math.max(
      CONF.min,
      Math.min(CONF.max, Math.round((width * height) * CONF.density))
    );
    particles = Array.from({ length: count }, makeParticle);
  }

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    build();
    if (reduceMotion) drawFrame(0);
  }

  function drawLinks() {
    const link2 = CONF.link * CONF.link;
    for (let i = 0; i < particles.length; i += 1) {
      const a = particles[i];
      for (let j = i + 1; j < particles.length; j += 1) {
        const b = particles[j];
        const dx = a.x - b.x;
        const dy = a.y - b.y;
        const dist2 = dx * dx + dy * dy;
        if (dist2 > link2) continue;
        const opacity = (1 - dist2 / link2) * 0.16;
        ctx.strokeStyle = `rgba(${a.color[0]}, ${a.color[1]}, ${a.color[2]}, ${opacity})`;
        ctx.lineWidth = 0.6;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    }

    if (!mouse.active) return;
    const m2 = CONF.mouseLink * CONF.mouseLink;
    for (let i = 0; i < particles.length; i += 1) {
      const p = particles[i];
      const dx = p.x - mouse.x;
      const dy = p.y - mouse.y;
      const dist2 = dx * dx + dy * dy;
      if (dist2 > m2) continue;
      const opacity = (1 - dist2 / m2) * 0.28;
      ctx.strokeStyle = `rgba(34, 211, 238, ${opacity})`;
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      ctx.lineTo(mouse.x, mouse.y);
      ctx.stroke();
    }
  }

  function drawParticles(dt) {
    for (let i = 0; i < particles.length; i += 1) {
      const p = particles[i];

      p.x += p.vx * dt * (1 + boost * 3);
      p.y += p.vy * dt * (1 + boost * 3);

      if (p.x < -20) p.x = width + 20;
      if (p.x > width + 20) p.x = -20;
      if (p.y < -20) p.y = height + 20;
      if (p.y > height + 20) p.y = -20;

      if (mouse.active) {
        const dx = p.x - mouse.x;
        const dy = p.y - mouse.y;
        const dist = Math.hypot(dx, dy);
        if (dist > 0 && dist < 130) {
          const force = (130 - dist) / 130;
          p.x += (dx / dist) * force * 1.6;
          p.y += (dy / dist) * force * 1.6;
        }
      }

      p.twinkle += p.twinkleSpeed * dt;
      const twinkle = 0.72 + Math.sin(p.twinkle) * 0.28;
      const alpha = p.alpha * twinkle;

      const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * 6);
      glow.addColorStop(0, `rgba(${p.color[0]}, ${p.color[1]}, ${p.color[2]}, ${alpha * 0.5})`);
      glow.addColorStop(1, `rgba(${p.color[0]}, ${p.color[1]}, ${p.color[2]}, 0)`);
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r * 6, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = `rgba(${p.color[0]}, ${p.color[1]}, ${p.color[2]}, ${alpha})`;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function drawFrame(dt) {
    ctx.clearRect(0, 0, width, height);
    drawLinks();
    drawParticles(dt);
  }

  function tick(now) {
    if (!running) return;
    const delta = lastTime ? Math.min(now - lastTime, 48) : 16;
    lastTime = now;
    const dt = delta / 16.67;
    drawFrame(dt);
    boost *= 0.985;
    if (boost < 0.01) boost = 0;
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

  function burst() {
    boost = 1;
  }

  window.addEventListener('resize', () => {
    window.clearTimeout(resize._timer);
    resize._timer = window.setTimeout(() => {
      resize();
      if (!reduceMotion && !running) start();
    }, 140);
  });

  const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  if (finePointer) {
    window.addEventListener('pointermove', (event) => {
      mouse.x = event.clientX;
      mouse.y = event.clientY;
      mouse.active = true;
    }, { passive: true });

    window.addEventListener('pointerleave', () => {
      mouse.active = false;
    });
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      stop();
    } else {
      start();
    }
  });

  document.addEventListener('swm:replay', burst);

  resize();
  start();

  window.SWM_PARTICLES = { burst, start, stop };
})();
