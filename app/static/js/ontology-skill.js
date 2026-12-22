/* ==========================================================================
   ontology-skill.js — doc-review-loop × SWM 本体建模审阅台前端
   渲染 → 批注 → 修订 → 双检交付；与 ontology.js 通过自定义事件和
   window.SwmOntology 只读桥接，不直接改本体编辑器内部状态。
   ========================================================================== */
(() => {
  'use strict';

  const API = '/api/ontology/review';
  const TYPE_LABELS = { issue: '问题', revise: '修改', add: '补充', question: '提问' };
  const TYPE_PRIORITY = { revise: 4, issue: 3, add: 2, question: 1 };
  const STATUS_LABELS = { open: '待修订', done: '完成', rejected: '未采纳', blocked: '受阻' };
  const KIND_LABELS = { classes: '概念类', object_properties: '对象属性', data_properties: '数据属性', individuals: '个体', axioms: '公理' };
  const FIELD_LABELS = {
    label: '中文标签', comment: '定义', domain: '定义域', range: '值域', inverse: '逆属性',
    parents: '父类 / 父属性', equivalents: '等价类', disjoints: '不相交类', restrictions: '限制',
    characteristics: '属性特征', functional: '函数式', types: '所属类', assertions: '属性断言',
    annotations: '附加注释', note: '备注', subject: '主语', object: '宾语', predicate: '谓词', type: '类型',
  };
  const ENGINE_LABELS = {
    model: '模型逐条修订',
    'rule-fallback': '逆属性结构规则补全',
  };
  const $ = (selector, root = document) => root.querySelector(selector);
  const state = {
    ontologyId: null,
    ontologyName: '',
    status: null,
    statusError: '',
    statusToken: 0,
    session: null,
    open: false,
    initializing: false,
    busy: false,
    adding: false,
    composer: null,
    composerError: '',
    docMode: 'review',
    error: '',
    pinNotesTop: false,
    lastFocus: null,
    initToken: 0,
  };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[char]));
  }

  function fmtScore(value) {
    if (value == null || Number.isNaN(Number(value))) return '—';
    const number = Number(value);
    return Number.isInteger(number) ? String(number) : String(Math.round(number * 10) / 10);
  }

  function signed(value) {
    const number = Number(value || 0);
    return `${number > 0 ? '+' : ''}${number}`;
  }

  function toast(message, kind = 'info', timeout = 3600) {
    const bridge = window.SwmOntology;
    if (bridge && typeof bridge.toast === 'function') {
      bridge.toast(message, kind, timeout);
    }
  }

  async function api(path, options = {}) {
    const init = { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } };
    if (options.body) init.headers['Content-Type'] = 'application/json';
    let response;
    try {
      response = await fetch(path, init);
    } catch (networkError) {
      throw new Error('无法连接 SWM 服务，请确认服务正在运行后重试。');
    }
    const text = await response.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (parseError) { data = null; }
    if (!response.ok) {
      let detail = data && data.detail;
      if (Array.isArray(detail)) detail = detail.map((item) => item.msg || String(item)).join('；');
      throw new Error(detail || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  const ICON_CHECK = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3.2 8.2 3.1 3.1 6.5-7" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ICON_CROSS = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 4 8 8m0-8-8 8" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round"/></svg>';
  const ICON_NOTE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.2 3.5h9.6v7.2H7.1l-2.5 2.1v-2.1h-1.4V3.5Z" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linejoin="round"/><path d="M5.3 6h5.4M5.3 8.2h3.4" fill="none" stroke="currentColor" stroke-width="1.15" stroke-linecap="round"/></svg>';
  const ICON_LOCATE = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4" fill="none" stroke="currentColor" stroke-width="1.25"/><path d="m10 10 3 3M7 5.2v3.6M5.2 7h3.6" fill="none" stroke="currentColor" stroke-width="1.15" stroke-linecap="round"/></svg>';
  const ICON_TRASH = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.4 4.7h9.2M6.2 4.7V3.1h3.6v1.6M4.8 4.7l.5 8.1h5.4l.5-8.1M6.8 6.9v3.7M9.2 6.9v3.7" fill="none" stroke="currentColor" stroke-width="1.15" stroke-linecap="round"/></svg>';

  /* ------------------------------------------------------------------------
     Skill 赋能条
     ------------------------------------------------------------------------ */
  function renderRibbonLoading(message) {
    const grade = $('#drl-ribbon-grade');
    const score = $('#drl-ribbon-score');
    const delta = $('#drl-ribbon-delta');
    if (grade) grade.textContent = message || '正在读取';
    if (score && score.textContent === '—') score.textContent = '·';
    if (delta && !state.status) delta.textContent = '读取当前本体库…';
  }

  function renderRibbon() {
    const banner = $('#drl-banner');
    if (!banner) return;
    const st = state.status;
    const grade = $('#drl-ribbon-grade');
    const score = $('#drl-ribbon-score');
    const delta = $('#drl-ribbon-delta');
    const label = $('#drl-open-label');
    const open = $('#drl-open');
    if (!st) {
      if (state.statusError) {
        if (grade) grade.textContent = '状态读取失败';
        if (score) score.textContent = '—';
        if (delta) delta.textContent = state.statusError;
      }
      return;
    }
    const health = st.health;
    const delivered = st.delivered;
    if (health) {
      banner.dataset.grade = health.grade || '';
      if (grade) grade.textContent = health.grade || '已体检';
      if (score) score.textContent = fmtScore(health.score);
    } else {
      if (grade) grade.textContent = '请选择本体库';
      if (score) score.textContent = '—';
    }
    if (delta) {
      delta.className = '';
      if (delivered) {
        const change = Number(delivered.delta || 0);
        delta.textContent = `Skill 已交付 ${delivered.score_before} → ${delivered.score_after}（${signed(change)}）`;
        delta.classList.add(change > 0 ? 'is-up' : (change < 0 ? 'is-down' : 'is-flat'));
      } else if (health) {
        delta.textContent = 'Skill 待命 · 审阅前基线';
      } else {
        delta.textContent = '选择一个本体库开始';
      }
    }
    if (label) {
      if (st.latest && st.latest.status === 'delivered') label.textContent = '查看交付成果';
      else if (st.latest && ['draft', 'rework_failed'].includes(st.latest.status)) label.textContent = '继续本轮审阅';
      else if (delivered) label.textContent = '查看 Skill 交付记录';
      else label.textContent = '用 Skill 审阅并提升';
    }
    if (open) {
      open.disabled = !st.ontology_id || !st.skill || st.skill.enabled === false;
      open.title = open.disabled ? '请先选择或创建一个本体库' : '打开 doc-review-loop 本体建模审阅台';
    }
  }

  async function loadStatus() {
    const id = state.ontologyId;
    if (!id) {
      state.status = null;
      state.statusError = '';
      renderRibbon();
      return;
    }
    const token = ++state.statusToken;
    try {
      const result = await api(`${API}/status?ontology_id=${encodeURIComponent(id)}`);
      if (token !== state.statusToken || id !== state.ontologyId) return;
      state.status = result;
      state.statusError = '';
      renderRibbon();
      if (isEmbeddedActive()) renderRail();
    } catch (error) {
      if (token !== state.statusToken) return;
      state.status = null;
      state.statusError = error.message;
      renderRibbon();
    }
  }

  function isEmbeddedActive() {
    const panel = $('#ga-panel');
    return !!(state.open && panel && panel.classList.contains('is-skill-rich'));
  }

  function syncAgentView(reply) {
    if (!isEmbeddedActive()) return;
    if (reply) {
      const context = $('#ga-context-text');
      if (context) {
        context.textContent = reply;
        context.title = reply;
      }
    }
    window.dispatchEvent(new CustomEvent('swm:skill-view-sync', {
      detail: { session: state.session, reply: reply || '' },
    }));
  }

  /* ------------------------------------------------------------------------
     审阅台读取、开关与聚焦
     ------------------------------------------------------------------------ */
  async function openWorkbench() {
    if (!state.ontologyId) {
      toast('请先选择或创建一个本体库，再用 Skill 审阅。', 'warn');
      return;
    }
    if (state.open && !state.error) return;
    const overlay = $('#drl-overlay');
    if (!overlay) return;
    if (!state.open) state.lastFocus = document.activeElement;
    state.open = true;
    overlay.hidden = false;
    document.body.classList.add('drl-lock');
    await loadWorkbenchSession();
  }

  async function loadWorkbenchSession() {
    const token = ++state.initToken;
    const targetId = state.ontologyId;
    state.initializing = true;
    state.error = '';
    state.session = null;
    state.composer = null;
    state.composerError = '';
    state.adding = false;
    renderWorkbench();
    try {
      // 总是读取最新状态：ribbon 与审阅台共享同一服务端事实。
      const st = await api(`${API}/status?ontology_id=${encodeURIComponent(targetId)}`);
      if (token !== state.initToken) return;
      state.status = st;
      renderRibbon();
      let summary = st.latest || (st.delivered ? st.delivered : null);
      let session;
      if (summary) {
        session = await api(`${API}/sessions/${encodeURIComponent(summary.id)}`);
      } else {
        session = await api(`${API}/sessions`, { method: 'POST', body: JSON.stringify({ ontology_id: targetId }) });
      }
      if (token !== state.initToken) return;
      state.session = session;
      state.initializing = false;
      state.busy = session.status === 'revising';
      state.docMode = session.status === 'delivered' ? 'compare' : 'review';
      renderWorkbench();
      if (!summary) loadStatus();
      const close = $('.drl-head__close', $('#drl-overlay'));
      if (close) close.focus({ preventScroll: true });
    } catch (error) {
      if (token !== state.initToken) return;
      state.initializing = false;
      state.error = error.message || '无法打开建模审阅台';
      renderWorkbench();
    }
  }

  function closeWorkbench(options = {}) {
    const overlay = $('#drl-overlay');
    if (overlay) overlay.hidden = true;
    const panel = $('#ga-panel');
    if (panel) panel.classList.remove('is-skill-rich');
    const root = $('#ga-root');
    if (root) root.classList.remove('is-skill-rich');
    state.open = false;
    state.composer = null;
    state.adding = false;
    state.initToken += 1;
    document.body.classList.remove('drl-lock');
    window.dispatchEvent(new CustomEvent('swm:skill-view-closed'));
    if (options.restoreFocus !== false && state.lastFocus && typeof state.lastFocus.focus === 'function') {
      try { state.lastFocus.focus({ preventScroll: true }); } catch (error) { /* ignore */ }
    }
  }

  /**
   * 公共智能体把 skill 回答挂到同一个右下角面板：展宽的是 SWM 智能体本身，
   * 模板只是它的回答区域，不再是页面顶部的第二入口或独立弹窗。
   */
  function openFromAgent(session, reply = '') {
    const panel = $('#ga-panel');
    const overlay = $('#drl-overlay');
    if (!panel || !overlay || !session) return false;
    if (overlay.parentElement !== panel) panel.insertBefore(overlay, $('#ga-messages'));
    const root = $('#ga-root');
    if (root) root.classList.add('is-skill-rich');
    panel.classList.add('is-skill-rich');
    state.open = true;
    state.initializing = false;
    state.adding = false;
    state.error = '';
    state.composer = null;
    state.composerError = '';
    state.session = session;
    state.busy = session.status === 'revising';
    state.docMode = session.status === 'delivered' ? 'compare' : 'review';
    let bridge = null;
    try { bridge = window.SwmOntology && window.SwmOntology.current ? window.SwmOntology.current() : null; } catch (error) { bridge = null; }
    state.ontologyId = (bridge && bridge.id) || session.ontology_id;
    if (!state.status || state.status.ontology_id !== state.ontologyId) {
      state.status = null;
      loadStatus();
    }
    overlay.hidden = false;
    if (reply) {
      const context = $('#ga-context-text');
      if (context) {
        context.textContent = reply;
        context.title = reply;
      }
    }
    renderWorkbench();
    return true;
  }

  function hideFromAgent() {
    closeWorkbench({ restoreFocus: false });
  }

  function focusComposer() {
    window.setTimeout(() => {
      const area = $('#drl-compose-text');
      if (area) {
        area.focus({ preventScroll: true });
        const end = area.value.length;
        try { area.setSelectionRange(end, end); } catch (error) { /* ignore */ }
      }
    }, 0);
  }

  /* ------------------------------------------------------------------------
     审阅台渲染 — 头部 / 进度与质量 / 审阅稿 / 批注 / 底部
     ------------------------------------------------------------------------ */
  function renderWorkbench() {
    if (!state.open) return;
    const ids = ['drl-doc-scroll', 'drl-notes-scroll', 'drl-rail'];
    const scroll = {};
    ids.forEach((id) => {
      const node = document.getElementById(id);
      if (node) scroll[id] = node.scrollTop;
    });
    renderHead();
    renderRail();
    renderDocBar();
    renderDocScroll();
    renderNotesHead();
    renderNotesScroll();
    renderNotesFoot();
    ids.forEach((id) => {
      const node = document.getElementById(id);
      if (!node) return;
      if (id === 'drl-notes-scroll' && state.pinNotesTop) {
        node.scrollTop = 0;
      } else if (state.pinSessionTop) {
        node.scrollTop = 0;
      } else {
        node.scrollTop = scroll[id] || 0;
      }
    });
    if (state.pinNotesTop) state.pinNotesTop = false;
    if (state.pinSessionTop) state.pinSessionTop = false;
  }

  function renderHead() {
    const s = state.session;
    const st = state.status;
    const pill = $('#drl-head-status');
    const sub = $('#drl-subtitle');
    const skillName = $('#drl-head-skill');
    if (skillName && st && st.skill) skillName.textContent = `${st.skill.display_name || 'doc-review-loop'} · v${st.skill.version || ''}`;
    let status = 'loading';
    let statusText = '读取中';
    if (state.error) {
      status = 'rework_failed';
      statusText = '读取失败';
    } else if (state.initializing) {
      status = 'loading';
      statusText = '解析中';
    } else if (s) {
      if (state.busy || s.status === 'revising') {
        status = 'revising';
        statusText = '正在修订与双检';
      } else if (s.status === 'delivered') {
        status = 'delivered';
        statusText = '双检通过 · 已交付';
      } else if (s.status === 'rework_failed') {
        status = 'rework_failed';
        statusText = '双检未通过 · 未交付';
      } else {
        status = 'draft';
        statusText = '待确认批注';
      }
    }
    if (pill) {
      pill.dataset.status = status;
      const text = $('span', pill);
      if (text) text.textContent = statusText;
    }
    if (!sub) return;
    if (state.initializing) {
      sub.textContent = `正在解析当前本体库并生成可批注的建模审阅稿…`;
    } else if (state.error && !s) {
      sub.textContent = '未能读取审阅上下文';
    } else if (s) {
      const viewingOther = s.ontology_id !== state.ontologyId;
      sub.textContent = `${viewingOther ? '交付记录' : '审阅对象'} · ${s.ontology_name} · 第 ${s.revision_no} 轮只读快照 · 原库不覆盖 · 合格后另存「原名 · Skill 修订 v${s.revision_no}」`;
    } else {
      sub.textContent = '选择当前本体库后由 doc-review-loop 解析建模稿。';
    }
  }

  function stepMarkup(index, english, title, detail, stepState) {
    const dot = stepState === 'done' ? ICON_CHECK : String(index);
    return `<li class="drl-step" data-state="${stepState}">
      <span class="drl-step__dot" aria-hidden="true">${dot}</span>
      <div class="drl-step__body">
        <span class="drl-step__en">${esc(english)}</span>
        <strong class="drl-step__title">${esc(title)}</strong>
        <small class="drl-step__detail">${esc(detail)}</small>
      </div>
    </li>`;
  }

  function renderRail() {
    const wrap = $('#drl-rail');
    if (!wrap) return;
    const s = state.session;
    const st = state.status;
    const running = state.busy || (s && s.status === 'revising');
    const delivered = !!(s && s.status === 'delivered');
    const failed = !!(s && s.status === 'rework_failed' && !state.initializing);
    const draft = !!(s && s.status === 'draft' && !running);
    const total = s ? (s.annotations || []).length : 0;
    const done = s ? (s.ledger || []).filter((item) => item.status === 'done').length : 0;
    const unresolved = s ? (s.ledger || []).filter((item) => ['rejected', 'blocked'].includes(item.status)).length : 0;

    let steps = '';
    steps += stepMarkup(1, 'RENDER · 解析', '渲染建模审阅稿', s ? `${(s.blocks || []).length} 个建模块 · 固定 v${s.revision_no} 只读快照` : (state.initializing ? '正在读取本体并建块…' : '等待打开审阅台'), s ? 'done' : (state.initializing ? 'active' : 'pending'));
    const step2 = running || delivered || failed ? 'done' : (draft ? 'active' : 'pending');
    steps += stepMarkup(2, 'ANNOTATE · 批注', '标出要改的地方', draft ? `${total} 条批注可增删 · 批注是唯一授权` : (s ? `已确认 ${total} 条批注 · 本轮已冻结` : '选句 / 整段 / 整篇意见'), step2);
    let step3State = 'pending';
    let step3Detail = '等待批注确认后开始';
    if (running) { step3State = 'active'; step3Detail = '逐条执行 · 双检进行中…'; }
    else if (delivered) { step3State = 'done'; step3Detail = `完成 ${done}/${total}${unresolved ? ` · 未采纳/受阻 ${unresolved}` : ''} · 返工 ${s.rework_count || 0} 轮`; }
    else if (failed) { step3State = 'error'; step3Detail = '双检未通过 · 本轮未交付'; }
    else if (draft) { step3Detail = `${total} 条批注等待运行`; }
    steps += stepMarkup(3, 'REVISE · 修订', '逐条执行并记台账', step3Detail, step3State);
    let step4State = 'pending';
    let step4Detail = running ? '等待双检结果，不提前宣称交付' : '等待双检通过';
    if (delivered) {
      step4State = 'done';
      const changed = !!(s.comparison && s.comparison.counts && s.comparison.counts.total);
      step4Detail = changed ? `已另存干净修订副本 v${s.revision_no}` : '双检通过 · 本轮无实体改动';
    } else if (failed) { step4State = 'error'; step4Detail = '未生成修订副本 · 原因见右栏'; }
    steps += stepMarkup(4, 'VERIFY & DELIVER · 双检', '合格才交付干净版本', step4Detail, step4State);

    let quality = '';
    const before = s ? s.health_before : (st && st.health);
    const after = delivered ? s.health_after : null;
    if (before) {
      const shown = after || before;
      const change = delivered ? s.delta : null;
      const deltaClass = delivered ? (change > 0 ? 'is-up' : (change < 0 ? 'is-down' : 'is-flat')) : 'is-wait';
      const deltaText = delivered ? `${signed(change)} 分` : (running ? '复核中' : '审阅前基线');
      let dims = '';
      const beforeMap = {};
      (before.dimensions || []).forEach((item) => { beforeMap[item.key] = item; });
      (shown.dimensions || []).forEach((item) => {
        const prev = beforeMap[item.key];
        const band = item.ratio >= 0.9 ? 'high' : (item.ratio >= 0.7 ? 'mid' : 'low');
        const scoreText = after && prev && Math.abs(prev.score - item.score) > 0.01
          ? `${fmtScore(prev.score)} → <strong>${fmtScore(item.score)}</strong>`
          : (after ? `<strong>${fmtScore(item.score)}</strong>` : `<strong>${fmtScore(item.score)}</strong>`);
        dims += `<div class="drl-dim" data-band="${band}" title="${esc(item.detail || '')}">
          <div class="drl-dim__head"><span>${esc(item.label)}</span><b>${scoreText} / ${item.max}</b></div>
          <div class="drl-dim__track"><i style="width:${Math.round((item.ratio || 0) * 100)}%"></i></div>
          ${item.advice ? `<small class="drl-dim__advice">${esc(item.advice)}</small>` : ''}
        </div>`;
      });
      quality = `<section class="drl-quality" data-grade="${esc(shown.grade || '')}" aria-label="建模就绪度">
        <div class="drl-quality__head"><span>建模就绪度 · ${after ? '修订后' : '审阅前'}</span><em class="drl-quality__grade">${esc(shown.grade || '')}</em></div>
        <div class="drl-quality__big"><strong>${fmtScore(shown.score)}</strong><span>/100</span><em class="drl-quality__delta ${deltaClass}">${esc(deltaText)}</em></div>
        <div class="drl-quality__track"><i style="width:${Math.round((shown.score || 0))}%"></i></div>
        ${delivered ? `<div class="drl-quality__compare"><span>审阅前 <b>${fmtScore(before.score)}</b></span><span>Skill 修订后 <b>${fmtScore(after.score)}</b> <em>${signed(change)}</em></span></div>` : `<div class="drl-quality__compare"><span>${running ? '正在执行闭环，未出结果前不预告分数' : 'Skill 将按批注修订并以同一口径复评'}</span></div>`}
        <div class="drl-dims">${dims}</div>
        <details class="drl-quality__basis"><summary>评分口径与边界</summary><p>${esc(shown.basis || before.basis || '')}</p></details>
      </section>`;
    } else if (state.initializing) {
      quality = '<section class="drl-quality"><div class="drl-skeleton-line is-short"></div><div class="drl-skeleton-line"></div><div class="drl-skeleton-line is-short"></div></section>';
    }

    const guarantees = (st && st.guarantees) || [];
    const guaranteeHtml = guarantees.length ? `<div class="drl-guarantees" aria-label="Skill 交付保证">${guarantees.map((item) => `<div class="drl-guarantee"><span class="drl-guarantee__tick" aria-hidden="true">${ICON_CHECK}</span><div><strong>${esc(item.title)}</strong><small>${esc(item.text)}</small></div></div>`).join('')}</div>` : '';

    wrap.innerHTML = `<div class="drl-rail__label">SKILL PIPELINE · 四段闭环</div>
      <ol class="drl-steps">${steps}</ol>
      ${quality}
      ${guaranteeHtml}`;
  }

  function renderDocBar() {
    const bar = $('#drl-doc-bar');
    if (!bar) return;
    const s = state.session;
    const draft = !!(s && s.status === 'draft' && !state.busy);
    const delivered = !!(s && s.status === 'delivered');
    let html = '';
    if (state.docMode === 'compare' && delivered) {
      html += `<div class="drl-doc__heading"><span>改动对照稿</span><strong>原件 vs ${esc(s.ontology_name)} · v${s.revision_no}</strong><small>逐项 before → after</small></div>`;
    } else {
      html += `<div class="drl-doc__heading"><span>建模审阅稿</span><strong>${s ? `《${esc(s.ontology_name)}》` : '正在解析…'}</strong><small>${s ? `第 ${s.revision_no} 轮 · ${(s.blocks || []).length} 段` : '只读快照'}</small></div>`;
      html += `<div class="drl-doc__legend" aria-label="批注颜色图例">
        <span><i style="--c:var(--drl-amber)"></i>问题</span>
        <span><i style="--c:var(--drl-blue)"></i>修改</span>
        <span><i style="--c:var(--drl-green)"></i>补充</span>
        <span><i style="--c:var(--drl-orange)"></i>提问</span>
        ${draft ? `<button type="button" class="drl-doc__act" data-drl-annotate-all ${state.adding ? 'disabled' : ''}>＋ 整篇意见</button>` : ''}
      </div>`;
    }
    if (delivered) {
      html += `<div class="drl-doc__tabs" role="tablist" aria-label="交付后视图">
        <button type="button" class="drl-doctab ${state.docMode === 'review' ? 'is-active' : ''}" data-drl-docmode="review" role="tab" aria-selected="${state.docMode === 'review'}">审阅稿</button>
        <button type="button" class="drl-doctab ${state.docMode === 'compare' ? 'is-active' : ''}" data-drl-docmode="compare" role="tab" aria-selected="${state.docMode === 'compare'}">改动对照</button>
      </div>`;
    }
    bar.innerHTML = html;
  }

  function annotateText(text, annotations) {
    const marks = new Array(text.length).fill(null);
    const interval = [...annotations]
      .filter((ann) => ann.quote && ann.block !== '__ALL__' && ann.type !== 'question')
      .sort((a, b) => (TYPE_PRIORITY[a.type] || 0) - (TYPE_PRIORITY[b.type] || 0) || a.id - b.id);
    for (const ann of interval) {
      let from = 0;
      while (from <= text.length - ann.quote.length) {
        const at = text.indexOf(ann.quote, from);
        if (at < 0) break;
        for (let i = at; i < at + ann.quote.length; i += 1) marks[i] = { type: ann.type, id: ann.id };
        from = at + ann.quote.length;
      }
    }
    let html = '';
    let cursor = 0;
    while (cursor < text.length) {
      const mark = marks[cursor];
      let end = cursor + 1;
      while (end < text.length) {
        const next = marks[end];
        if ((!mark && !next) || (mark && next && mark.id === next.id && mark.type === next.type)) end += 1;
        else break;
      }
      const chunk = esc(text.slice(cursor, end));
      html += mark ? `<mark class="drl-hl drl-hl--${mark.type}" data-drl-ann="${mark.id}">${chunk}</mark>` : chunk;
      cursor = end;
    }
    return html;
  }

  function renderBlock(block, annotations) {
    const blockAnnotations = annotations.filter((ann) => ann.block === block.id && ann.block !== '__ALL__');
    if (block.kind === 'cover') {
      return `<article class="drl-block drl-block--cover" data-block="${esc(block.id)}">
        <div class="drl-block__head"><span class="drl-block__kicker">${esc(block.kicker || '审阅稿')}</span></div>
        <h3 class="drl-block__title">${esc(block.title)}</h3>
        <p class="drl-block__text">${esc(block.text)}</p>
      </article>`;
    }
    const strongest = [...blockAnnotations].sort((a, b) => (TYPE_PRIORITY[b.type] || 0) - (TYPE_PRIORITY[a.type] || 0) || a.id - b.id)[0];
    const draft = !!(state.session && state.session.status === 'draft' && !state.busy && !state.initializing && !state.error);
    const annotatedClass = strongest ? ` is-annotated drl-type-${strongest.type}` : '';
    const addButton = draft
      ? `<button class="drl-block__add" type="button" data-drl-annotate-block="${esc(block.id)}" title="批注整段" aria-label="批注 ${esc(block.title)}">＋</button>`
      : '';
    return `<article class="drl-block${annotatedClass}" data-block="${esc(block.id)}">
      <div class="drl-block__gutter"><span class="drl-block__no">${esc(block.id.replace(/^b/, ''))}</span>${addButton}</div>
      <div class="drl-block__content">
        <div class="drl-block__head"><span class="drl-block__kicker">${esc(block.kicker || '建模块')}</span><h3 class="drl-block__title">${esc(block.title)}</h3></div>
        <p class="drl-block__text">${annotateText(block.text || '', blockAnnotations)}</p>
      </div>
    </article>`;
  }

  function renderDocScroll() {
    const wrap = $('#drl-doc-scroll');
    if (!wrap) return;
    const s = state.session;
    if (state.initializing) {
      wrap.classList.remove('is-busy');
      wrap.innerHTML = `<div class="drl-doc-skeleton" aria-label="正在解析当前本体">
        <div class="drl-skeleton-line is-title"></div>
        <div class="drl-skeleton-line"></div><div class="drl-skeleton-line is-short"></div><div class="drl-skeleton-line"></div>
        <div style="height:14px"></div>
        <div class="drl-skeleton-line is-short"></div><div class="drl-skeleton-line"></div>
        <div style="height:14px"></div>
        <div class="drl-skeleton-line"></div><div class="drl-skeleton-line is-short"></div>
      </div>`;
      return;
    }
    if (state.error && !s) {
      wrap.classList.remove('is-busy');
      wrap.innerHTML = `<div class="drl-overlay__error"><strong>建模审阅台读取失败</strong><span>${esc(state.error)}</span><button type="button" data-drl-retry>重新读取</button></div>`;
      return;
    }
    if (!s) {
      wrap.innerHTML = '';
      return;
    }
    if (state.docMode === 'compare' && s.status === 'delivered') {
      wrap.classList.remove('is-busy');
      wrap.innerHTML = renderCompare(s);
      return;
    }
    const running = state.busy || s.status === 'revising';
    wrap.classList.toggle('is-busy', running);
    const busyHtml = running
      ? `<div class="drl-busy"><span class="drl-busy__spinner" aria-hidden="true"></span><div><strong>正在逐条修订并执行双检…</strong><small>只改批注授权处 · 原版 check_coverage.py 机械门禁 → 事实 / 格式 / 一致 / 范围四项内容自检 · 不过则返工（最多 3 轮）</small></div></div>`
      : '';
    wrap.innerHTML = busyHtml + (s.blocks || []).map((block) => renderBlock(block, s.annotations || [])).join('');
  }

  function renderCompare(s) {
    const diff = s.comparison || {};
    const counts = diff.counts || {};
    const beforeScore = (s.health_before || {}).score;
    const afterScore = (s.health_after || {}).score;
    const delta = s.delta;
    let html = `<div class="drl-compare">
      <div class="drl-compare__hero">
        <div class="drl-compare__eyebrow">${ICON_CHECK}<span>DOUBLE CHECK PASSED · 改动对照稿</span></div>
        <h3>已交付干净的修订副本 v${s.revision_no}，原件保持不变</h3>
        <p>对照范围：审阅前快照 → 通过双检的修订版。修订只发生在批注授权处；每条批注的 before / after 证据与说明见右侧台账。</p>
        <div class="drl-compare__counts">
          <span class="drl-count drl-count--added">新增 <b>${counts.added || 0}</b> 项</span>
          <span class="drl-count drl-count--modified">修改 <b>${counts.modified || 0}</b> 项</span>
          <span class="drl-count drl-count--removed">删除 <b>${counts.removed || 0}</b> 项</span>
          <span class="drl-count">变更字段 <b>${counts.field_changes || 0}</b> 处</span>
        </div>
        <div class="drl-compare__metrics">
          <span>建模就绪度 ${fmtScore(beforeScore)} → ${fmtScore(afterScore)}（${signed(delta)}）</span>
          <span>对象属性 ${diff.metrics_before?.object_properties ?? '—'} → ${diff.metrics_after?.object_properties ?? '—'}</span>
          <span>概念类 ${diff.metrics_before?.classes ?? '—'} → ${diff.metrics_after?.classes ?? '—'}</span>
        </div>
      </div>`;
    const added = diff.added || [];
    const modified = diff.modified || [];
    const removed = diff.removed || [];
    if (!added.length && !modified.length && !removed.length) {
      html += `<div class="drl-compare__empty"><strong>本轮没有实体改动</strong><span>批注为提问或已说明未采纳 / 受阻原因。双检仍已通过，未创建无意义的修订副本。</span></div>`;
    }
    const groups = (items) => {
      const map = new Map();
      items.forEach((item) => { if (!map.has(item.kind)) map.set(item.kind, []); map.get(item.kind).push(item); });
      return [...map.entries()];
    };
    for (const [kind, items] of groups(added)) {
      html += `<section class="drl-compare__group"><h4 class="drl-compare__group-title"><i></i>新增${esc(KIND_LABELS[kind] || kind)}<span>${items.length} 项</span></h4>`;
      items.forEach((item, index) => {
        const fields = Object.entries(item.fields || {}).filter(([key]) => key !== 'comment').map(([key, value]) => `<div class="drl-change__field is-new"><code>${esc(FIELD_LABELS[key] || key)}</code><span>${esc(value)}</span></div>`).join('');
        const comment = item.fields && item.fields.comment ? `<div class="drl-change__field"><code>定义</code><span>${esc(item.fields.comment)}</span></div>` : '';
        html += `<article class="drl-change drl-change--added" style="animation-delay:${index * 24}ms">
          <div class="drl-change__head"><span class="drl-change__badge">新增 · ${esc(KIND_LABELS[item.kind] || item.kind)}</span><strong class="drl-change__name">${esc(item.label || item.id)}</strong><code class="drl-change__id">${esc(item.id)}</code></div>
          <div class="drl-change__fields">${fields}${comment}</div>
        </article>`;
      });
      html += '</section>';
    }
    if (modified.length) {
      html += `<section class="drl-compare__group"><h4 class="drl-compare__group-title"><i></i>修改既有元素<span>${modified.length} 项</span></h4>`;
      modified.forEach((item, index) => {
        const rows = (item.changes || []).map((change) => `<div class="drl-diff"><span class="drl-diff__field">${esc(FIELD_LABELS[change.field] || change.field)}</span><div class="drl-diff__vals"><span class="drl-diff__before">${esc(change.before)}</span><span class="drl-diff__arrow">→</span><span class="drl-diff__after">${esc(change.after)}</span></div></div>`).join('');
        html += `<article class="drl-change drl-change--modified" style="animation-delay:${index * 24}ms">
          <div class="drl-change__head"><span class="drl-change__badge">修改 · ${esc(KIND_LABELS[item.kind] || item.kind)}</span><strong class="drl-change__name">${esc(item.label || item.id)}</strong><code class="drl-change__id">${esc(item.id)}</code></div>
          ${rows}
        </article>`;
      });
      html += '</section>';
    }
    if (removed.length) {
      html += `<section class="drl-compare__group"><h4 class="drl-compare__group-title"><i></i>删除<span>${removed.length} 项</span></h4>`;
      removed.forEach((item) => { html += `<article class="drl-change"><div class="drl-change__head"><span class="drl-change__badge" style="--chg:var(--drl-red)">删除 · ${esc(KIND_LABELS[item.kind] || item.kind)}</span><strong class="drl-change__name">${esc(item.label || item.id)}</strong><code class="drl-change__id">${esc(item.id)}</code></div></article>`; });
      html += '</section>';
    }
    html += '</div>';
    return html;
  }

  function renderNotesHead() {
    const head = $('#drl-notes-head');
    if (!head) return;
    const s = state.session;
    const total = s ? (s.annotations || []).length : 0;
    let freeze = '';
    if (s) {
      if (state.busy || s.status === 'revising') freeze = 'RUNNING · 运行中';
      else if (s.status === 'delivered') freeze = 'SEALED · 已冻结';
      else if (s.status === 'draft') freeze = 'EDITABLE · 可增删';
      else freeze = 'RETRYABLE · 可调整';
    }
    head.innerHTML = `<div class="drl-notes__title-row">
        <h3 class="drl-notes__title">${ICON_NOTE}<span>批注清单</span><span class="drl-notes__count" id="drl-ann-count">${total}</span></h3>
        <span class="drl-notes__freeze">${esc(freeze)}</span>
      </div>
      <p class="drl-notes__sub">批注是唯一的修改授权：只改你点到的地方；没批注的发现只说明、不顺手改。</p>`;
  }

  function annotationOrder(annotations, blocks) {
    const index = {};
    (blocks || []).forEach((block, position) => { index[block.id] = position; });
    return [...annotations].sort((a, b) => {
      const aPos = a.block === '__ALL__' ? -1 : (index[a.block] ?? 9999);
      const bPos = b.block === '__ALL__' ? -1 : (index[b.block] ?? 9999);
      return aPos - bPos || a.id - b.id;
    });
  }

  function renderComposer() {
    const c = state.composer;
    if (!c) return '';
    const s = state.session;
    const block = (s.blocks || []).find((item) => item.id === c.block);
    const where = c.block === '__ALL__' ? '位置：整篇审阅稿（全文一致性 / 跨段统一动作）' : `位置：第 ${c.block.replace(/^b/, '')} 段 · ${block ? block.title : ''}`;
    const shownQuote = c.block === '__ALL__' ? '整篇审阅稿：批注作用于全文的一致性、术语统一或跨段动作，不定位到某一段。' : (c.quote || (block ? block.text : ''));
    const options = Object.entries(TYPE_LABELS).map(([type, label]) => `<button type="button" class="drl-typeopt ${c.type === type ? 'is-active' : ''}" data-drl-type="${type}" aria-pressed="${c.type === type}" ${state.adding ? 'disabled' : ''}><i></i>${label}</button>`).join('');
    return `<div class="drl-composer" id="drl-composer" role="form" aria-label="新增批注">
      <div class="drl-composer__head"><strong>新增批注</strong><small>${c.block === '__ALL__' ? 'WHOLE DOCUMENT' : (c.quote ? 'SELECTED TEXT' : 'WHOLE PARAGRAPH')}</small><button type="button" class="drl-composer__cancel" data-drl-close-composer aria-label="取消新增批注">×</button></div>
      <div class="drl-composer__anchor"><small>${esc(where)} · ${c.quote ? '已选中原文' : '整段'}</small><q>${esc(shownQuote)}</q></div>
      <div class="drl-composer__types" role="group" aria-label="批注类型">${options}</div>
      <textarea id="drl-compose-text" maxlength="1200" placeholder="写清修改要求，例如：仅为这些概念补中文标签与定义，不改标识与层级……" aria-label="修改要求" ${state.adding ? 'disabled' : ''}>${esc(c.text || '')}</textarea>
      ${c.error || state.composerError ? `<p class="drl-composer__error">${esc(c.error || state.composerError)}</p>` : ''}
      <div class="drl-composer__foot"><small>Ctrl + Enter 提交 · 批注绑定当前 v${s ? s.revision_no : ''} 快照</small><button type="button" class="drl-composer__submit" data-drl-compose-submit ${state.adding ? 'disabled' : ''}>${state.adding ? '正在添加…' : '添加批注'}</button></div>
    </div>`;
  }

  function renderNote(ann, ledger) {
    const status = ledger ? ledger.status : 'open';
    const canEdit = !!(state.session && state.session.status === 'draft' && !state.busy && !state.adding);
    const originLabel = ann.origin === 'skill' ? 'SKILL 预检' : '我的批注';
    const statusLabel = STATUS_LABELS[status] || status;
    let actions = '';
    if (canEdit || (ledger && state.session && state.session.status === 'delivered')) {
      actions += `<button type="button" class="drl-note__act" data-drl-focus-note="${ann.id}">${ICON_LOCATE}<span>定位</span></button>`;
    }
    if (canEdit) {
      actions += `<button type="button" class="drl-note__act drl-note__act--del" data-drl-delete-ann="${ann.id}">${ICON_TRASH}<span>${ann.origin === 'skill' ? '移除建议' : '删除批注'}</span></button>`;
    }
    if (state.busy || (state.session && state.session.status === 'revising')) {
      actions += `<span style="margin-left:auto;color:#8c7b62;font-size:8px">正在执行…</span>`;
    }
    let evidence = '';
    if (ledger) {
      if (status === 'done') {
        const isQuestion = ann.type === 'question';
        if (!isQuestion) {
          evidence += `<div class="drl-ev"><span class="drl-ev__k">BEFORE</span><span class="drl-ev__v">${esc(ledger.before || '（无）')}</span></div>
            <div class="drl-ev drl-ev--after"><span class="drl-ev__k">AFTER</span><span class="drl-ev__v">${esc(ledger.after || '')}</span></div>`;
        }
        if (ledger.note) evidence += `<p class="drl-note__note">${esc(isQuestion ? `回答：${ledger.note}` : ledger.note)}</p>`;
        const ops = ledger.operations_summary || [];
        if (ops.length) {
          const shown = ops.slice(0, 4);
          evidence += `<ul class="drl-note__ops">${shown.map((op) => `<li>${esc(op)}</li>`).join('')}${ops.length > 4 ? `<li>…其余 ${ops.length - 4} 条改动见「改动对照」</li>` : ''}</ul>`;
        }
      } else {
        evidence += `<p class="drl-note__note" data-kind="${esc(status)}">${status === 'rejected' ? '未采纳：' : '受阻原因：'}${esc(ledger.note || '（模型未说明原因，未计入通过）')}</p>`;
      }
    }
    const quoteHtml = ann.block === '__ALL__' ? '<div class="drl-note__quote">整篇审阅稿</div>' : (ann.quote ? `<div class="drl-note__quote">${esc(ann.quote)}</div>` : '');
    const evidenceHtml = evidence ? `<div class="drl-note__evidence">${evidence}</div>` : '';
    return `<article class="drl-note" data-drl-note="${ann.id}" data-type="${esc(ann.type)}" data-status="${esc(status)}">
      <div class="drl-note__head"><span class="drl-note__no">#${ann.id}</span><span class="drl-note__type">${esc(TYPE_LABELS[ann.type] || ann.type)}</span><span class="drl-note__origin" data-origin="${esc(ann.origin || 'modeler')}">${esc(originLabel)}</span><span class="drl-note__status" data-status="${esc(status)}">${esc(statusLabel)}</span></div>
      <span class="drl-note__where">位置 · ${esc(ann.where || '审阅稿')}</span>
      ${quoteHtml}
      <p class="drl-note__req">${esc(ann.requirement || '')}</p>
      ${actions ? `<div class="drl-note__actions">${actions}</div>` : ''}
      ${evidenceHtml}
    </article>`;
  }

  function resultMarkup(s) {
    const ledger = s.ledger || [];
    const done = ledger.filter((item) => item.status === 'done').length;
    const unresolved = ledger.filter((item) => ['rejected', 'blocked'].includes(item.status)).length;
    const counts = (s.comparison && s.comparison.counts) || {};
    if (s.status === 'delivered') {
      const change = Number(s.delta || 0);
      const cls = change > 0 ? '' : (change < 0 ? ' is-down' : ' is-flat');
      const engine = ENGINE_LABELS[s.engine] || s.engine || 'Skill';
      const checkKeys = ['native_gate', 'mechanical', 'facts', 'format', 'consistency', 'scope'];
      const checkLabels = { mechanical: '覆盖', facts: '事实', format: '格式', consistency: '一致', scope: '范围', native_gate: '原脚本门禁' };
      const checks = checkKeys.map((key) => {
        const value = (s.checks || {})[key] || {};
        return `<span class="drl-pass ${value.status === 'pass' ? '' : 'is-fail'}">${esc(checkLabels[key] || key)}${value.status === 'pass' ? '' : ' FAIL'}</span>`;
      }).join('');
      const resultTitle = s.result_ontology_id
        ? `双检通过 · 已交付干净修订副本 v${s.revision_no}`
        : '双检通过 · 本轮无实体改动，原库未改';
      return `<section class="drl-result" aria-label="交付结果">
        <div class="drl-result__head"><span class="drl-result__icon" aria-hidden="true">${ICON_CHECK}</span><strong class="drl-result__title">${esc(resultTitle)}</strong></div>
        <div class="drl-result__scores"><b>${fmtScore(s.health_after?.score)}</b><span>/100 · 审阅前 ${fmtScore(s.health_before?.score)}</span><em class="${cls}">${signed(change)} 分</em></div>
        <p>${esc(engine)} · 完成 ${done}/${ledger.length} 条${unresolved ? ` · 未采纳/受阻 ${unresolved} 条（均有理由）` : ''} · 返工 ${s.rework_count || 0} 轮 · 实体改动 ${counts.total || 0} 项</p>
        <div class="drl-result__checks">${checks}</div>
        ${s.result_ontology_id ? `<button type="button" class="drl-result__open" data-drl-open-result>打开修订副本 v${s.revision_no}，在编辑器中验收 <span aria-hidden="true">→</span></button>` : `<p style="color:#8eb6ab">本轮均为提问或未产生实体改动，因此没有新建副本；原库未被修改。</p>`}
      </section>`;
    }
    if (s.status === 'rework_failed') {
      const attempts = (s.attempts || []).map((item) => `<div class="drl-attempt"><b>R${esc(item.round)} · ${esc(item.status === 'pass' ? 'PASS' : (item.status === 'model_error' ? '模型异常' : '返工'))}</b><span>${esc(item.detail || '')}</span></div>`).join('');
      return `<section class="drl-result drl-result--fail" aria-label="未交付原因">
        <div class="drl-result__head"><span class="drl-result__icon" aria-hidden="true">${ICON_CROSS}</span><strong class="drl-result__title">双检未通过 · 本轮未交付</strong></div>
        <p>${esc(s.error || '修订未通过自动校验。')}</p>
        ${attempts ? `<div class="drl-attempts">${attempts}</div>` : ''}
        <p>原库与已有本体库均未被修改。可调整批注后重试，或开始新一轮。</p>
      </section>`;
    }
    return '';
  }

  function renderNotesScroll() {
    const wrap = $('#drl-notes-scroll');
    if (!wrap) return;
    if (state.initializing) {
      wrap.innerHTML = `<div class="drl-doc-skeleton">
        <div class="drl-skeleton-line is-short"></div><div class="drl-skeleton-line"></div><div class="drl-skeleton-line is-short"></div>
        <div style="height:12px"></div><div class="drl-skeleton-line"></div><div class="drl-skeleton-line is-short"></div>
      </div>`;
      return;
    }
    if (state.error && !state.session) {
      wrap.innerHTML = '';
      return;
    }
    const s = state.session;
    if (!s) { wrap.innerHTML = ''; return; }
    const ledgerMap = {};
    (s.ledger || []).forEach((item) => { ledgerMap[item.annotation_id] = item; });
    const ordered = annotationOrder(s.annotations || [], s.blocks || []);
    let html = resultMarkup(s) + renderComposer();
    if (!ordered.length) {
      html += `<div class="drl-notes-empty">${ICON_NOTE}<strong>还没有批注</strong><span>在中间的审阅稿里选中文字，或点段落左侧的 ＋ 写下要求；也可以直接点「＋ 整篇意见」。<br>没有批注授权，Skill 不会改任何东西。</span></div>`;
    } else {
      html += ordered.map((ann) => renderNote(ann, ledgerMap[ann.id] || null)).join('');
    }
    wrap.innerHTML = html;
  }

  function renderNotesFoot() {
    const foot = $('#drl-notes-foot');
    if (!foot) return;
    const s = state.session;
    if (!s) { foot.innerHTML = ''; return; }
    const total = (s.annotations || []).length;
    const running = state.busy || s.status === 'revising';
    if (running) {
      foot.innerHTML = `<div class="drl-footline"><span><b>${total} 条批注</b> 已授权</span><span>只改授权处 · 不合格不交付</span></div>
        <div class="drl-foot-actions"><button type="button" class="drl-run" disabled><span class="drl-run__spinner" aria-hidden="true"></span>正在逐条修订并双检…</button></div>`;
      return;
    }
    if (s.status === 'delivered') {
      foot.innerHTML = `<div class="drl-footline"><span><b>本轮已交付并冻结</b> · 不跨版本复用批注</span><span><em>${ENGINE_LABELS[s.engine] || s.engine || 'Skill'}</em></span></div>
        <div class="drl-foot-actions"><button type="button" class="drl-run drl-run--ghost" data-drl-new-round style="flex:1">开始新一轮审阅 ↻</button></div>`;
      return;
    }
    if (s.status === 'draft') {
      const disabled = !total || state.adding;
      foot.innerHTML = `<div class="drl-footline"><span><b>${total} 条批注</b> 已授权 · 未点到之处不改</span><span>双检不过不交付</span></div>
        <div class="drl-foot-actions"><button type="button" class="drl-run" data-drl-run ${disabled ? 'disabled' : ''} ${total ? '' : 'title="请先添加至少一条批注"'}>${total ? `开始逐条修订与双检 →` : '请先添加至少一条批注'}</button></div>`;
      return;
    }
    foot.innerHTML = `<div class="drl-footline"><span><b>本轮未交付</b> · 原库未被修改</span><span>${total} 条批注可调整</span></div>
      <div class="drl-foot-actions"><button type="button" class="drl-run drl-run--ghost" data-drl-new-round>新一轮</button><button type="button" class="drl-run" data-drl-run>重新执行修订与双检 →</button></div>`;
  }

  /* ------------------------------------------------------------------------
     定位、批注编辑与提交
     ------------------------------------------------------------------------ */
  function locateNote(id) {
    document.querySelectorAll('.drl-note.is-flash').forEach((node) => node.classList.remove('is-flash'));
    const note = document.querySelector(`.drl-note[data-drl-note="${Number(id)}"]`);
    if (!note) return;
    note.scrollIntoView({ behavior: 'smooth', block: 'center' });
    window.requestAnimationFrame(() => note.classList.add('is-flash'));
    window.setTimeout(() => note.classList.remove('is-flash'), 1900);
  }

  function locateBlock(blockId) {
    if (blockId === '__ALL__') return;
    if (state.docMode !== 'review') {
      state.docMode = 'review';
      state.pinSessionTop = false;
      renderWorkbench();
    }
    window.setTimeout(() => {
      document.querySelectorAll('.drl-block.is-flash').forEach((node) => node.classList.remove('is-flash'));
      const block = document.querySelector(`.drl-block[data-block="${blockId}"]`);
      if (!block) return;
      block.scrollIntoView({ behavior: 'smooth', block: 'center' });
      window.requestAnimationFrame(() => block.classList.add('is-flash'));
      window.setTimeout(() => block.classList.remove('is-flash'), 1800);
    }, 0);
  }

  function openComposer(block, quote = '') {
    const s = state.session;
    if (!s || s.status !== 'draft' || state.busy || state.adding) return;
    state.composer = { block, quote, type: 'revise', text: '', error: '' };
    state.composerError = '';
    state.pinNotesTop = true;
    renderWorkbench();
    focusComposer();
  }

  function cancelComposer() {
    if (state.adding) return;
    state.composer = null;
    state.composerError = '';
    renderWorkbench();
  }

  async function submitAnnotation() {
    const c = state.composer;
    if (!c || state.adding) return;
    const requirement = String(c.text || '').trim();
    if (!requirement) {
      c.error = '请写清修改要求：批注是唯一的修改授权。';
      renderWorkbench();
      focusComposer();
      return;
    }
    state.adding = true;
    state.composerError = '';
    c.error = '';
    renderWorkbench();
    try {
      const result = await api(`${API}/sessions/${encodeURIComponent(state.session.id)}/annotations`, {
        method: 'POST',
        body: JSON.stringify({ type: c.type, block: c.block, quote: c.quote || '', requirement }),
      });
      state.adding = false;
      state.session = result;
      state.composer = null;
      state.composerError = '';
      renderWorkbench();
      syncAgentView(`已在公共智能体里把批注绑定到当前快照：本轮共 ${(result.annotations || []).length} 条批注。可以继续说「开始修订」，或直接点模板里的「开始逐条修订与双检」。`);
      toast('批注已添加并绑定当前轮次快照。', 'success', 2400);
    } catch (error) {
      state.adding = false;
      if (state.composer) state.composer.error = error.message || '添加批注失败';
      else state.composerError = error.message || '添加批注失败';
      renderWorkbench();
      focusComposer();
    }
  }

  async function removeAnnotation(id) {
    if (!state.session || state.adding) return;
    try {
      const result = await api(`${API}/sessions/${encodeURIComponent(state.session.id)}/annotations/${Number(id)}`, { method: 'DELETE' });
      state.session = result;
      renderWorkbench();
      syncAgentView(`已移除一条批注，当前还剩 ${(result.annotations || []).length} 条授权批注。`);
    } catch (error) {
      toast(error.message || '移除批注失败', 'error');
    }
  }

  async function runRevision() {
    const current = state.session;
    if (!current || state.busy || !['draft', 'rework_failed'].includes(current.status)) return;
    if (!(current.annotations || []).length) {
      toast('请先添加至少一条批注，批注是唯一的修改授权。', 'warn');
      return;
    }
    state.busy = true;
    state.composer = null;
    state.error = '';
    state.docMode = 'review';
    state.session = { ...current, status: 'revising', ledger: [], checks: {}, error: '', attempts: [] };
    state.pinSessionTop = true;
    renderWorkbench();
    try {
      const result = await api(`${API}/sessions/${encodeURIComponent(current.id)}/revise`, { method: 'POST' });
      state.busy = false;
      state.session = result;
      state.docMode = result.status === 'delivered' ? 'compare' : 'review';
      state.pinSessionTop = true;
      await loadStatus();
      renderWorkbench();
      if (result.status === 'delivered') {
        syncAgentView(result.result_ontology_id
          ? `doc-review-loop 已通过双检并交付干净修订副本 v${result.revision_no}：建模就绪度 ${result.health_before.score} → ${result.health_after.score}（${signed(result.delta)}），原库保持不变。可点模板里的「打开修订副本」继续建模。`
          : 'doc-review-loop 双检通过，本轮只有回答或未产生实体改动，原库未被修改。');
        toast(result.result_ontology_id
          ? `双检通过：已交付修订副本 v${result.revision_no}，建模就绪度 ${result.health_before.score} → ${result.health_after.score}。`
          : '双检通过：本轮没有实体改动，原库未被修改。', 'success', 4800);
      } else {
        syncAgentView('本轮 doc-review-loop 未通过双检，未交付副本，原库未被修改。请查看模板中的返工记录，调整批注后重试。');
        toast('双检未通过，本轮未交付。请查看右栏原因与返工记录。', 'error', 5200);
      }
    } catch (error) {
      state.busy = false;
      try {
        const fresh = await api(`${API}/sessions/${encodeURIComponent(current.id)}`);
        state.session = fresh;
      } catch (reloadError) {
        state.session = current;
      }
      renderWorkbench();
      syncAgentView('执行修订时出现异常，本轮尚未交付，原库未被修改。请查看模板状态后重试。');
      toast(error.message || '执行修订失败', 'error', 5600);
    }
  }

  async function startNewRound() {
    if (state.busy || state.initializing || !state.ontologyId) return;
    // 内嵌在公共智能体时，新一轮也走同一问答入口，让对话记忆与模板保持同一会话引用。
    if (isEmbeddedActive() && window.SwmGlobalAgent && typeof window.SwmGlobalAgent.send === 'function') {
      window.SwmGlobalAgent.send('重新审阅当前本体');
      return;
    }
    const targetId = state.ontologyId;
    const token = ++state.initToken;
    state.initializing = true;
    state.session = null;
    state.composer = null;
    state.error = '';
    state.docMode = 'review';
    renderWorkbench();
    try {
      const session = await api(`${API}/sessions`, { method: 'POST', body: JSON.stringify({ ontology_id: targetId }) });
      if (token !== state.initToken) return;
      state.session = session;
      state.initializing = false;
      state.busy = false;
      await loadStatus();
      renderWorkbench();
      toast(`已从最新保存版本开启第 ${session.revision_no} 轮，旧批注不会复用。`, 'info', 2800);
    } catch (error) {
      if (token !== state.initToken) return;
      state.initializing = false;
      state.error = error.message || '开始新一轮失败';
      renderWorkbench();
    }
  }

  async function openResult() {
    const s = state.session;
    const target = s && s.result_ontology_id;
    if (!target) return;
    const bridge = window.SwmOntology;
    const revision = s.revision_no;
    closeWorkbench({ restoreFocus: false });
    if (bridge && typeof bridge.openLibrary === 'function') {
      try {
        const opened = await bridge.openLibrary(target);
        if (opened) toast(`已打开干净的修订副本 v${revision}。原库保持不变，可在此副本上继续建模或开启新一轮审阅。`, 'success', 5200);
      } catch (error) {
        toast(error.message || '打开修订副本失败', 'error');
      }
    } else {
      window.location.href = `/module/swm-ontology?library=${encodeURIComponent(target)}`;
    }
  }

  /* ------------------------------------------------------------------------
     事件绑定
     ------------------------------------------------------------------------ */
  function bindEvents() {
    const open = $('#drl-open');
    if (open) open.addEventListener('click', openWorkbench);
    const overlay = $('#drl-overlay');
    if (!overlay) return;

    overlay.addEventListener('click', async (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const closer = target.closest('[data-drl-close]');
      if (closer && overlay.contains(closer)) { closeWorkbench(); return; }
      const retry = target.closest('[data-drl-retry]');
      if (retry) { loadWorkbenchSession(); return; }
      const typeButton = target.closest('[data-drl-type]');
      if (typeButton) {
        if (state.composer && !state.adding) {
          state.composer.type = typeButton.dataset.drlType;
          renderWorkbench();
          focusComposer();
        }
        return;
      }
      if (target.closest('[data-drl-close-composer]')) { cancelComposer(); return; }
      if (target.closest('[data-drl-compose-submit]')) { submitAnnotation(); return; }
      const annotateBlock = target.closest('[data-drl-annotate-block]');
      if (annotateBlock) { openComposer(annotateBlock.dataset.drlAnnotateBlock, ''); return; }
      if (target.closest('[data-drl-annotate-all]')) { openComposer('__ALL__', '整篇审阅稿'); return; }
      const mode = target.closest('[data-drl-docmode]');
      if (mode) {
        state.docMode = mode.dataset.drlDocmode === 'compare' ? 'compare' : 'review';
        renderWorkbench();
        return;
      }
      const remove = target.closest('[data-drl-delete-ann]');
      if (remove) { event.preventDefault(); removeAnnotation(remove.dataset.drlDeleteAnn); return; }
      const focusNote = target.closest('[data-drl-focus-note]');
      if (focusNote) {
        const ann = (state.session?.annotations || []).find((item) => String(item.id) === String(focusNote.dataset.drlFocusNote));
        if (ann) locateBlock(ann.block);
        return;
      }
      const mark = target.closest('.drl-hl[data-drl-ann]');
      if (mark) { locateNote(mark.dataset.drlAnn); return; }
      const run = target.closest('[data-drl-run]');
      if (run) { if (!run.disabled) runRevision(); return; }
      if (target.closest('[data-drl-new-round]')) { startNewRound(); return; }
      if (target.closest('[data-drl-open-result]')) { openResult(); return; }
    });

    overlay.addEventListener('mouseup', (event) => {
      const s = state.session;
      if (!s || s.status !== 'draft' || state.busy || state.adding || state.initializing) return;
      const target = event.target;
      if (target instanceof Element && target.closest('button, textarea, input, .drl-composer, .drl-notes')) return;
      const selection = window.getSelection();
      if (!selection || selection.isCollapsed || !selection.rangeCount) return;
      const quote = selection.toString().trim();
      if (!quote) return;
      const anchor = selection.anchorNode && selection.anchorNode.parentElement;
      const focus = selection.focusNode && selection.focusNode.parentElement;
      const anchorBlock = anchor ? anchor.closest('.drl-block') : null;
      const focusBlock = focus ? focus.closest('.drl-block') : null;
      const anchorText = anchor ? anchor.closest('.drl-block__text') : null;
      const focusText = focus ? focus.closest('.drl-block__text') : null;
      if (!anchorBlock || anchorBlock !== focusBlock || !anchorText || !focusText) return;
      if (anchorBlock.classList.contains('drl-block--cover')) return;
      const blockId = anchorBlock.dataset.block;
      const block = (s.blocks || []).find((item) => item.id === blockId);
      if (!block) return;
      const clean = quote.replace(/\s+/g, ' ');
      let candidate = quote;
      if (!block.text.includes(candidate)) {
        candidate = clean;
        if (!block.text.includes(candidate)) {
          toast('跨行选区含排版空白，未能在建模稿中精确定位。请缩小选区或批注整段。', 'warn', 3800);
          return;
        }
      }
      if (candidate.length > 500) {
        toast('选中的原文超过 500 字，请缩小选区或点击段落 ＋ 批注整段。', 'warn', 3400);
        return;
      }
      if (selection.removeAllRanges) selection.removeAllRanges();
      openComposer(blockId, candidate);
    });

    overlay.addEventListener('input', (event) => {
      const target = event.target;
      if (!(target instanceof HTMLTextAreaElement) || target.id !== 'drl-compose-text' || !state.composer) return;
      state.composer.text = target.value;
      if (state.composer.error) {
        state.composer.error = '';
        const box = target.closest('.drl-composer');
        const errorNode = box ? $('.drl-composer__error', box) : null;
        if (errorNode) errorNode.remove();
      }
    });

    overlay.addEventListener('keydown', (event) => {
      const target = event.target;
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && target instanceof HTMLTextAreaElement && target.id === 'drl-compose-text') {
        event.preventDefault();
        submitAnnotation();
      }
    });

    document.addEventListener('keydown', (event) => {
      if (!state.open || event.key !== 'Escape') return;
      event.preventDefault();
      event.stopPropagation();
      if (state.composer) cancelComposer();
      else closeWorkbench();
    }, true);

    window.addEventListener('swm:ontology-loaded', (event) => {
      const detail = event.detail || {};
      if (!detail.id) return;
      if (detail.id !== state.ontologyId) {
        state.ontologyId = detail.id;
        state.ontologyName = detail.name || '';
        state.session = null;
        state.composer = null;
        state.error = '';
        state.status = null;
        state.statusError = '';
        if (state.open && !state.busy && !state.initializing) closeWorkbench({ restoreFocus: false });
        renderRibbonLoading('正在体检…');
        loadStatus();
      }
    });
    window.addEventListener('swm:ontology-list-updated', () => {
      if (state.ontologyId) loadStatus();
    });
  }

  function init() {
    bindEvents();
    const panel = $('#ga-panel');
    const overlay = $('#drl-overlay');
    if (panel && overlay && overlay.parentElement !== panel) {
      panel.insertBefore(overlay, $('#ga-messages'));
    }
    // 唯一的公共入口是右下角 SWM 智能体：全局智能体脚本在收到模板答案后调用这里。
    window.SwmOntologySkill = Object.freeze({
      openFromAgent,
      hideFromAgent,
      isActive: isEmbeddedActive,
      currentSession() { return state.session; },
    });
    const active = document.querySelector('.studio-lib.is-active');
    if (active && active.dataset.libraryId) {
      state.ontologyId = active.dataset.libraryId;
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
