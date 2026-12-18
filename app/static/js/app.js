/* ==========================================================================
   app.js — 全局交互：入场动画、重播、统计刷新
   ========================================================================== */
(() => {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const revealItems = Array.from(document.querySelectorAll('.reveal'));

  revealItems.forEach((el, index) => {
    if (!el.style.getPropertyValue('--reveal-delay')) {
      el.style.setProperty('--reveal-delay', `${Math.min(index * 55, 420)}ms`);
    }
  });

  if (reduceMotion || !('IntersectionObserver' in window)) {
    revealItems.forEach((el) => el.classList.add('is-in'));
  } else {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add('is-in');
          observer.unobserve(entry.target);
        });
      },
      { threshold: 0.06, rootMargin: '0px 0px -30px 0px' }
    );
    revealItems.forEach((el) => observer.observe(el));
  }

  function replay() {
    if (reduceMotion) {
      document.dispatchEvent(new CustomEvent('swm:replay'));
      return;
    }

    revealItems.forEach((el) => el.classList.remove('is-in'));
    // 强制回流，确保动画可以重新触发
    void document.body.offsetWidth;

    revealItems.forEach((el, index) => {
      const delay = Number.parseFloat(el.style.getPropertyValue('--reveal-delay')) || 0;
      window.setTimeout(() => el.classList.add('is-in'), index * 18 + delay * 0.35);
    });

    document.dispatchEvent(new CustomEvent('swm:replay'));
  }

  document.querySelectorAll('[data-replay]').forEach((button) => {
    button.addEventListener('click', () => {
      button.classList.remove('is-spinning');
      void button.offsetWidth;
      button.classList.add('is-spinning');
      window.setTimeout(() => button.classList.remove('is-spinning'), 950);
      replay();
    });
  });

  // 刷新访问统计（SQLite 实时数据）
  const statsNodes = document.querySelectorAll('[data-stat="visits_today"]');
  if (statsNodes.length) {
    fetch('/api/stats', { headers: { Accept: 'application/json' } })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (!data) return;
        statsNodes.forEach((node) => {
          node.textContent = String(data.visits_today ?? 0);
        });
      })
      .catch(() => {
        /* 统计失败不影响页面 */
      });
  }

  window.SWM_REPLAY = replay;
})();
