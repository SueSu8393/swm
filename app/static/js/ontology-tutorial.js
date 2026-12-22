/* ==========================================================================
   SWM 本体工作台 · 视频教程入口
   - 点击快捷行「查看本体库怎么使用」在同一页面打开影院式播放层并开始播放；
   - 支持原生控制条、自动播放、章节跳转、Esc/遮罩关闭、焦点归还与键盘焦点圈定；
   - 仅依赖静态 MP4，不请求任何外部服务。
   ========================================================================== */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const modal = $('#ga-tutorial-modal');
  const video = $('#ga-tutorial-video');
  if (!modal || !video) return;

  const dialog = $('.ga-tutorial__dialog', modal);
  const durationLabel = $('#ga-tutorial-duration');
  const chapterButtons = $$('[data-ga-tutorial-seek]', modal);
  const chapters = chapterButtons
    .map((button) => ({
      button,
      start: Math.max(0, Number(button.dataset.gaTutorialSeek) || 0),
    }))
    .sort((a, b) => a.start - b.start);
  let lastFocus = null;
  let activeChapter = -1;

  function clock(value) {
    const total = Number.isFinite(Number(value)) && Number(value) > 0 ? Math.round(Number(value)) : 0;
    return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
  }

  function updateDuration() {
    if (durationLabel && Number.isFinite(video.duration) && video.duration > 0) {
      durationLabel.textContent = clock(video.duration);
    }
  }

  function updateChapter() {
    if (!chapters.length) return;
    const now = Number(video.currentTime) || 0;
    let index = 0;
    chapters.forEach((chapter, position) => {
      if (now + 0.15 >= chapter.start) index = position;
    });
    if (index === activeChapter) return;
    activeChapter = index;
    chapters.forEach((chapter, position) => {
      const active = position === index;
      chapter.button.classList.toggle('is-active', active);
      if (active) chapter.button.setAttribute('aria-current', 'true');
      else chapter.button.removeAttribute('aria-current');
    });
  }

  function focusableItems() {
    return $$('button:not([disabled]), video[controls], [href], input, select, textarea', modal)
      .filter((node) => !node.hidden && node.getClientRects().length > 0);
  }

  function startPlayback() {
    try {
      const attempt = video.play();
      if (attempt && typeof attempt.catch === 'function') {
        attempt.catch(() => {
          // 自动播放若被浏览器策略拦截（正常点击入口不会），原生控制条仍可手动播放。
          modal.classList.add('is-play-blocked');
        });
      }
    } catch (error) {
      modal.classList.add('is-play-blocked');
    }
  }

  function open(trigger) {
    if (!modal.hidden) return;
    lastFocus = trigger || document.activeElement;
    modal.classList.remove('is-play-blocked');
    modal.hidden = false;
    document.body.classList.add('ga-tutorial-lock');
    // 先让浏览器提交 hidden 变更，再触发淡入/上移过渡。
    void modal.offsetWidth;
    modal.classList.add('is-open');
    if (video.ended || (Number.isFinite(video.duration) && video.currentTime >= video.duration - 0.2)) {
      try { video.currentTime = 0; } catch (error) { /* metadata 尚未就绪时保持原位 */ }
    }
    updateDuration();
    updateChapter();
    const close = $('.ga-tutorial__close', modal);
    if (close) close.focus({ preventScroll: true });
    // 在点击入口的同一用户手势内调用 play()：点击后立即播放，并保留声音。
    startPlayback();
  }

  function close() {
    if (modal.hidden) return;
    video.pause();
    modal.classList.remove('is-open', 'is-play-blocked');
    modal.hidden = true;
    document.body.classList.remove('ga-tutorial-lock');
    if (lastFocus && typeof lastFocus.focus === 'function') {
      try { lastFocus.focus({ preventScroll: true }); } catch (error) { /* ignore */ }
    }
  }

  function seekTo(button) {
    const seconds = Math.max(0, Number(button.dataset.gaTutorialSeek) || 0);
    try {
      video.currentTime = Math.min(seconds, Number.isFinite(video.duration) ? Math.max(0, video.duration - 0.05) : seconds);
    } catch (error) {
      /* metadata 加载完成前忽略跳转，稍后用户可再次点击 */
    }
    updateChapter();
    startPlayback();
  }

  video.addEventListener('loadedmetadata', updateDuration);
  video.addEventListener('durationchange', updateDuration);
  video.addEventListener('timeupdate', updateChapter);
  video.addEventListener('seeked', updateChapter);
  video.addEventListener('play', () => modal.classList.remove('is-play-blocked'));
  video.addEventListener('error', () => {
    if (durationLabel && video.error) durationLabel.textContent = '加载失败';
  });

  document.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;
    const opener = target.closest('[data-ga-tutorial-open]');
    if (opener) {
      event.preventDefault();
      open(opener);
      return;
    }
    if (modal.hidden) return;
    const closer = target.closest('[data-ga-tutorial-close]');
    if (closer && modal.contains(closer)) {
      event.preventDefault();
      close();
      return;
    }
    const chapter = target.closest('[data-ga-tutorial-seek]');
    if (chapter && modal.contains(chapter)) {
      event.preventDefault();
      seekTo(chapter);
    }
  });

  document.addEventListener('keydown', (event) => {
    if (modal.hidden) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopImmediatePropagation();
      close();
      return;
    }
    if (event.key !== 'Tab') return;
    const items = focusableItems();
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && (document.activeElement === first || !modal.contains(document.activeElement))) {
      event.preventDefault();
      last.focus({ preventScroll: true });
    } else if (!event.shiftKey && (document.activeElement === last || !modal.contains(document.activeElement))) {
      event.preventDefault();
      first.focus({ preventScroll: true });
    }
  }, true);

  window.SwmOntologyTutorial = Object.freeze({
    open() { open($('[data-ga-tutorial-open]')); },
    close,
    isOpen() { return !modal.hidden; },
  });
})();
