/* ==========================================================================
   home.js — 首页模块悬停预览（信息面板）
   ========================================================================== */
(() => {
  const dataNode = document.getElementById('swm-modules');
  const body = document.getElementById('info-body');
  if (!dataNode || !body) return;

  let modules = {};
  try {
    modules = JSON.parse(dataNode.textContent || '{}');
  } catch (error) {
    return;
  }

  const defaultNode = body.querySelector('[data-info-default]');
  if (!defaultNode) return;

  const escapeHTML = (value) =>
    String(value ?? '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[char]));

  const ACCENTS = ['cyan', 'amber', 'teal', 'violet', 'gold', 'blue'];
  let restoreTimer = 0;

  function renderDetail(module) {
    const accent = ACCENTS.includes(module.accent) ? module.accent : 'cyan';
    const wrapper = document.createElement('div');
    wrapper.className = 'info-detail';
    wrapper.innerHTML = `
      <span class="tag tag--${accent}">${escapeHTML(module.group_name)}</span>
      <h3 class="info-panel__heading">${escapeHTML(module.title)}</h3>
      <p class="info-panel__en">${escapeHTML(module.en_title)}</p>
      <p class="info-panel__desc">${escapeHTML(module.description)}</p>
      <div class="info-detail__meta">
        <span>MODULE CODE</span>
        <code>${escapeHTML(module.code)}</code>
      </div>
      <a class="btn btn--primary" href="${escapeHTML(module.href)}">打开模块页 <span aria-hidden="true">→</span></a>
    `;
    return wrapper;
  }

  function showModule(code) {
    const module = modules[code];
    if (!module) return;
    window.clearTimeout(restoreTimer);
    body.replaceChildren(renderDetail(module));
  }

  function scheduleRestore() {
    window.clearTimeout(restoreTimer);
    restoreTimer = window.setTimeout(() => {
      body.replaceChildren(defaultNode);
    }, 90);
  }

  document.querySelectorAll('.page-home [data-code]').forEach((node) => {
    const code = node.getAttribute('data-code');
    if (!code || !modules[code]) return;
    node.addEventListener('mouseenter', () => showModule(code));
    node.addEventListener('mouseleave', scheduleRestore);
    node.addEventListener('focus', () => showModule(code));
    node.addEventListener('blur', scheduleRestore);
  });
})();
