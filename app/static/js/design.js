/* ==========================================================================
   design.js — 产品设计工作台
   五阶段概览 / 50 项工作底稿 / 产品矩阵与节点标定 / 评审确认发布
   ========================================================================== */
(() => {
  'use strict';

  const root = document.querySelector('[data-design-app]');
  if (!root) return;

  const $ = (selector, context = document) => context.querySelector(selector);
  const $$ = (selector, context = document) => Array.from(context.querySelectorAll(selector));

  const ICONS = {
    check: '<path d="m3.2 8.3 2.9 2.9 6.8-7" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>',
    plus: '<path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round"/>',
    trash: '<path d="M3 4.5h10M6 4.5V3h4v1.5M4.5 4.5l.6 8h5.8l.6-8M6.8 7v3M9.2 7v3" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>',
    lock: '<rect x="3" y="7" width="10" height="6.6" rx="1.7" fill="none" stroke="currentColor" stroke-width="1.25"/><path d="M5.2 7V5.2a2.8 2.8 0 0 1 5.6 0V7M8 9.4v1.8" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round"/>',
    alert: '<path d="M8 2.2 14.2 13.3H1.8zM8 6.1v3.4" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/><circle cx="8" cy="11.25" r=".65" fill="currentColor"/>',
    file: '<path d="M3 2.2h6.8L12.8 5v8.8H3zM9.6 2.3v3h3M5.3 7.8h5.4M5.3 10.1h5.4M5.3 12.3h3.1" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>',
    eye: '<path d="M1.8 8s2.3-4 6.2-4 6.2 4 6.2 4-2.3 4-6.2 4S1.8 8 1.8 8Z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/><circle cx="8" cy="8" r="1.7" fill="none" stroke="currentColor" stroke-width="1.2"/>',
    refresh: '<path d="M13.2 6.4A5.5 5.5 0 1 0 13 10M13.2 2.8v3.8h-3.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>',
    shield: '<path d="M8 1.9 13 3.8v4.1c0 3-2 5.1-5 6.2-3-1.1-5-3.2-5-6.2V3.8zM5.5 8l1.8 1.8 3.3-3.6" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/>',
    checkCircle: '<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="m5.2 8.15 1.9 1.95 3.7-4.05" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>',
    arrow: '<path d="M2.5 8h10M9 4.5 12.5 8 9 11.5" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>',
    matrix: '<path d="M2.4 3h3v10h-3zM6.5 3h3.1v10H6.5zM10.7 3h2.9v10h-2.9z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/><path d="M2.4 6h11.2M2.4 10h11.2" fill="none" stroke="currentColor" stroke-width="1" opacity=".55"/>',
    layers: '<path d="m8 2 5.6 3L8 8 2.4 5zM2.5 8 8 11l5.5-3M2.5 10.8 8 13.8l5.5-3" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>',
    edit: '<path d="m3 11.2-.4 2.2 2.2-.4L12.9 5 11 3.1zM10 4.1l1.9 1.9" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linejoin="round"/>',
  };
  const icon = (name) => `<svg viewBox="0 0 16 16" aria-hidden="true">${ICONS[name] || ''}</svg>`;

  const esc = (value) => String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

  const STATE_LABELS = { pending: '待开始', in_progress: '进行中', done: '已完成' };
  const GATE_SECTION = { report: 'dw-gov-report', internal: 'dw-gov-internal', dual: 'dw-gov-dual', confirmation: 'dw-gov-confirm', release: 'dw-gov-release' };
  const PHASE_COLORS = { cyan: '34, 211, 238', blue: '96, 165, 250', violet: '167, 139, 250', teal: '45, 212, 191' };
  const BEHAVIOR_EN = { '监测': 'MONITOR', '决策支持': 'DECISION SUPPORT', '决策': 'DECIDE', '执行': 'EXECUTE', '监督': 'SUPERVISE' };
  const ROLE_EN = { '领导': 'LEADER', '综合部门': 'GENERAL DEPT', '职能与业务部门': 'FUNCTIONAL / BUSINESS' };
  const WEIGHTS = { value: 0.35, frequency: 0.25, data_availability: 0.2, feasibility: 0.2 };
  const SCORE_KEYS = ['value', 'frequency', 'data_availability', 'feasibility'];
  const SCORE_LABELS = { value: '业务价值', frequency: '发生频率', data_availability: '信息数据可得性', feasibility: '落地可行性' };
  const THRESHOLD = 80;

  const state = {
    catalog: null,
    itemMap: {},
    projects: [],
    currentId: null,
    payload: null,
    view: 'overview',
    stage: 1,
    selectedItem: '1.1',
    dirty: false,
    matrixDraft: null,
    matrixDirty: false,
    busy: 0,
    report: null,
  };

  // -------------------------------------------------------------------------
  // Utilities · API · busy · toast
  // -------------------------------------------------------------------------
  async function api(url, options = {}) {
    const headers = { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}) };
    const response = await fetch(url, { ...options, headers: { ...headers, ...(options.headers || {}) } });
    let data = null;
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      try { data = await response.json(); } catch (_) { data = null; }
    } else {
      try { data = await response.text(); } catch (_) { data = null; }
    }
    if (!response.ok) {
      let message = `请求失败（${response.status}）`;
      let errors = [];
      const detail = data && typeof data === 'object' ? data.detail : null;
      if (typeof detail === 'string') message = detail;
      else if (Array.isArray(detail)) {
        message = '提交的数据未通过校验';
        errors = detail.map((item) => `${(item.loc || []).slice(-1)[0] || '字段'}：${item.msg || ''}`);
      } else if (detail && typeof detail === 'object') {
        message = detail.message || message;
        errors = Array.isArray(detail.errors) ? detail.errors : [];
      }
      const error = new Error(message);
      error.status = response.status;
      error.errors = errors;
      throw error;
    }
    return data;
  }

  function startBusy(text = '正在处理…') {
    state.busy += 1;
    const layer = $('#dw-busy');
    $('#dw-busy-text').textContent = text;
    layer.hidden = false;
  }
  function stopBusy() {
    state.busy = Math.max(0, state.busy - 1);
    if (state.busy === 0) $('#dw-busy').hidden = true;
  }

  let toastTimer = null;
  function toast(message, type = 'info') {
    const element = $('#dw-toast');
    if (!element) return;
    element.textContent = message;
    element.className = `dw-toast is-show${type === 'error' ? ' is-error' : type === 'success' ? ' is-success' : ''}`;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => { element.className = 'dw-toast'; }, type === 'error' ? 5200 : 3600);
  }
  function showError(error) {
    const extra = error && Array.isArray(error.errors) && error.errors.length
      ? `：${error.errors[0]}${error.errors.length > 1 ? `（另有 ${error.errors.length - 1} 项）` : ''}`
      : '';
    toast(`${error.message || '操作失败'}${extra}`, 'error');
  }

  const pad2 = (n) => String(n).padStart(2, '0');
  function parseTime(value) {
    if (!value) return null;
    const date = new Date(String(value).replace(' ', 'T'));
    return Number.isNaN(date.getTime()) ? null : date;
  }
  function fmtShort(value) {
    const date = parseTime(value);
    if (!date) return value || '';
    return `${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  }
  function fmtFull(value) {
    const date = parseTime(value);
    if (!date) return value || '';
    return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  }
  function todayLocal() {
    const now = new Date();
    return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
  }

  function currentItem() { return state.itemMap[state.selectedItem] || null; }
  function projectUrl(suffix = '') { return `/api/design/projects/${encodeURIComponent(state.currentId)}${suffix}`; }
  function phaseOf(id) { return state.catalog.phases.find((phase) => phase.id === id); }
  function statusBadge(status, compact = false) {
    const cls = status === 'done' ? 'success' : status === 'in_progress' ? 'active' : 'pending';
    return `<span class="dw-badge dw-badge--${cls}">${compact ? '' : '<i></i>'}${STATE_LABELS[status] || status}</span>`;
  }

  // -------------------------------------------------------------------------
  // Loading & project switching
  // -------------------------------------------------------------------------
  function syncProjectSummary() {
    if (!state.payload) return;
    const payload = state.payload;
    const existing = state.projects.find((item) => item.id === payload.project.id);
    const summary = {
      ...payload.project,
      ...payload.stats,
      status_label: payload.governance.status_label,
      latest_version: payload.governance.latest_release ? payload.governance.latest_release.version : '',
    };
    if (existing) Object.assign(existing, summary);
    else state.projects.unshift(summary);
  }

  function renderProjectPicker() {
    const select = $('#dw-project-select');
    if (!select) return;
    select.innerHTML = state.projects.map((project) => {
      const prefix = project.is_sample ? '演示样例 · ' : '';
      return `<option value="${esc(project.id)}">${esc(prefix + project.name)}</option>`;
    }).join('');
    if (state.currentId) select.value = state.currentId;
  }

  function updateTabsMeta() {
    if (!state.payload) return;
    const { stats, matrix, governance } = state.payload;
    const doneGates = governance.gates.filter((gate) => gate.status === 'done').length;
    $('#dw-tab-meta-workbench').textContent = `${stats.done}/${stats.total}`;
    $('#dw-tab-meta-matrix').textContent = `${matrix.selected_count}/${matrix.candidate_count}`;
    $('#dw-tab-meta-governance').textContent = governance.latest_release ? governance.latest_release.version : `${doneGates}/5`;
  }

  function updateTabUI() {
    $$('.dw-tab', root).forEach((tab) => {
      const active = tab.dataset.view === state.view;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
      tab.tabIndex = active ? 0 : -1;
    });
    $$('[data-view-panel]', root).forEach((panel) => { panel.hidden = panel.dataset.viewPanel !== state.view; });
  }

  function confirmLeaveCurrent() {
    if (state.view === 'workbench' && state.dirty) {
      if (!window.confirm('当前工作底稿有未保存的修改，离开后将丢失。确定继续吗？')) return false;
    }
    if (state.view === 'matrix' && state.matrixDirty) {
      if (!window.confirm('节点标定有尚未保存的修改，离开后将丢失。确定继续吗？')) return false;
    }
    return true;
  }

  function renderActiveView() {
    if (!state.payload) return;
    const panel = $(`[data-view-panel="${state.view}"]`);
    if (!panel) return;
    if (state.view === 'overview') panel.innerHTML = renderOverview();
    else if (state.view === 'workbench') { state.dirty = false; renderWorkbench(); }
    else if (state.view === 'matrix') { renderMatrix(); }
    else if (state.view === 'governance') { panel.innerHTML = renderGovernance(); }
    updateTabsMeta();
  }

  function setView(view, { confirm = true, scroll = false } = {}) {
    if (!state.catalog) return false;
    if (view === state.view) { updateTabUI(); return true; }
    if (confirm && !confirmLeaveCurrent()) return false;
    state.dirty = false;
    state.matrixDirty = false;
    state.matrixDraft = null;
    state.view = view;
    updateTabUI();
    renderActiveView();
    if (scroll) $('#workbench')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return true;
  }

  function refreshPayload(payload, { resetMatrix = true } = {}) {
    const scrollX = window.scrollX;
    const scrollY = window.scrollY;
    state.payload = payload;
    if (payload && payload.project) state.currentId = payload.project.id;
    if (resetMatrix) { state.matrixDraft = null; state.matrixDirty = false; }
    syncProjectSummary();
    renderProjectPicker();
    renderKpis();
    renderActiveView();
    // 局部重绘后保持用户所在位置，避免闭环/保存一条意见后被拉回页面顶部。
    window.scrollTo(scrollX, scrollY);
    window.requestAnimationFrame(() => window.scrollTo(scrollX, scrollY));
  }

  async function loadProject(projectId, { reset = true, keepView = true } = {}) {
    const payload = await api(`/api/design/projects/${encodeURIComponent(projectId)}`);
    state.currentId = projectId;
    state.payload = payload;
    if (!keepView) state.view = 'overview';
    if (reset) {
      state.stage = 1;
      state.selectedItem = '1.1';
      state.dirty = false;
      state.matrixDraft = null;
      state.matrixDirty = false;
    }
    state.report = null;
    window.localStorage.setItem('dw.project', projectId);
    syncProjectSummary();
    renderProjectPicker();
    renderKpis();
    updateTabUI();
    renderActiveView();
  }

  async function init() {
    bindStaticEvents();
    try {
      startBusy('正在读取设计指南与项目…');
      const [catalog, list] = await Promise.all([api('/api/design/catalog'), api('/api/design/projects')]);
      state.catalog = catalog;
      state.itemMap = Object.fromEntries(catalog.items.map((item) => [item.code, item]));
      state.projects = list.projects || [];
      if (!state.projects.length) {
        renderKpis();
        $('#dw-panel-overview').innerHTML = `<div class="dw-empty"><span class="dw-empty__icon">${icon('layers')}</span><strong class="dw-empty__title">还没有设计项目</strong><p class="dw-empty__desc">新建一个空白项目，从导入商务获客线索开始五阶段设计。</p><div class="dw-empty__actions"><button type="button" class="btn btn--primary dw-btn" data-action="open-project-dialog">新建项目</button></div></div>`;
        return;
      }
      let saved = null;
      try { saved = window.localStorage.getItem('dw.project'); } catch (_) { saved = null; }
      const initial = state.projects.find((project) => project.id === saved) || state.projects.find((project) => project.is_sample) || state.projects[0];
      await loadProject(initial.id);
    } catch (error) {
      showError(error);
      $('#dw-panel-overview').innerHTML = `<div class="dw-empty"><span class="dw-empty__icon">${icon('alert')}</span><strong class="dw-empty__title">设计工作台暂时无法读取</strong><p class="dw-empty__desc">${esc(error.message || '请确认本地服务已启动后刷新页面。')}</p><div class="dw-empty__actions"><button type="button" class="btn btn--ghost dw-btn" onclick="window.location.reload()">重新加载</button></div></div>`;
    } finally {
      stopBusy();
    }
  }

  // -------------------------------------------------------------------------
  // KPIs
  // -------------------------------------------------------------------------
  function ringHtml(percent, large = false) {
    const size = large ? 104 : 68;
    const radius = large ? 44 : 28;
    const stroke = large ? 4.5 : 5;
    const center = size / 2;
    const circumference = 2 * Math.PI * radius;
    const offset = circumference * (1 - Math.max(0, Math.min(100, percent)) / 100);
    const gradientId = large ? 'dw-ring-grad-lg' : 'dw-ring-grad';
    return `<div class="dw-ring${large ? ' dw-ring--lg' : ''}" aria-hidden="true">
      <svg viewBox="0 0 ${size} ${size}"><defs><linearGradient id="${gradientId}" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="#67e8f9"/><stop offset="100%" stop-color="#34d399"/></linearGradient></defs>
        <circle class="dw-ring__track" cx="${center}" cy="${center}" r="${radius}"/>
        <circle class="dw-ring__fill" cx="${center}" cy="${center}" r="${radius}" stroke="url(#${gradientId})" stroke-dasharray="${circumference.toFixed(2)}" stroke-dashoffset="${offset.toFixed(2)}" stroke-width="${stroke}"/>
      </svg><div class="dw-ring__label"><b>${Math.round(percent)}</b><span>%</span></div></div>`;
  }

  function renderKpis() {
    const container = $('#dw-kpis');
    if (!container) return;
    if (!state.payload) {
      container.innerHTML = '<div class="dw-kpi dw-kpi--progress"><span class="dw-kpi__sub">正在读取项目指标…</span></div>';
      return;
    }
    const { stats, governance: gov } = state.payload;
    const open = gov.open_issues;
    container.innerHTML = `
      <div class="dw-kpi dw-kpi--progress">
        ${ringHtml(stats.completion)}
        <div>
          <span class="dw-kpi__label">工作底稿完成度</span>
          <div class="dw-kpi__value">${stats.done}<small>/ ${stats.total} 项</small></div>
          <span class="dw-kpi__sub">已完成计 1、进行中计 0.5 · 共 ${stats.total} 项指南底稿</span>
        </div>
      </div>
      <div class="dw-kpi">
        <span class="dw-kpi__label"><i></i>已完成</span>
        <div class="dw-kpi__value">${stats.done}<small>项</small></div>
        <span class="dw-kpi__sub">通过结构与完整性校验</span>
      </div>
      <div class="dw-kpi">
        <span class="dw-kpi__label"><i></i>进行中</span>
        <div class="dw-kpi__value">${stats.in_progress}<small>项</small></div>
        <span class="dw-kpi__sub">已保存草稿，尚待完成</span>
      </div>
      <div class="dw-kpi">
        <span class="dw-kpi__label"><i></i>待开始</span>
        <div class="dw-kpi__value">${stats.pending}<small>项</small></div>
        <span class="dw-kpi__sub">等待填写或由受控流程办理</span>
      </div>
      <div class="dw-kpi${open === 0 ? ' is-clear' : ''}">
        <span class="dw-kpi__label"><i></i>待闭环评审意见</span>
        <div class="dw-kpi__value">${open}<small>条</small></div>
        <span class="dw-kpi__sub">${open === 0 ? '评审意见均已处理闭环' : '内部评审 + 目标用户双线'}</span>
      </div>`;
  }

  // -------------------------------------------------------------------------
  // OVERVIEW
  // -------------------------------------------------------------------------
  function renderOverview() {
    const { phases, governance: gov, matrix, project, stats } = state.payload;
    const stageHtml = phases.map((phase) => {
      const stateText = phase.state === 'completed' ? '已完成' : phase.state === 'active' ? '进行中' : '待开始';
      const stateClass = phase.state === 'completed' ? 'completed' : phase.state === 'active' ? 'active' : 'pending';
      return `<button type="button" class="dw-stage dw-stage--${esc(phase.accent)}" data-goto-phase="${phase.id}" aria-label="进入阶段 ${phase.id} ${esc(phase.title)}，完成 ${phase.done}/${phase.count} 项">
        <span class="dw-stage__top"><span class="dw-stage__num">0${phase.id}</span><span class="dw-stage__state dw-stage__state--${stateClass}">${stateText}</span></span>
        <span class="dw-stage__title">${esc(phase.title)}</span>
        <span class="dw-stage__en">${esc(phase.en)}</span>
        <span class="dw-stage__short">${esc(phase.short)}</span>
        <span class="dw-stage__bar"><i style="width:${phase.progress}%"></i></span>
        <span class="dw-stage__foot"><span><b>${phase.done}</b> / ${phase.count} 项完成</span><span class="dw-stage__go">进入 →</span></span>
      </button>`;
    }).join('');

    const dl = state.payload.deliverables;
    const ipoRows = dl['4.1.3'] && dl['4.1.3'].content && Array.isArray(dl['4.1.3'].content.ipo) ? dl['4.1.3'].content.ipo : [];
    const latest = gov.latest_release;
    const traceSteps = [
      { label: '目标用户', value: project.org_name, ref: '1.2 · 2.3.1', code: '1.2' },
      { label: '最小行业', value: project.industry, ref: '2.2.1', code: '2.2.1' },
      { label: '锁定领域', value: project.domain, ref: '2.4.1', code: '2.4.1' },
      { label: '流程 IPO', value: ipoRows.length ? `${ipoRows.length} 个角色岗位环节` : '待梳理', ref: '4.1.3', code: '4.1.3' },
      { label: '产品矩阵', value: matrix.candidate_count ? `${matrix.candidate_count} 个智能体功能节点` : '待构建', ref: '4.2.4 · 4.3', code: '4.2.4' },
      { label: '当期交付', value: matrix.selected_count ? `${matrix.selected_count} 个选定节点` : '待标定', ref: '5.1 · 节点标定', code: '5.1' },
      { label: '发布版本', value: latest ? `${latest.version} · 摘要 ${latest.digest}` : '尚未发布', ref: latest ? `已受控发布 · ${latest.created_at.slice(5, 10)}` : '5.7.5 · 等待评审确认', code: '5.7.5', final: true },
    ];
    const traceHtml = traceSteps.map((step, index) => `<button type="button" class="dw-trace__node${step.final ? ' is-final' : ''}" data-select-item="${esc(step.code)}" title="打开 ${esc(step.ref)}">
        <span class="dw-trace__idx">0${index + 1}</span>
        <span class="dw-trace__label">${esc(step.label)}</span>
        <span class="dw-trace__value${step.value ? '' : ' is-empty'}">${esc(step.value || '待填写')}</span>
        <span class="dw-trace__ref">${esc(step.ref)}</span>
      </button>`).join('');

    const gatesHtml = gov.gates.map((gate) => {
      const iconName = gate.status === 'done' ? 'check' : gate.status === 'active' ? 'refresh' : 'lock';
      return `<button type="button" class="dw-gate is-${gate.status}" data-gov-jump="${esc(gate.key)}" title="前往${esc(gate.label)}" style="width:100%;border:0;background:transparent;text-align:left;padding-left:0;padding-right:0;">
        <span class="dw-gate__icon">${icon(iconName)}</span>
        <span class="dw-gate__text"><span class="dw-gate__label">${esc(gate.label)}</span><span class="dw-gate__detail">${esc(gate.detail)}</span></span>
      </button>`;
    }).join('');

    let nextHtml = '';
    const currentGate = gov.gates.find((gate) => gate.status !== 'done');
    if (!currentGate) {
      const meta = latest ? latest.meta || {} : {};
      nextHtml = `<div class="dw-next is-clear">
        <div class="dw-next__eyebrow">RELEASED · 已受控移交</div>
        <div class="dw-next__title">${latest ? `已发布 ${esc(latest.version)}，基线已锁定` : '设计成果已受控移交'}</div>
        <p class="dw-next__desc">${latest ? `成果包摘要 ${esc(latest.digest)} · 移交至 ${esc(meta.handoff_to || '产品生成阶段')}。如需修改，请登记独立设计变更。` : '设计包已移交，后续变更须走正式设计变更流程。'}</p>
        <div class="dw-next__actions"><button type="button" class="btn btn--ghost dw-btn dw-btn--tiny" data-gov-jump="release">查看发布记录</button><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-action="open-change-dialog">发起设计变更</button></div>
      </div>`;
    } else {
      let title = '';
      let items = [];
      if (currentGate.key === 'report') { title = '下一关 · 生成设计完整报告'; items = ['还需完成前置工作底稿，系统会列出未完成项。']; }
      else if (currentGate.key === 'internal') { title = '下一关 · 内部评审签出'; items = gov.internal.open === 0 && !gov.internal.blockers.length ? ['三视角已覆盖、问题已全部闭环，可直接填写签出人完成签出。'] : gov.internal.blockers; }
      else if (currentGate.key === 'dual') { title = '下一关 · 目标用户业务＋IT 双线评审'; items = gov.dual.blockers; }
      else if (currentGate.key === 'confirmation') { title = '下一关 · 用户设计确认'; items = ['向用户说明确认范围与效力，登记用户设计确认书；确认后设计基线进入只读。']; }
      else { title = '下一关 · 内部发布与移交生成'; items = gov.can_release ? ['全部前置条件已满足，可登记发布说明、可复用资产清单与移交记录。'] : gov.release_blockers; }
      const isReady = currentGate.key === 'internal' && gov.internal.can_sign || currentGate.key === 'dual' && gov.dual.can_complete || currentGate.key === 'confirmation' && gov.dual.complete || currentGate.key === 'release' && gov.can_release;
      const ctaText = isReady ? '前往办理签出 / 登记' : '查看并处理卡点';
      nextHtml = `<div class="dw-next">
        <div class="dw-next__eyebrow">NEXT GATE · ${gov.open_issues} 条意见待闭环</div>
        <div class="dw-next__title">${title}</div>
        ${items.length ? `<div class="dw-next__list">${items.slice(0, 4).map((text) => `<div class="dw-next__item">${esc(text)}</div>`).join('')}</div>` : ''}
        <div class="dw-next__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-gov-jump="${currentGate.key}">${icon('arrow')}${ctaText}</button></div>
      </div>`;
    }

    const activities = state.payload.activities.length
      ? state.payload.activities.map((act) => `<div class="dw-act"><span class="dw-act__kind" data-kind="${esc(act.kind)}">${esc(act.kind)}</span><p class="dw-act__text">${esc(act.text)}</p><time class="dw-act__time">${esc(fmtShort(act.created_at))}</time></div>`).join('')
      : '<div class="dw-empty dw-empty--sm"><strong class="dw-empty__title">暂无动态</strong><p class="dw-empty__desc">保存工作底稿、登记评审或发布后将在此留痕。</p></div>';

    const selectedCandidates = matrix.candidates.filter((candidate) => matrix.selected_ids.includes(candidate.node_id));
    const selectedTaskNodes = selectedCandidates.filter((candidate) => candidate.kind === 'task');
    const selectedActionNodes = selectedCandidates.filter((candidate) => candidate.kind === 'action');
    const scopeNode = (candidate) => `<div class="dw-scope__node"><span class="dw-scope__check">✓</span><code>${esc(candidate.node_id)}</code><span class="dw-scope__name">${esc(candidate.name)}</span><em>${candidate.score100}</em></div>`;
    const scopeGroup = (title, nodes, emptyText) => `<div class="dw-scope__group"><div class="dw-scope__label"><span>${title}</span><b>${nodes.length} 个节点</b></div><div class="dw-scope__nodes">${nodes.length ? nodes.map(scopeNode).join('') : `<div class="dw-scope__none">${emptyText}</div>`}</div></div>`;
    const scopeHtml = selectedCandidates.length
      ? `<div class="dw-scope__groups">${scopeGroup('任务驱动智能体 · 面向领导决策', selectedTaskNodes, '当期未纳入任务驱动节点，尚未由重大任务、问题或目标牵引。')}${scopeGroup('闭环行动智能体 · 三类角色履职', selectedActionNodes, '当期未纳入闭环行动节点。')}</div>
        <div class="dw-scope__foot"><span class="dw-scope__state ${matrix.coverage.complete ? 'is-ok' : 'is-warn'}"><i></i>${matrix.coverage.complete ? '链路校验通过：任务驱动牵引，五类闭环行为完整覆盖。' : `业务链路尚未完整：${esc(matrix.coverage.gaps[0] || '请检查节点选择')}`}</span><button type="button" class="btn btn--ghost dw-btn dw-btn--tiny" data-action="goto-matrix">${icon('matrix')}查看矩阵与三化配置</button></div>`
      : `<div class="dw-empty dw-empty--sm"><span class="dw-empty__icon">${icon('matrix')}</span><strong class="dw-empty__title">尚未标定当期交付节点</strong><p class="dw-empty__desc">先构建 4.2.4 与 4.3 产品矩阵，再到 5.1 按用户自选与设计自选标定当期节点集合。</p><div class="dw-empty__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-action="goto-matrix">前往产品矩阵</button></div></div>`;

    return `<div class="dw-overview">
      <div class="dw-stack">
        <section class="dw-card dw-stagecard" aria-labelledby="dw-stage-title">
          <div class="dw-card__head"><div><p class="dw-card__eyebrow">METHOD ROADMAP · 五阶段收敛</p><h3 class="dw-card__title" id="dw-stage-title">从线索到移交，每一步都留下可核验的交付物</h3></div><span class="dw-card__hint">点击阶段进入工作底稿 ↗</span></div>
          <div class="dw-stageflow">${stageHtml}</div>
        </section>
        <section class="dw-card dw-tracecard" aria-labelledby="dw-trace-title">
          <div class="dw-card__head"><div><p class="dw-card__eyebrow">END-TO-END TRACEABILITY · 端到端追溯</p><h3 class="dw-card__title" id="dw-trace-title">一条线索，如何收敛为一个可交付的智能体节点</h3><p class="dw-card__desc">追溯链由当前项目实时的组织、行业、领域、IPO、矩阵与发布数据生成；点击任一环可回到对应底稿。</p></div><span class="dw-card__hint">点击节点追溯 ↔</span></div>
          <div class="dw-trace__rail">${traceHtml}</div>
        </section>
        <section class="dw-card dw-scopecard" aria-labelledby="dw-scope-title">
          <div class="dw-card__head"><div><p class="dw-card__eyebrow">DELIVERY SCOPE · 当期交付范围</p><h3 class="dw-card__title" id="dw-scope-title">从矩阵中选出的当期节点，就是本期要设计的智能体集群</h3><p class="dw-card__desc">节点集合来自 5.1 的综合评分、排除校验与链路完整性检查；每个选定节点继续进入对象、两类信息、行为制导知识、合体三化与个性化适配。</p></div><span class="dw-card__hint">${matrix.selected_count} / ${matrix.candidate_count} 已选</span></div>
          ${scopeHtml}
        </section>
      </div>
      <aside class="dw-side">
        <section class="dw-card dw-ready" aria-labelledby="dw-ready-title">
          <div class="dw-card__head"><div><p class="dw-card__eyebrow">READINESS CHECK · 设计就绪体检</p><h3 class="dw-card__title" id="dw-ready-title">完成底稿，不等于可以通过评审</h3></div><span class="dw-badge dw-badge--${gov.status_label === '已发布' ? 'success' : gov.status_label === '已变更' || gov.open_changes ? 'amber' : 'cyan'}"><i></i>${esc(gov.status_label)}</span></div>
          <div class="dw-ready__top">
            ${ringHtml(stats.completion, true)}
            <div class="dw-ready__copy"><strong>${stats.done} / ${stats.total} 项底稿已完成</strong><span>进行中 ${stats.in_progress} 项 · 待开始 ${stats.pending} 项。发布前还须经过独立的评审、确认与移交闸门；底稿百分比不代表可以跳过闸门。</span></div>
          </div>
          ${nextHtml}
          <div class="dw-gates" aria-label="五道评审发布闸门">${gatesHtml}</div>
        </section>
        <section class="dw-card dw-activitycard" aria-labelledby="dw-activity-title">
          <div class="dw-card__head"><div><p class="dw-card__eyebrow">ACTIVITY TIMELINE · 过程留痕</p><h3 class="dw-card__title" id="dw-activity-title">最近动态</h3></div><span class="dw-card__hint">${state.payload.activities.length} 条</span></div>
          <div class="dw-activity">${activities}</div>
        </section>
      </aside>
    </div>`;
  }

  // -------------------------------------------------------------------------
  // WORKBENCH · catalog & editor
  // -------------------------------------------------------------------------
  function renderWorkbench() {
    const panel = $('#dw-panel-workbench');
    const { phases, governance: gov } = state.payload;
    const phase = phaseOf(state.stage) || phases[0];
    const phaseItems = state.catalog.items.filter((item) => item.phase === state.stage);
    if (!state.itemMap[state.selectedItem] || state.itemMap[state.selectedItem].phase !== state.stage) {
      state.selectedItem = phaseItems[0].code;
    }
    const phaseTabs = phases.map((item) => {
      const complete = item.done === item.count ? ' is-complete' : '';
      const shortNames = { 1: '用户', 2: '宏观', 3: '微观', 4: '普适', 5: '交付' };
      return `<button type="button" class="dw-ptab${item.id === state.stage ? ' is-active' : ''}${complete}" style="--pa: ${PHASE_COLORS[item.accent] || '34, 211, 238'}" data-stage-select="${item.id}" title="阶段 ${item.id} · ${esc(item.title)}（${item.done}/${item.count}）"><span class="dw-ptab__num">0${item.id}</span><span class="dw-ptab__name">${shortNames[item.id] || esc(item.title.slice(0, 2))}</span></button>`;
    }).join('');

    const chapters = [];
    phaseItems.forEach((item) => {
      let group = chapters.find((entry) => entry.title === item.chapter);
      if (!group) { group = { title: item.chapter, items: [] }; chapters.push(group); }
      group.items.push(item);
    });
    const listHtml = chapters.map((group) => `<div class="dw-chapter"><div class="dw-chapter__title">${esc(group.title)}</div>${group.items.map((item) => {
      const status = state.payload.deliverables[item.code].status;
      const active = item.code === state.selectedItem;
      return `<button type="button" class="dw-item${active ? ' is-active' : ''}" data-select-item="${esc(item.code)}" aria-current="${active ? 'true' : 'false'}"><span class="dw-item__code">${esc(item.code)}</span><span class="dw-item__title">${esc(item.title)}</span><span class="dw-item__dot is-${status}${active ? ' is-active' : ''}" title="${STATE_LABELS[status]}"></span></button>`;
    }).join('')}</div>`).join('');

    panel.innerHTML = `${!gov.editable ? `<div class="dw-lockbanner">${icon('lock')}<div class="dw-lockbanner__text">${esc(gov.lock_reason)}</div><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-action="open-change-dialog">登记设计变更</button></div>` : ''}
      <div class="dw-workspace">
        <aside class="dw-catalog" aria-label="设计工作项目录">
          <div class="dw-catalog__head"><div class="dw-catalog__eyebrow">WORK ITEMS · 工作底稿</div><div class="dw-catalog__title">设计路径 <span>${state.payload.stats.done} / ${state.payload.stats.total} 已完成</span></div></div>
          <div class="dw-phasetabs" role="tablist" aria-label="五个设计阶段">${phaseTabs}</div>
          <div class="dw-catmeta" style="--pa: ${PHASE_COLORS[phase.accent] || '34, 211, 238'}"><strong><b>0${phase.id}</b>${esc(phase.title)}</strong><p>${esc(phase.short)}</p>${phase.foundation ? `<div class="dw-foundation">${esc(phase.foundation)}</div>` : ''}</div>
          <div class="dw-itemlist" role="navigation" aria-label="阶段工作项">${listHtml}</div>
        </aside>
        <section class="dw-editor" id="dw-editor" aria-live="polite">${renderEditor()}</section>
      </div>`;
  }

  function renderEditor() {
    const item = currentItem();
    if (!item) return '';
    const deliverable = state.payload.deliverables[item.code] || { status: 'pending', content: {}, saved_at: '', completed_at: '' };
    const editable = state.payload.governance.editable;
    const status = deliverable.status;
    const savedLine = status === 'done' && deliverable.completed_at
      ? `完成于 ${fmtShort(deliverable.completed_at)}`
      : deliverable.saved_at ? `最近保存 ${fmtShort(deliverable.saved_at)}` : '尚未保存';
    let body = '';
    if (item.special) body = renderSpecial(item);
    else body = `<div class="dw-form">${renderSchema(item, deliverable.content || {}, editable)}</div>
      <div class="dw-editor__errorbox" id="dw-editor-errors" hidden></div>
      <div class="dw-editor__foot">
        <div class="dw-savehint" id="dw-savehint"><i></i><span>${esc(status === 'done' ? '交付物已完成；修改后请重新保存。' : status === 'in_progress' ? '草稿已保存，尚未完成。' : '尚未开始；可先保存草稿，补全必填后“保存并完成”。')}</span></div>
        <div class="dw-editor__actions">
          <button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-action="save-draft" ${editable ? '' : 'disabled'}>${icon('edit')}保存草稿</button>
          <button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="save-complete" ${editable ? '' : 'disabled'}>${icon('check')}${status === 'done' ? '保存并保持完成' : '校验并保存完成'}</button>
        </div>
      </div>`;
    return `<header class="dw-editor__head">
        <div class="dw-editor__headmain">
          <div class="dw-editor__group">${esc(item.chapter)}</div>
          <div class="dw-editor__titleline"><span class="dw-editor__code">${esc(item.code)}</span><h3 class="dw-editor__title">${esc(item.title)}</h3></div>
          <p class="dw-editor__def">${esc(item.definition)}</p>
        </div>
        <div class="dw-editor__badges"><span class="dw-editor__state dw-editor__state--${status}"><i></i>${STATE_LABELS[status]}</span><span class="dw-editor__micro">${esc(savedLine)}</span></div>
      </header>
      ${renderGuide(item)}
      ${body}
      ${renderLinks(item)}`;
  }

  function renderGuide(item) {
    return `<details class="dw-guide" open>
      <summary><span class="dw-guide__sum-label">${icon('file')}指南依据 <em>I · P · O</em></span><span class="dw-guide__sum-hint">设计指南 1216 · 只读规则</span></summary>
      <div class="dw-guide__grid">
        <div class="dw-guide__col"><h4><span>I</span>输入</h4><p>${esc(item.inputs)}</p></div>
        <div class="dw-guide__col"><h4><span>P</span>处理</h4>
          <div class="dw-guide__block"><b>处理行为</b><ul>${item.actions.map((text) => `<li>${esc(text)}</li>`).join('')}</ul></div>
          <div class="dw-guide__block dw-guide__block--rules"><b>处理规则</b><ul>${item.rules.map((text) => `<li>${esc(text)}</li>`).join('')}</ul></div>
          <div class="dw-guide__block dw-guide__block--resources"><b>调用资源</b><p>${item.resources.map(esc).join(' · ')}</p></div>
        </div>
        <div class="dw-guide__col dw-guide__col--outputs"><h4><span>O</span>输出</h4><ul>${item.outputs.map((text) => `<li>${esc(text)}</li>`).join('')}</ul></div>
      </div>
    </details>`;
  }

  function renderSchema(item, content, editable) {
    return item.schema.map((block) => {
      if (block.kind === 'fields') {
        const values = (content && content[block.id]) || {};
        const invalid = editable ? '' : ' disabled';
        const fieldsHtml = block.fields.map((field) => {
          const value = values[field.key] || '';
          const wide = field.span === 2 ? ' dw-field--wide' : '';
          const placeholder = esc(field.placeholder || '');
          const req = field.required ? ' required' : '';
          if (field.type === 'text') {
            return `<label class="dw-field${wide}"><span class="dw-field__label">${esc(field.label)}${field.required ? ' <i>*</i>' : ''}</span><input class="dw-input" type="text" data-block="${esc(block.id)}" data-field="${esc(field.key)}" value="${esc(value)}" placeholder="${placeholder}" maxlength="500" autocomplete="off"${invalid}></label>`;
          }
          return `<label class="dw-field${wide}"><span class="dw-field__label">${esc(field.label)}${field.required ? ' <i>*</i>' : ''}</span><textarea class="dw-input" rows="${field.span === 2 ? 4 : 3}" data-block="${esc(block.id)}" data-field="${esc(field.key)}" placeholder="${placeholder}"${invalid}>${esc(value)}</textarea></label>`;
        }).join('');
        return `<div class="dw-block"><div class="dw-block__head"><h4 class="dw-block__title">${esc(block.title)}</h4>${block.hint ? `<p class="dw-block__hint">${esc(block.hint)}</p>` : ''}</div><div class="dw-formgrid${block.columns === 1 ? ' dw-formgrid--one' : ''}">${fieldsHtml}</div></div>`;
      }
      const rows = Array.isArray(content && content[block.id]) ? content[block.id] : [];
      const hasActions = !block.fixed && editable;
      const headers = block.columns.map((col) => `<th style="min-width:${esc(col.width || '100px')}">${esc(col.label)}${col.required ? '<i class="dw-req">*</i>' : ''}</th>`).join('') + (hasActions ? '<th aria-label="操作"></th>' : '');
      const rowsHtml = rows.length
        ? rows.map((row, index) => renderTableRow(block, row, index, editable, hasActions)).join('')
        : `<tr><td colspan="${block.columns.length + (hasActions ? 1 : 0)}" style="padding:22px 10px;text-align:center;color:var(--muted);font-size:11.5px;">尚无记录，${editable ? '点击下方“添加一行”开始填写。' : '当前不可编辑。'}</td></tr>`;
      return `<div class="dw-block"><div class="dw-block__head"><h4 class="dw-block__title">${esc(block.title)}</h4>${block.hint ? `<p class="dw-block__hint">${esc(block.hint)}</p>` : ''}</div>
        <div class="dw-tablewrap"><table class="dw-table${block.fixed ? ' dw-table--fixed' : ''}" data-table-block="${esc(block.id)}"><thead><tr>${headers}</tr></thead><tbody>${rowsHtml}</tbody></table></div>
        <div class="dw-tablefoot"><span class="dw-tablefoot__count">${block.fixed ? '固定框架 · ' : ''}共 ${rows.length} 行${block.min_rows ? ` · 至少 ${block.min_rows} 行` : ''}</span>${hasActions ? `<button type="button" class="dw-addrow" data-action="add-row" data-block="${esc(block.id)}">${icon('plus')}添加一行</button>` : ''}</div>
      </div>`;
    }).join('');
  }

  function renderTableRow(block, row, index, editable, hasActions) {
    const cells = block.columns.map((col) => {
      const value = row && row[col.key] != null ? String(row[col.key]) : '';
      const width = `min-width:${esc(col.width || '100px')}`;
      if (col.readonly) return `<td style="${width}"><span class="dw-cell--readonly">${esc(value || '—')}</span></td>`;
      const disabled = editable ? '' : ' disabled';
      const common = `data-col="${esc(col.key)}" style="${width}"${disabled}`;
      if (col.type === 'select') {
        const options = (col.options || []).map((option) => `<option value="${esc(option)}"${option === value ? ' selected' : ''}>${esc(option)}</option>`).join('');
        return `<td><select class="dw-cell" ${common}>${options}</select></td>`;
      }
      if (col.type === 'textarea') return `<td><textarea class="dw-cell" rows="2" ${common} placeholder="${esc(col.placeholder || '')}">${esc(value)}</textarea></td>`;
      if (col.type === 'number') return `<td><input class="dw-cell" type="number" min="0" step="1" ${common} value="${esc(value)}" placeholder="${esc(col.placeholder || '')}"></td>`;
      return `<td><input class="dw-cell" type="text" ${common} value="${esc(value)}" placeholder="${esc(col.placeholder || '')}" autocomplete="off"></td>`;
    }).join('');
    const del = hasActions ? `<td class="dw-table__actions"><button type="button" class="dw-rowdel" data-action="delete-row" data-block="${esc(block.id)}" data-row="${index}" aria-label="删除第 ${index + 1} 行">${icon('trash')}</button></td>` : '';
    return `<tr>${cells}${del}</tr>`;
  }

  function blockersHtml(items, title = '尚待满足的条件', clear = false) {
    if (!items || !items.length) return '';
    return `<div class="dw-blockers${clear ? ' is-clear' : ''}"><div class="dw-blockers__title">${icon(clear ? 'checkCircle' : 'alert')}${esc(title)}</div><ul>${items.map((item) => `<li>${esc(item)}</li>`).join('')}</ul></div>`;
  }

  function renderSpecial(item) {
    const { governance: gov, matrix, deliverables } = state.payload;
    const editable = gov.editable;
    if (item.special === 'matrix') {
      const cov = matrix.coverage;
      return `<div class="dw-special">
        <div><div class="dw-special__maintitle">${icon('matrix')}受控工作区 · 产品矩阵与节点标定</div><p class="dw-special__desc">5.1 不是一张自由填写的表：候选节点来自 4.2.4 与 4.3；在这里完成用户自选与设计自选的映射、综合评分、排除校验，并由系统校验当期节点集合是否形成完整业务闭环。</p></div>
        <div class="dw-special__stats">
          <div class="dw-special__stat"><span>纳入当期节点</span><strong>${matrix.selected_count}<small>个</small></strong></div>
          <div class="dw-special__stat"><span>矩阵候选节点</span><strong>${matrix.candidate_count}<small>个</small></strong></div>
          <div class="dw-special__stat"><span>规则推荐节点</span><strong>${matrix.recommended_ids.length}<small>个</small></strong></div>
          <div class="dw-special__stat ${cov.complete ? 'is-good' : 'is-warn'}"><span>业务链路完整性</span><strong>${cov.complete ? '完整' : '待补'}</strong></div>
        </div>
        ${cov.complete ? blockersHtml(['已覆盖：任务驱动牵引 + 监测、决策支持、决策、执行、监督五类闭环行为。'], '链路校验通过', true) : blockersHtml(cov.gaps, '业务链路尚未完整')}
        <div class="dw-special__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="goto-matrix">${icon('matrix')}${esc(item.cta || '打开产品矩阵与节点标定')}</button><button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-select-item="4.2.4">查看 4.2.4 矩阵</button><button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-select-item="4.3">查看 4.3 矩阵</button></div>
      </div>`;
    }
    if (item.special === 'report') {
      const done = gov.report.done;
      const missing = state.catalog.items.slice(0, state.catalog.items.findIndex((entry) => entry.code === '5.7.1')).filter((entry) => deliverables[entry.code].status !== 'done');
      return `<div class="dw-special">
        <div><div class="dw-special__maintitle">${icon('file')}受控生成 · 设计完整报告</div><p class="dw-special__desc">报告按统一目录实时汇总当前工作底稿，逐项对应全部交付物，并附内部评审、用户双线意见、确认与发布记录。只有前置底稿全部完成，才能生成正式报告并受控完成 5.7.1。</p></div>
        <div class="dw-special__stats">
          <div class="dw-special__stat"><span>报告状态</span><strong style="font-family:var(--font);font-size:15px">${done ? '已完成' : '尚未生成'}</strong></div>
          <div class="dw-special__stat"><span>前置工作底稿</span><strong>${state.catalog.items.findIndex((entry) => entry.code === '5.7.1')}<small>项</small></strong></div>
          <div class="dw-special__stat ${missing.length ? 'is-warn' : 'is-good'}"><span>尚未完成</span><strong>${missing.length}<small>项</small></strong></div>
          <div class="dw-special__stat"><span>报告版本</span><strong>r1<small>实时汇总</small></strong></div>
        </div>
        ${missing.length && editable ? blockersHtml(missing.slice(0, 4).map((entry) => `${entry.code}「${entry.title}」尚未完成`), `尚有 ${missing.length} 项前置底稿未完成`, false) : ''}
        <div class="dw-special__actions">
          <button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="preview-report">${icon('eye')}预览 / 下载完整报告</button>
          ${editable ? `<button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-action="generate-report" ${missing.length ? 'disabled' : ''}>${icon('refresh')}${done ? '刷新完整报告' : '生成正式报告'}</button>` : ''}
        </div>
      </div>`;
    }
    if (item.special === 'internal_review') {
      const internal = gov.internal;
      return `<div class="dw-special">
        <div><div class="dw-special__maintitle">${icon('shield')}受控台账 · 内部评审</div><p class="dw-special__desc">组织部门与公司两级评审，覆盖设计、本体、业务三个视角。每条意见先闭环，全部闭环后才可填写签出人完成签出；系统据此受控完成 5.7.2。</p></div>
        <div class="dw-special__stats">
          <div class="dw-special__stat"><span>评审意见总数</span><strong>${internal.comments.length}<small>条</small></strong></div>
          <div class="dw-special__stat ${internal.open ? 'is-warn' : 'is-good'}"><span>待闭环问题</span><strong>${internal.open}<small>条</small></strong></div>
          <div class="dw-special__stat"><span>已闭环</span><strong>${internal.closed}<small>条</small></strong></div>
          <div class="dw-special__stat ${internal.signed ? 'is-good' : 'is-warn'}"><span>评审签出</span><strong style="font-family:var(--font);font-size:15px">${internal.signed ? '已签出' : internal.can_sign ? '可签出' : '未签出'}</strong></div>
        </div>
        ${internal.signed ? blockersHtml([`签出人：${internal.session.reviewer} · ${fmtShort(internal.session.created_at)}；设计、本体、业务三视角均已覆盖并闭环。`], '内部评审已签出', true) : blockersHtml(internal.blockers.length ? internal.blockers : ['已具备签出条件，请前往“评审发布”填写签出人并完成签出。'], internal.can_sign ? '已具备签出条件' : '签出前置条件')}
        <div class="dw-special__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="goto-governance" data-section="dw-gov-internal">${icon('arrow')}${esc(item.cta || '前往内部评审台账')}</button></div>
      </div>`;
    }
    if (item.special === 'dual_review') {
      const { business, it, dual } = gov;
      return `<div class="dw-special">
        <div><div class="dw-special__maintitle">${icon('layers')}受控台账 · 目标用户业务线 + IT 线评审</div><p class="dw-special__desc">内部评审签出后，分别登记业务线与 IT 线的评审意见。每条意见逐条标注采纳或不采纳，不采纳必须写明理由；双线都有意见且全部处理后方可受控完成 5.7.3。</p></div>
        <div class="dw-special__stats">
          <div class="dw-special__stat"><span>业务线意见</span><strong>${business.total}<small>条 · 待处理 ${business.open}</small></strong></div>
          <div class="dw-special__stat"><span>IT 线意见</span><strong>${it.total}<small>条 · 待处理 ${it.open}</small></strong></div>
          <div class="dw-special__stat"><span>已标注处理</span><strong>${business.disposed + it.disposed}<small>条</small></strong></div>
          <div class="dw-special__stat ${dual.complete ? 'is-good' : 'is-warn'}"><span>双线评审</span><strong style="font-family:var(--font);font-size:15px">${dual.complete ? '已完成' : '未完成'}</strong></div>
        </div>
        ${dual.complete ? blockersHtml(['业务线与 IT 线评审均已形成记录，意见逐条采纳/不采纳并留痕。'], '双线评审已完成', true) : blockersHtml(dual.blockers, '双线评审尚待完成')}
        <div class="dw-special__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="goto-governance" data-section="dw-gov-dual">${icon('arrow')}${esc(item.cta || '前往业务 + IT 双线评审')}</button></div>
      </div>`;
    }
    if (item.special === 'confirmation') {
      const confirmation = gov.confirmation;
      const ready = gov.dual.complete;
      const blockers = [];
      if (!gov.internal.signed) blockers.push('内部评审尚未签出');
      if (!gov.dual.complete) blockers.push('目标用户业务线、IT 线评审尚未完成并确认');
      return `<div class="dw-special">
        <div><div class="dw-special__maintitle">${icon('edit')}商务基准 · 用户设计确认</div><p class="dw-special__desc">向用户说明确认范围与效力，完成用户正式确认。确认书是后续生成、开发、交付、试运行验收、付款结算与运维的商务基准；确认后设计基线只读，范围之外不新增成本，变更须走正式流程。</p></div>
        <div class="dw-special__stats">
          <div class="dw-special__stat ${confirmation ? 'is-good' : ''}"><span>确认书编号</span><strong style="font-family:var(--mono);font-size:14px">${confirmation ? esc(confirmation.doc_no) : '待登记'}</strong></div>
          <div class="dw-special__stat"><span>用户确认人</span><strong style="font-family:var(--font);font-size:14px">${confirmation ? esc(confirmation.signer) : '—'}</strong></div>
          <div class="dw-special__stat"><span>确认日期</span><strong style="font-family:var(--mono);font-size:14px">${confirmation ? esc(confirmation.signed_at) : '—'}</strong></div>
          <div class="dw-special__stat ${confirmation ? 'is-good' : ready ? 'is-warn' : ''}"><span>当前状态</span><strong style="font-family:var(--font);font-size:15px">${confirmation ? '已确认' : ready ? '可办理' : '待前置'}</strong></div>
        </div>
        ${confirmation ? blockersHtml([`确认范围已留痕：${confirmation.scope}`], '用户设计确认书已登记，设计基线只读', true) : blockersHtml(ready ? ['双线评审已完成，请前往“评审发布”办理用户设计确认。'] : blockers, ready ? '已具备确认条件' : '确认前置条件')}
        <div class="dw-special__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="goto-governance" data-section="dw-gov-confirm">${icon('arrow')}${esc(item.cta || '办理用户设计确认')}</button></div>
      </div>`;
    }
    if (item.special === 'release') {
      const latest = gov.latest_release;
      return `<div class="dw-special">
        <div><div class="dw-special__maintitle">${icon('layers')}受控移交 · 内部发布与生成移交</div><p class="dw-special__desc">发布全部设计成果与版本号，移交产品生成阶段，建立变更控制规程与可复用资产清单。版本只做增量、不覆盖历史；每个发布版本写入不可变快照与摘要。</p></div>
        <div class="dw-special__stats">
          <div class="dw-special__stat ${latest ? 'is-good' : ''}"><span>最新发布版本</span><strong style="font-family:var(--mono);font-size:18px">${latest ? esc(latest.version) : '尚未发布'}</strong></div>
          <div class="dw-special__stat"><span>成果包摘要</span><strong style="font-family:var(--mono);font-size:12.5px">${latest ? esc(latest.digest) : '—'}</strong></div>
          <div class="dw-special__stat"><span>移交对象</span><strong style="font-family:var(--font);font-size:14px">${latest ? esc((latest.meta || {}).handoff_to || '产品生成阶段') : '—'}</strong></div>
          <div class="dw-special__stat ${gov.can_release ? 'is-good' : latest ? 'is-good' : 'is-warn'}"><span>当前状态</span><strong style="font-family:var(--font);font-size:15px">${latest ? (gov.open_changes ? '变更中' : '已发布') : gov.can_release ? '可发布' : '待前置'}</strong></div>
        </div>
        ${latest ? blockersHtml([`${latest.version} 于 ${fmtFull(latest.created_at)} 由 ${latest.created_by} 发布，成果包摘要 ${latest.digest}，原版本不可变。${gov.open_changes ? '当前有开放设计变更，修改后再次发布将生成下一个增量版本。' : '当前基线只读。'}`], '已形成受控版本', !gov.open_changes) : blockersHtml(gov.can_release ? ['确认书已登记、前置工作底稿全部完成，请前往“评审发布”填写发布信息并生成 v1.0。'] : gov.release_blockers.slice(0, 6), gov.can_release ? '已具备发布条件' : '发布前尚待完成')}
        <div class="dw-special__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="goto-governance" data-section="dw-gov-release">${icon('arrow')}${esc(item.cta || '办理内部发布与移交生成')}</button>${latest && !gov.editable ? `<button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-action="open-change-dialog">${icon('edit')}发起设计变更</button>` : ''}</div>
      </div>`;
    }
    return '';
  }

  function renderLinks(item) {
    const codes = new Set(state.catalog.items.map((entry) => entry.code));
    const chip = (ref) => codes.has(ref)
      ? `<button type="button" class="dw-linkchip" data-select-item="${esc(ref)}"><b>${esc(ref)}</b>${esc(state.itemMap[ref].title)}</button>`
      : `<span class="dw-linkchip">${esc(ref)}</span>`;
    const up = item.upstream || [];
    const down = item.downstream || [];
    if (!up.length && !down.length) return '';
    const upHtml = up.length > 10
      ? `${up.slice(0, 8).map(chip).join('')}<span class="dw-linkchip">… 另有 ${up.length - 8} 项前置成果</span>`
      : up.map(chip).join('');
    return `<div class="dw-links">
      ${up.length ? `<div class="dw-linkgroup"><span class="dw-linkgroup__label">← 上游依据</span>${upHtml}</div>` : ''}
      ${down.length ? `<div class="dw-linkgroup"><span class="dw-linkgroup__label">下游去向 →</span>${down.map(chip).join('')}</div>` : ''}
    </div>`;
  }

  function collectContent(item) {
    const editor = $('#dw-editor');
    const content = {};
    for (const block of item.schema) {
      if (block.kind === 'fields') {
        const values = {};
        $$(`[data-block="${block.id}"][data-field]`, editor).forEach((field) => { values[field.dataset.field] = field.value; });
        content[block.id] = values;
      } else if (block.kind === 'table') {
        const rows = [];
        const table = $(`table[data-table-block="${block.id}"]`, editor);
        if (table) {
          $$('tbody tr', table).forEach((tr) => {
            const controls = $$('[data-col]', tr);
            if (!controls.length) return;
            const row = {};
            controls.forEach((control) => { row[control.dataset.col] = control.value; });
            // 固定表的只读列不在控件中；由后端按指南框架回填，不采集展示文本。
            rows.push(row);
          });
        }
        content[block.id] = rows;
      }
    }
    return content;
  }

  function markWorkbenchDirty() {
    state.dirty = true;
    const hint = $('#dw-savehint');
    if (hint) {
      hint.classList.remove('is-error');
      hint.classList.add('is-dirty');
      $('span', hint).textContent = '有未保存的修改 · 请保存草稿或校验并保存完成';
    }
  }

  function clearEditorErrors() {
    const box = $('#dw-editor-errors');
    if (box) { box.hidden = true; box.innerHTML = ''; }
    const hint = $('#dw-savehint');
    if (hint && state.dirty) { hint.classList.remove('is-error'); hint.classList.add('is-dirty'); }
  }

  function showEditorErrors(error, errors) {
    const box = $('#dw-editor-errors');
    if (!box) return;
    box.hidden = false;
    box.innerHTML = `<strong>${icon('alert')}${esc(error.message)}（${errors.length} 项）</strong><ul>${errors.slice(0, 30).map((text) => `<li>${esc(text)}</li>`).join('')}</ul>`;
    const hint = $('#dw-savehint');
    if (hint) { hint.classList.remove('is-dirty'); hint.classList.add('is-error'); $('span', hint).textContent = `校验未通过：还有 ${errors.length} 项需要补全或修正，修改已保留在页面。`; }
  }

  function addTableRow(blockId) {
    const item = currentItem();
    if (!item) return;
    const block = item.schema.find((entry) => entry.id === blockId);
    if (!block || block.fixed) return;
    const tbody = $(`table[data-table-block="${blockId}"] tbody`, $('#dw-editor'));
    if (!tbody) return;
    // 移除空状态占位行。
    $$('tr', tbody).forEach((tr) => { if (!$$('[data-col]', tr).length) tr.remove(); });
    const row = {};
    block.columns.forEach((col) => {
      if (col.readonly) return;
      row[col.key] = col.type === 'select' ? (col.options && col.options[0]) || '' : '';
    });
    const html = renderTableRow(block, row, $$('tr', tbody).length, true, true);
    const temp = document.createElement('tbody');
    temp.innerHTML = html;
    const newRow = temp.firstElementChild;
    tbody.appendChild(newRow);
    const count = $(`table[data-table-block="${blockId}"]`, $('#dw-editor'))?.closest('.dw-block')?.querySelector('.dw-tablefoot__count');
    if (count) count.textContent = `${block.fixed ? '固定框架 · ' : ''}共 ${$$('tr', tbody).length} 行${block.min_rows ? ` · 至少 ${block.min_rows} 行` : ''}`;
    markWorkbenchDirty();
    clearEditorErrors();
    const first = $('input:not([disabled]), textarea:not([disabled]), select:not([disabled])', newRow);
    if (first) first.focus();
  }

  function deleteTableRow(button) {
    const tr = button.closest('tr');
    const tbody = tr ? tr.parentElement : null;
    if (!tr || !tbody) return;
    const blockId = button.dataset.block;
    const item = currentItem();
    const block = item && item.schema.find((entry) => entry.id === blockId);
    if (!block || block.fixed) return;
    tr.remove();
    // 重新编号删除按钮的行索引与 aria-label。
    $$('tr', tbody).forEach((row, index) => {
      const del = $('[data-action="delete-row"]', row);
      if (del) { del.dataset.row = String(index); del.setAttribute('aria-label', `删除第 ${index + 1} 行`); }
    });
    if (!$$('tr', tbody).length) {
      tbody.innerHTML = `<tr><td colspan="${block.columns.length + 1}" style="padding:22px 10px;text-align:center;color:var(--muted);font-size:11.5px;">尚无记录，点击下方“添加一行”开始填写。</td></tr>`;
    }
    const table = $(`table[data-table-block="${blockId}"]`, $('#dw-editor'));
    const count = table && table.closest('.dw-block')?.querySelector('.dw-tablefoot__count');
    if (count) count.textContent = `${block.fixed ? '固定框架 · ' : ''}共 ${$$('tbody tr [data-col]', table).length ? $$('tbody tr', table).length : 0} 行${block.min_rows ? ` · 至少 ${block.min_rows} 行` : ''}`;
    markWorkbenchDirty();
    clearEditorErrors();
  }

  async function saveDeliverable(markDone) {
    const item = currentItem();
    if (!item || !state.payload) return;
    if (!state.payload.governance.editable) { toast(state.payload.governance.lock_reason || '当前基线只读', 'error'); return; }
    const content = collectContent(item);
    startBusy(markDone ? '正在校验交付物完整性并保存…' : '正在保存工作底稿草稿…');
    try {
      const payload = await api(projectUrl(`/deliverables/${encodeURIComponent(item.code)}`), { method: 'PUT', body: JSON.stringify({ content, mark_done: Boolean(markDone) }) });
      state.dirty = false;
      refreshPayload(payload, { resetMatrix: true });
      if (markDone) toast(`已保存并完成 ${item.code}「${item.title}」，交付物已通过完整性校验。`, 'success');
      else toast(`已保存 ${item.code}「${item.title}」草稿。`, 'success');
    } catch (error) {
      if (error.status === 422 && Array.isArray(error.errors) && error.errors.length) {
        state.dirty = true;
        showEditorErrors(error, error.errors);
        toast(`还有 ${error.errors.length} 项未满足完成条件，已保留你的修改，未写入数据库。`, 'error');
      } else showError(error);
    } finally { stopBusy(); }
  }

  // -------------------------------------------------------------------------
  // MATRIX
  // -------------------------------------------------------------------------
  function computeScore(score) {
    const raw = SCORE_KEYS.reduce((sum, key) => sum + WEIGHTS[key] * Number(score[key] || 3), 0);
    return Math.round((raw / 5) * 100);
  }
  function recalcCandidate(candidate) {
    const score = candidate.score;
    score.selected = score.selected === '是' ? '是' : '否';
    SCORE_KEYS.forEach((key) => { score[key] = String(Math.max(1, Math.min(5, parseInt(score[key], 10) || 3))); });
    candidate.excluded = score.exclusion !== '无';
    if (candidate.excluded) score.selected = '否';
    candidate.score100 = computeScore(score);
    candidate.recommended = !candidate.excluded && candidate.score100 >= THRESHOLD;
  }
  function ensureMatrixDraft() {
    if (!state.matrixDraft) {
      state.matrixDraft = state.payload.matrix.candidates.map((candidate) => ({ ...candidate, score: { ...candidate.score } }));
      state.matrixDraft.forEach(recalcCandidate);
    }
    return state.matrixDraft;
  }
  function matrixDerived(draft) {
    const selected = draft.filter((candidate) => candidate.score.selected === '是' && !candidate.excluded);
    const selectedTasks = selected.filter((candidate) => candidate.kind === 'task');
    const selectedActions = selected.filter((candidate) => candidate.kind === 'action');
    const coveredBehaviors = state.catalog.behaviors.filter((behavior) => selectedActions.some((candidate) => candidate.behavior === behavior));
    const coveredModules = state.catalog.task_modules.filter((module) => selectedTasks.some((candidate) => candidate.module === module));
    const coveredRoles = state.catalog.role_types.filter((role) => selectedActions.some((candidate) => candidate.role_group === role));
    const gaps = [];
    if (!selected.length) gaps.push('尚未选择任何节点');
    else {
      if (!selectedTasks.length) gaps.push('缺少任务驱动节点：尚未由重大任务、问题或目标牵引');
      state.catalog.behaviors.forEach((behavior) => { if (!coveredBehaviors.includes(behavior)) gaps.push(`闭环行动链路缺少「${behavior}」类节点`); });
    }
    return {
      selected,
      selectedIds: selected.map((candidate) => candidate.node_id),
      recommendedIds: draft.filter((candidate) => candidate.recommended).map((candidate) => candidate.node_id),
      coverage: { task_modules: coveredModules, behaviors: coveredBehaviors, roles: coveredRoles, gaps, complete: gaps.length === 0 },
      selectedCount: selected.length,
      recommendedCount: draft.filter((candidate) => candidate.recommended).length,
    };
  }

  function nodeBadgesHtml(candidate) {
    const selected = candidate.score.selected === '是' && !candidate.excluded;
    let html = '';
    if (selected) html += '<span class="dw-nodecard__badge dw-nodecard__badge--selected">✓ 已选</span>';
    else if (candidate.recommended) html += '<span class="dw-nodecard__badge dw-nodecard__badge--rec">推荐</span>';
    if (candidate.excluded) html += '<span class="dw-nodecard__badge dw-nodecard__badge--excluded">排除</span>';
    html += `<span class="dw-nodecard__score">${candidate.score100}</span>`;
    return html;
  }
  function nodeFlagsHtml(candidate) {
    let html = '';
    if (candidate.recommended) html += '<span class="dw-scoreinfo__flag dw-scoreinfo__flag--rec">规则推荐</span>';
    if (candidate.excluded) html += '<span class="dw-scoreinfo__flag dw-scoreinfo__flag--excluded">已排除</span>';
    return html;
  }
  function scoreValueClass(candidate) {
    return `dw-scorevalue${candidate.recommended ? ' is-rec' : ''}${candidate.excluded ? ' is-excluded' : candidate.score100 < THRESHOLD ? ' is-low' : ''}`;
  }
  function scoreValueInner(candidate) {
    return `<span class="dw-scorevalue__num"><strong>${candidate.score100}</strong><span>分</span></span><span class="dw-scorevalue__bar"><i style="width:${candidate.score100}%"></i></span>`;
  }

  function nodeCardHtml(candidate) {
    const selected = candidate.score.selected === '是' && !candidate.excluded;
    const cls = `dw-nodecard${candidate.kind === 'action' ? ' dw-nodecard--action dw-nodecard--compact' : ''}${selected ? ' is-selected' : ''}${candidate.recommended && !selected ? ' is-recommended' : ''}${candidate.excluded ? ' is-excluded' : ''}`;
    const roleAttr = candidate.kind === 'action' ? ` data-role="${esc(candidate.role_group)}"` : '';
    if (candidate.kind === 'task') {
      return `<button type="button" class="${cls}" data-node-id="${esc(candidate.node_id)}"${roleAttr} title="点击定位到下方评分行"><span class="dw-nodecard__top"><span class="dw-nodecard__id">${esc(candidate.node_id)}</span><span class="dw-nodecard__badges">${nodeBadgesHtml(candidate)}</span></span><span class="dw-nodecard__title">${esc(candidate.name)}</span><span class="dw-nodecard__desc">${esc(candidate.description || '')}</span><span class="dw-nodecard__meta"><span class="dw-nodecard__pill dw-nodecard__pill--scenario">${esc(candidate.scenario || '领导场景待配置')}</span></span><span class="dw-nodecard__bar"><i style="width:${candidate.score100}%"></i></span></button>`;
    }
    return `<button type="button" class="${cls}" data-node-id="${esc(candidate.node_id)}"${roleAttr} title="${esc(candidate.description || candidate.name)}｜点击定位到下方评分行"><span class="dw-nodecard__top"><span class="dw-nodecard__id">${esc(candidate.node_id)}</span><span class="dw-nodecard__badges">${nodeBadgesHtml(candidate)}</span></span><span class="dw-nodecard__title">${esc(candidate.name)}</span><span class="dw-nodecard__meta">${candidate.ipo_ref ? `<span class="dw-nodecard__pill dw-nodecard__pill--ipo">${esc(candidate.ipo_ref)}</span>` : ''}<span class="dw-nodecard__pill">${esc(candidate.role_group)}</span></span><span class="dw-nodecard__bar"><i style="width:${candidate.score100}%"></i></span></button>`;
  }

  function coverageHtml(derived) {
    const groups = [
      { label: '任务驱动牵引', all: state.catalog.task_modules, on: derived.coverage.task_modules },
      { label: '闭环行为覆盖', all: state.catalog.behaviors, on: derived.coverage.behaviors },
      { label: '行动角色覆盖', all: state.catalog.role_types, on: derived.coverage.roles },
    ];
    const groupsHtml = groups.map((group) => `<div class="dw-coverage__group"><div class="dw-coverage__label"><span>${group.label}</span><b>${group.on.length}/${group.all.length}</b></div><div class="dw-coverage__chips">${group.all.map((name) => `<span class="dw-coverage__chip ${group.on.includes(name) ? 'is-on' : 'is-off'}">${group.on.includes(name) ? '✓' : '·'} ${esc(name)}</span>`).join('')}</div></div>`).join('');
    const gaps = derived.coverage.gaps;
    const gapHtml = derived.coverage.complete
      ? `<div class="dw-coverage__gaps"><span>✓&nbsp; 业务链路完整：已由任务驱动牵引，闭环行动覆盖监测、决策支持、决策、执行、监督五类行为。</span></div>`
      : `<div class="dw-coverage__gaps is-warn"><div><strong>业务链路尚未完整</strong><ul>${gaps.map((gap) => `<li>${esc(gap)}</li>`).join('')}</ul></div></div>`;
    return groupsHtml + gapHtml;
  }

  function matrixMiniStatsHtml(derived) {
    return `<div class="dw-ministat"><b>${state.matrixDraft.length}</b><span>功能节点</span></div><div class="dw-ministat"><b id="dw-stat-selected">${derived.selectedCount}</b><span>纳入当期</span></div><div class="dw-ministat"><b id="dw-stat-recommended">${derived.recommendedCount}</b><span>规则推荐</span></div><div class="dw-ministat ${derived.coverage.complete ? 'is-good' : 'is-warn'}"><b id="dw-stat-complete">${derived.coverage.complete ? '完整' : '待补'}</b><span>业务链路</span></div>`;
  }

  function renderScoreRow(candidate, editable) {
    const score = candidate.score;
    const excluded = candidate.excluded;
    const selected = score.selected === '是' && !excluded;
    const disabled = editable ? '' : ' disabled';
    const metrics = ['value', 'frequency', 'data_availability', 'feasibility'].map((key) => `<div class="dw-scorecell"><select class="dw-metric" data-metric="${key}" aria-label="${esc(candidate.node_id)} ${SCORE_LABELS[key]}"${disabled}>${[1, 2, 3, 4, 5].map((n) => `<option value="${n}"${Number(score[key]) === n ? ' selected' : ''}>${n}</option>`).join('')}</select></div>`).join('');
    const exclusionOptions = state.catalog.exclusions.map((option) => `<option value="${esc(option)}"${option === score.exclusion ? ' selected' : ''}>${esc(option)}</option>`).join('');
    return `<div class="dw-scorerow${selected ? ' is-selected' : ''}${excluded ? ' is-excluded' : ''}" data-node-id="${esc(candidate.node_id)}" role="row">
      <div class="dw-scoretoggle"><input type="checkbox" data-score-toggle aria-label="将 ${esc(candidate.node_id)} 纳入当期交付"${selected ? ' checked' : ''}${excluded || !editable ? ' disabled' : ''}></div>
      <div class="dw-scoreinfo"><div class="dw-scoreinfo__top"><span class="dw-scoreinfo__id">${esc(candidate.node_id)}</span><span class="dw-scoreinfo__tag dw-scoreinfo__tag--${candidate.kind}">${candidate.kind === 'task' ? '任务驱动' : '闭环行动'}</span><span class="dw-scoreinfo__flags">${nodeFlagsHtml(candidate)}</span></div><span class="dw-scoreinfo__name">${esc(candidate.name)}</span><span class="dw-scoreinfo__sub">${candidate.kind === 'task' ? esc(`${candidate.module} · ${candidate.scenario || '未配置场景'}`) : esc(`${candidate.role_group} · ${candidate.behavior} · ${candidate.ipo_ref || '未映射IPO'}`)}</span></div>
      <div class="${scoreValueClass(candidate)}" data-score-value>${scoreValueInner(candidate)}</div>
      ${metrics}
      <div class="dw-scorecell"><select class="dw-exclusion${excluded ? ' has-exclusion' : ''}" data-score-exclusion aria-label="${esc(candidate.node_id)} 排除情形"${disabled}>${exclusionOptions}</select></div>
      <div class="dw-scorecell"><textarea class="dw-rationale" data-score-rationale rows="2" aria-label="${esc(candidate.node_id)} 选择或排除理由" placeholder="${excluded ? '请说明排除依据（必填）' : selected ? '纳入当期须写明理由' : '选择理由 / 排除依据'}"${disabled}>${esc(score.rationale || '')}</textarea></div>
    </div>`;
  }

  function renderMatrix() {
    const panel = $('#dw-panel-matrix');
    const draft = ensureMatrixDraft();
    const derived = matrixDerived(draft);
    const editable = state.payload.governance.editable;
    const modules = state.catalog.task_modules;
    const roles = state.catalog.role_types;
    const behaviors = state.catalog.behaviors;

    const taskColumns = modules.map((module) => {
      const nodes = draft.filter((candidate) => candidate.kind === 'task' && candidate.module === module);
      return `<div class="dw-kanban__col"><div class="dw-kanban__head"><span class="dw-kanban__title">${esc(module)}</span><span class="dw-kanban__count">${nodes.length} 个</span></div><div class="dw-kanban__body">${nodes.length ? nodes.map(nodeCardHtml).join('') : `<div class="dw-empty dw-empty--sm"><strong class="dw-empty__title">尚未配置节点</strong><p class="dw-empty__desc">在 4.2.4 中增加「${esc(module)}」功能点。</p><div class="dw-empty__actions"><button type="button" class="btn btn--ghost dw-btn dw-btn--tiny" data-select-item="4.2.4">去填写 4.2.4</button></div></div>`}</div></div>`;
    }).join('');

    const roleCounts = roles.map((role) => ({ role, total: draft.filter((candidate) => candidate.kind === 'action' && candidate.role_group === role).length, selected: draft.filter((candidate) => candidate.kind === 'action' && candidate.role_group === role && candidate.score.selected === '是').length }));
    let actionGrid = `<div class="dw-am__corner">行为 ＼ 角色</div>${roleCounts.map((item) => `<div class="dw-am__role"><strong>${esc(item.role)}</strong><span>${item.selected}/${item.total} 已选 · ${esc(ROLE_EN[item.role] || '')}</span></div>`).join('')}`;
    behaviors.forEach((behavior) => {
      actionGrid += `<div class="dw-am__behavior"><strong>${esc(behavior)}</strong><em>${esc(BEHAVIOR_EN[behavior] || '')}</em></div>`;
      roles.forEach((role) => {
        const nodes = draft.filter((candidate) => candidate.kind === 'action' && candidate.behavior === behavior && candidate.role_group === role);
        if (!nodes.length) { actionGrid += '<div class="dw-am__cell is-empty"><span class="dw-am__empty">—</span></div>'; return; }
        actionGrid += `<div class="dw-am__cell">${nodes.map(nodeCardHtml).join('')}</div>`;
      });
    });

    const rowsHtml = draft.length
      ? draft.map((candidate) => renderScoreRow(candidate, editable)).join('')
      : `<div class="dw-empty" style="margin:14px;"><span class="dw-empty__icon">${icon('matrix')}</span><strong class="dw-empty__title">矩阵还没有可标定的功能节点</strong><p class="dw-empty__desc">先完成 4.2.4 任务驱动矩阵与 4.3 闭环行动矩阵，填写至少一个功能节点后，这里会自动生成候选清单。</p><div class="dw-empty__actions"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-select-item="4.2.4">去填写 4.2.4</button><button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-select-item="4.3">去填写 4.3</button></div></div>`;

    panel.innerHTML = `${!editable ? `<div class="dw-lockbanner">${icon('lock')}<div class="dw-lockbanner__text">${esc(state.payload.governance.lock_reason)}</div><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-action="open-change-dialog">登记设计变更</button></div>` : ''}
      <section class="dw-card dw-matrixintro">
        <div class="dw-matrixintro__copy"><p class="dw-card__eyebrow">PRODUCT MATRIX · 4.2 / 4.3 / 5.1</p><h3 class="dw-card__title">两大产品矩阵，一张当期交付清单</h3><p class="dw-card__desc">任务驱动智能体面向领导与综合部门，解决重大任务、问题与目标；闭环行动智能体面向三类角色，把监测、决策支持、决策、执行、监督落到岗位。先由矩阵列全景，再以“用户自选＋设计自选”标定当期节点。</p></div>
        <div class="dw-mini-stats" id="dw-matrix-stats">${matrixMiniStatsHtml(derived)}</div>
      </section>
      <section class="dw-card dw-board dw-board--task" aria-labelledby="dw-board-task-title">
        <div class="dw-board__head"><div><div class="dw-board__title" id="dw-board-task-title"><span class="dw-board__code">4.2.4</span>任务驱动智能体 · 领域普适产品矩阵</div><p class="dw-board__desc">面向组织机构领导与综合部门。重大问题驱动、重大任务分解、重大目标考核三大模块，向下拆分可独立运行、亦可协同的功能节点。</p></div><div class="dw-board__legend"><span class="dw-legend dw-legend--selected"><i></i>已纳入当期</span><span class="dw-legend dw-legend--rec"><i></i>规则推荐</span><span class="dw-legend dw-legend--excluded"><i></i>被排除</span></div></div>
        <div class="dw-kanban">${taskColumns}</div>
      </section>
      <section class="dw-card dw-board dw-board--action" aria-labelledby="dw-board-action-title">
        <div class="dw-board__head"><div><div class="dw-board__title" id="dw-board-action-title"><span class="dw-board__code">4.3</span>闭环行动智能体 · 领域普适产品矩阵</div><p class="dw-board__desc">纵轴为五类履职行为，横轴为三类组织角色。领导是任务驱动与闭环行动的枢纽；综合部门只做决策信息保障与任务督查；职能与业务部门承担监测、决策支持、执行、监督并对信息内容负主体责任。</p></div><div class="dw-board__legend"><span class="dw-legend"><i style="background:#60a5fa"></i>领导</span><span class="dw-legend"><i style="background:#a78bfa"></i>综合部门</span><span class="dw-legend"><i style="background:#2dd4bf"></i>职能与业务部门</span></div></div>
        <div class="dw-actionwrap"><div class="dw-actionsmatrix">${actionGrid}</div></div>
        <div class="dw-legendline"><span><i></i>点击任一节点卡片，可定位到下方对应的标定与评分行</span><span><b>说明</b>：节点名称与角色来自 4.2.4 / 4.3 的真实填写内容，系统不虚构功能。</span></div>
      </section>
      <section class="dw-card dw-scoring" id="dw-scoring" aria-labelledby="dw-scoring-title">
        <div class="dw-scoring__head">
          <div class="dw-scoring__copy"><p class="dw-card__eyebrow">5.1 · NODE SELECTION &amp; SCORING</p><h3 class="dw-card__title" id="dw-scoring-title">当期交付节点标定与必选推荐</h3><p class="dw-card__desc">用户角色岗位提出的需求分解映射到矩阵节点；设计自选按四个维度综合评分并叠加排除规则。推荐只给建议，最终由你确认；系统实时校验所选集合的业务链路完整性。</p><div class="dw-scoring__formula"><span>综合评分</span><b>业务价值 × 35%</b><em>＋</em><b>发生频率 × 25%</b><em>＋</em><b>数据可得性 × 20%</b><em>＋</em><b>落地可行性 × 20%</b><span>折算百分制 · 推荐线 ≥ ${THRESHOLD} 且未被排除</span></div></div>
          <div class="dw-scoring__actions"><button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-action="matrix-apply-recommended"${editable ? '' : ' disabled'}>${icon('refresh')}一键选中推荐节点</button><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="save-matrix"${editable ? '' : ' disabled'}>${icon('check')}保存节点标定</button></div>
        </div>
        <div class="dw-coverage" id="dw-coverage">${coverageHtml(derived)}</div>
        <div class="dw-score-swipe"><span>←</span>左右滑动查看完整标定列：综合得分、四维评分、排除情形与理由<span>→</span></div>
        <div class="dw-scorewrap"><div class="dw-scoretable" role="table" aria-label="当期交付节点标定与评分">
          <div class="dw-scorerow dw-scorerow--head" role="row"><div class="dw-scorehead dw-scorehead--center">纳入</div><div class="dw-scorehead">功能节点 <small>ID · 来源 · 角色 / 模块</small></div><div class="dw-scorehead">综合得分 <small>SCORE / 100</small></div><div class="dw-scorehead dw-scorehead--center">价值 <small>35%</small></div><div class="dw-scorehead dw-scorehead--center">频率 <small>25%</small></div><div class="dw-scorehead dw-scorehead--center">数据 <small>20%</small></div><div class="dw-scorehead dw-scorehead--center">可行 <small>20%</small></div><div class="dw-scorehead">排除情形 <small>EXCLUSION RULE</small></div><div class="dw-scorehead">选择 / 排除理由 <small>RATIONALE</small></div></div>
          ${rowsHtml}
        </div></div>
        <div class="dw-scorefoot"><span>评价档位 1–5：分值越高越适合先做。被排除的节点自动取消纳入；纳入或被排除都须写明理由。</span><span class="dw-scorefoot__status${state.matrixDirty ? ' is-dirty' : ''}" id="dw-matrix-status"><i></i>${state.matrixDirty ? '有未保存的标定修改' : draft.some((candidate) => candidate.has_score) ? '标定已保存' : '尚未保存标定'}</span></div>
      </section>`;
  }

  function syncMatrixUI() {
    const panel = $('#dw-panel-matrix');
    if (!panel || !state.matrixDraft) return;
    const draft = state.matrixDraft;
    const derived = matrixDerived(draft);
    const editable = state.payload.governance.editable;
    const coverage = $('#dw-coverage', panel);
    if (coverage) coverage.innerHTML = coverageHtml(derived);
    const stats = $('#dw-matrix-stats', panel);
    if (stats) stats.innerHTML = matrixMiniStatsHtml(derived);
    draft.forEach((candidate) => {
      $$('.dw-nodecard', panel).forEach((card) => {
        if (card.dataset.nodeId !== candidate.node_id) return;
        const selected = candidate.score.selected === '是' && !candidate.excluded;
        card.classList.toggle('is-selected', selected);
        card.classList.toggle('is-recommended', candidate.recommended && !selected);
        card.classList.toggle('is-excluded', candidate.excluded);
        const badges = $('.dw-nodecard__badges', card);
        if (badges) badges.innerHTML = nodeBadgesHtml(candidate);
        const bar = $('.dw-nodecard__bar i', card);
        if (bar) bar.style.width = `${candidate.score100}%`;
      });
      $$('.dw-scorerow[data-node-id]', panel).forEach((row) => {
        if (row.dataset.nodeId !== candidate.node_id) return;
        const selected = candidate.score.selected === '是' && !candidate.excluded;
        row.classList.toggle('is-selected', selected);
        row.classList.toggle('is-excluded', candidate.excluded);
        const valueBox = $('[data-score-value]', row);
        if (valueBox) { valueBox.className = scoreValueClass(candidate); valueBox.innerHTML = scoreValueInner(candidate); }
        const flags = $('.dw-scoreinfo__flags', row);
        if (flags) flags.innerHTML = nodeFlagsHtml(candidate);
        const toggle = $('[data-score-toggle]', row);
        if (toggle) { toggle.checked = selected; toggle.disabled = !editable || candidate.excluded; }
        const sel = $('[data-score-exclusion]', row);
        if (sel) { sel.value = candidate.score.exclusion; sel.classList.toggle('has-exclusion', candidate.excluded); }
        const reason = $('[data-score-rationale]', row);
        if (reason) reason.placeholder = candidate.excluded ? '请说明排除依据（必填）' : selected ? '纳入当期须写明理由' : '选择理由 / 排除依据';
      });
    });
    const status = $('#dw-matrix-status', panel);
    if (status) { status.classList.toggle('is-dirty', state.matrixDirty); status.innerHTML = `<i></i>${state.matrixDirty ? '有未保存的标定修改' : '标定已保存'}`; }
    const meta = $('#dw-tab-meta-matrix');
    if (meta) meta.textContent = `${derived.selectedCount}/${draft.length}`;
  }

  async function saveMatrix() {
    if (!state.payload || !state.payload.governance.editable) { toast(state.payload ? state.payload.governance.lock_reason : '当前不可编辑', 'error'); return; }
    const draft = ensureMatrixDraft();
    if (!draft.length) { toast('矩阵尚无功能节点，请先完成 4.2.4 与 4.3。', 'error'); return; }
    let invalid = null;
    let count = 0;
    draft.forEach((candidate) => {
      const selected = candidate.score.selected === '是' && !candidate.excluded;
      if (!candidate.score.rationale.trim() && (selected || candidate.excluded)) {
        const row = $$('.dw-scorerow[data-node-id]', $('#dw-panel-matrix')).find((entry) => entry.dataset.nodeId === candidate.node_id);
        const reason = row && $('[data-score-rationale]', row);
        if (reason) reason.classList.add('is-invalid');
        invalid = invalid || `${candidate.node_id}「${candidate.name}」：${candidate.excluded ? '请说明排除依据' : '纳入当期须写明理由'}`;
      }
      if (selected) count += 1;
    });
    if (invalid) { toast(invalid, 'error'); const firstInvalid = $('.dw-rationale.is-invalid', $('#dw-panel-matrix')); if (firstInvalid) firstInvalid.focus(); return; }
    if (!count) { toast('至少选择一个节点纳入当期交付。', 'error'); return; }
    startBusy('正在校验节点集合与业务链路完整性…');
    try {
      const rows = draft.map((candidate) => ({ node_id: candidate.node_id, ...candidate.score }));
      const payload = await api(projectUrl('/matrix'), { method: 'POST', body: JSON.stringify({ rows }) });
      state.matrixDirty = false;
      refreshPayload(payload, { resetMatrix: true });
      const cov = state.payload.matrix.coverage;
      if (cov.complete) toast(`5.1 节点标定已保存并完成：${state.payload.matrix.selected_count} 个节点，业务链路完整。`, 'success');
      else toast(`标定已保存为草稿，但业务链路尚未完整：${cov.gaps.join('；')}。请补齐后重新保存。`, 'error');
    } catch (error) {
      showError(error);
      if (error.status === 422 && state.matrixDraft) { /* 保留用户编辑，不清空 */ }
    } finally { stopBusy(); }
  }

  function applyMatrixRecommendation() {
    if (!state.payload || !state.payload.governance.editable) return;
    const draft = ensureMatrixDraft();
    let changed = 0;
    const recommended = draft.filter((candidate) => candidate.recommended);
    if (!recommended.length) { toast('按当前评分与排除规则没有推荐节点；请先校准四个维度的评分。', 'info'); return; }
    recommended.forEach((candidate) => { if (candidate.score.selected !== '是') { candidate.score.selected = '是'; changed += 1; } });
    if (!changed) { toast(`规则推荐的 ${recommended.length} 个节点均已纳入当期，无需重复填充。`, 'info'); return; }
    state.matrixDirty = true;
    syncMatrixUI();
    toast(`已按规则选中推荐节点（新增 ${changed} 个，共 ${recommended.length} 个推荐）；请核对理由并点击“保存节点标定”。`, 'info');
  }

  function handleMatrixInput(event) {
    const target = event.target;
    if (!target.closest('.dw-scoretable')) return;
    if (!state.payload || !state.payload.governance.editable) return;
    const row = target.closest('.dw-scorerow[data-node-id]');
    if (!row) return;
    const draft = ensureMatrixDraft();
    const candidate = draft.find((entry) => entry.node_id === row.dataset.nodeId);
    if (!candidate) return;
    if (target.matches('[data-score-rationale]')) {
      candidate.score.rationale = target.value;
      target.classList.remove('is-invalid');
      state.matrixDirty = true;
      syncMatrixUI();
      return;
    }
    if (target.matches('[data-metric]')) {
      candidate.score[target.dataset.metric] = target.value;
    } else if (target.matches('[data-score-exclusion]')) {
      candidate.score.exclusion = target.value;
      if (candidate.score.exclusion !== '无') candidate.score.selected = '否';
      target.classList.toggle('has-exclusion', candidate.score.exclusion !== '无');
    } else if (target.matches('[data-score-toggle]')) {
      if (target.checked && candidate.score.exclusion !== '无') { target.checked = false; toast('被排除的节点不得纳入当期交付。', 'error'); return; }
      candidate.score.selected = target.checked ? '是' : '否';
    } else return;
    recalcCandidate(candidate);
    target.classList.remove('is-invalid');
    state.matrixDirty = true;
    syncMatrixUI();
  }

  function focusScoreRow(nodeId) {
    const row = $$('.dw-scorerow[data-node-id]', $('#dw-panel-matrix')).find((entry) => entry.dataset.nodeId === nodeId);
    if (!row) return;
    row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    row.classList.remove('is-flash'); void row.offsetWidth; row.classList.add('is-flash');
    const first = $('[data-score-toggle], [data-metric]', row);
    if (first && !first.disabled) window.setTimeout(() => first.focus({ preventScroll: true }), 450);
  }

  // -------------------------------------------------------------------------
  // GOVERNANCE
  // -------------------------------------------------------------------------
  function renderGatesSteps(gates) {
    return `<div class="dw-govsteps" aria-label="评审发布五道闸门">${gates.map((gate, index) => `<button type="button" class="dw-govstep is-${gate.status}" data-gov-jump="${esc(gate.key)}" title="定位到${esc(gate.label)}"><span class="dw-govstep__index">${gate.status === 'done' ? '✓' : `0${index + 1}`}</span><span class="dw-govstep__copy"><span class="dw-govstep__label">${esc(gate.label)}</span><span class="dw-govstep__detail">${esc(gate.detail)}</span></span></button>`).join('')}</div>`;
  }

  function renderCommentInternal(comment, editable) {
    const open = comment.status === 'open';
    const canEdit = editable && open;
    return `<article class="dw-comment is-${comment.status}" data-comment-id="${comment.id}">
      <div class="dw-comment__head"><div class="dw-comment__who"><span class="dw-badge dw-badge--violet">${esc(comment.perspective)}视角</span><span class="dw-comment__reviewer">${esc(comment.reviewer)}</span>${comment.department ? `<span class="dw-comment__dept">${esc(comment.department)}</span>` : ''}<span class="dw-comment__id">#${comment.id}</span></div><span class="dw-badge dw-badge--${open ? 'active' : 'success'}"><i></i>${open ? '待闭环' : '已闭环'}</span></div>
      <p class="dw-comment__body">${esc(comment.comment)}</p>
      ${!open && comment.resolution ? `<div class="dw-comment__resolution"><b>闭环处理</b><p>${esc(comment.resolution)}</p></div>` : ''}
      ${canEdit ? `<div class="dw-comment__editor"><textarea class="dw-input" data-resolution="${comment.id}" rows="2" placeholder="填写问题处理结果（必填）：改了什么、落在哪个工作项 / 交付物"></textarea><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-action="comment-close" data-comment-id="${comment.id}">${icon('check')}闭环问题</button></div>` : ''}
    </article>`;
  }

  function renderCommentDual(comment, canAct) {
    const open = comment.status === 'open';
    const label = open ? '待处理' : comment.status === 'adopted' ? '已采纳' : '不采纳';
    const cls = open ? 'active' : comment.status === 'adopted' ? 'success' : 'danger';
    return `<article class="dw-comment is-${comment.status}" data-comment-id="${comment.id}">
      <div class="dw-comment__head"><div class="dw-comment__who"><span class="dw-comment__reviewer">${esc(comment.reviewer)}</span>${comment.department ? `<span class="dw-comment__dept">${esc(comment.department)}</span>` : ''}<span class="dw-comment__id">#${comment.id}</span></div><span class="dw-badge dw-badge--${cls}"><i></i>${label}</span></div>
      <p class="dw-comment__body">${esc(comment.comment)}</p>
      ${!open && comment.resolution ? `<div class="dw-comment__resolution${comment.status === 'rejected' ? ' is-rejected' : ''}"><b>${comment.status === 'adopted' ? '采纳落实' : '不采纳理由'}</b><p>${esc(comment.resolution)}</p></div>` : ''}
      ${open && canAct ? `<div class="dw-comment__editor dw-comment__editor--dual"><select class="dw-input" data-disposition="${comment.id}" aria-label="评审意见 #${comment.id} 处理结论"><option value="">请选择处理结论</option><option value="adopted">采纳</option><option value="rejected">不采纳</option></select><textarea class="dw-input" data-resolution="${comment.id}" rows="2" placeholder="采纳：写明落实位置；不采纳：写明理由（均必填）"></textarea><button type="button" class="btn btn--primary dw-btn dw-btn--tiny" data-action="comment-dispose" data-comment-id="${comment.id}">登记处理</button></div>` : ''}
    </article>`;
  }

  function renderDualLine(phase, label, en, line, gov, editable) {
    const isIt = phase === 'it';
    const canAct = editable && gov.internal.signed && !gov.dual.complete;
    const comments = line.comments.length
      ? `<div class="dw-comments">${line.comments.map((comment) => renderCommentDual(comment, canAct)).join('')}</div>`
      : `<div class="dw-empty dw-empty--sm"><strong class="dw-empty__title">尚未登记${esc(label)}评审意见</strong><p class="dw-empty__desc">${gov.internal.signed && editable ? '点击下方“登记意见”录入真实评审意见。' : '内部评审签出后可登记并处理。'}</p></div>`;
    const stats = `<span class="dw-line__stat">共 ${line.total}</span>${line.open ? `<span class="dw-line__stat dw-line__stat--open">待处理 ${line.open}</span>` : ''}${line.adopted ? `<span class="dw-line__stat dw-line__stat--adopted">采纳 ${line.adopted}</span>` : ''}${line.rejected ? `<span class="dw-line__stat dw-line__stat--rejected">不采纳 ${line.rejected}</span>` : ''}`;
    const addForm = canAct ? `<details class="dw-addcomment"><summary>登记${esc(label)}意见</summary><form class="dw-addform" data-form="comment-add" data-phase="${phase}">
        <label class="dw-field"><span class="dw-field__label">评审人 / 角色 <i>*</i></span><input class="dw-input" name="reviewer" maxlength="80" required placeholder="${isIt ? '如：信息科技部架构师' : '如：分行风险经理'}" autocomplete="off"></label>
        <label class="dw-field"><span class="dw-field__label">所属部门 / 机构</span><input class="dw-input" name="department" maxlength="80" placeholder="${isIt ? '如：信息科技部' : '如：某分行风险管理部'}" autocomplete="off"></label>
        <label class="dw-field dw-field--wide"><span class="dw-field__label">评审意见 <i>*</i></span><textarea class="dw-input" name="comment" rows="2" maxlength="2000" required placeholder="具体、可执行、可追溯的用户侧意见"></textarea></label>
        <div class="dw-addform__actions"><button type="submit" class="btn btn--ghost dw-btn dw-btn--tiny">${icon('plus')}登记意见</button></div>
      </form></details>` : '';
    return `<div class="dw-line${isIt ? ' dw-line--it' : ''}">
      <div class="dw-line__head"><div class="dw-line__title"><i class="dw-line__dot"></i>${esc(label)}<span style="font-family:var(--mono);font-size:8px;color:var(--faint);letter-spacing:.08em">${en}</span></div><div class="dw-line__stats">${stats}</div></div>
      <div class="dw-line__body">${comments}</div>
      ${addForm}
      ${!gov.internal.signed && line.open ? `<div class="dw-line__hint">内部评审签出后，才可处理目标用户评审意见。</div>` : ''}
    </div>`;
  }

  function defaultScope() {
    const p = state.payload.project;
    const scope = p.domain || p.task || p.name;
    return `经用户与设计团队确认的设计范围为「${scope}」，以本设计包（含全部工作底稿、评审修订与发布版本）作为后续生成、开发、交付、试运行验收、付款结算及跟踪运维的基准。设计成果界定范围之外不新增成本；后续变更须按正式设计变更流程办理，不接受口头临时需求。`;
  }

  function renderGovernance() {
    const gov = state.payload.governance;
    const project = state.payload.project;
    const editable = gov.editable;
    const latest = gov.latest_release;
    const internal = gov.internal;
    const reportDone = gov.report.done;

    const reportCard = `<section class="dw-card dw-govcard dw-reportcard" id="dw-gov-report" aria-labelledby="dw-report-card-title">
      <div class="dw-reportcard__inner"><div class="dw-reportcard__main"><span class="dw-reporticon">${icon('file')}</span><div class="dw-reportcard__copy"><p class="dw-card__eyebrow">5.7.1 · COMPLETE DESIGN REPORT</p><div class="dw-reportcard__title" id="dw-report-card-title">设计完整报告 ${reportDone ? '<span class="dw-badge dw-badge--success"><i></i>已生成</span>' : '<span class="dw-badge dw-badge--pending"><i></i>待生成</span>'}</div><p class="dw-reportcard__desc">将各步骤成果物汇总为统一目录与版本号的完整报告，逐项对应全部交付物；实时汇总版可随时预览与下载，发布快照则锁定在成果包版本中。</p></div></div><div class="dw-reportcard__actions"><span class="dw-reportstamp" title="当前为实时汇总报告 r1"><strong>r1</strong><span>LIVE · ${reportDone ? 'READY' : 'DRAFT'}</span></span><button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-action="preview-report">${icon('eye')}预览 / 下载</button>${editable ? `<button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="generate-report" ${reportDone ? '' : 'disabled'}>${icon('refresh')}${reportDone ? '刷新报告' : '生成正式报告'}</button>` : ''}</div></div>
      ${!reportDone ? `<div class="dw-inlinehint" style="margin:13px 0 0">${icon('alert')}<span>完成前 ${state.catalog.items.findIndex((entry) => entry.code === '5.7.1')} 项工作底稿后，才可生成正式报告并受控完成 5.7.1。当前可在“阶段工作台 → 5.7.1”或上方按钮预览实时汇总版。</span></div>` : ''}
    </section>`;

    const internalComments = internal.comments.length ? internal.comments.map((comment) => renderCommentInternal(comment, editable)).join('') : `<div class="dw-empty dw-empty--sm"><strong class="dw-empty__title">尚未登记内部评审意见</strong><p class="dw-empty__desc">覆盖设计、本体、业务三视角，登记真实评审意见并逐条闭环。</p></div>`;
    const internalAdd = editable && !internal.signed ? `<details class="dw-addcomment"><summary>登记内部评审意见</summary><form class="dw-addform" data-form="comment-add" data-phase="internal">
        <label class="dw-field"><span class="dw-field__label">评审视角 <i>*</i></span><select class="dw-input" name="perspective"><option value="设计">设计视角</option><option value="本体">本体视角</option><option value="业务">业务视角</option></select></label>
        <label class="dw-field"><span class="dw-field__label">评审人 <i>*</i></span><input class="dw-input" name="reviewer" maxlength="80" required placeholder="如：设计评审组 · 产品" autocomplete="off"></label>
        <label class="dw-field"><span class="dw-field__label">部门 / 机构</span><input class="dw-input" name="department" maxlength="80" placeholder="如：产品设计部" autocomplete="off"></label>
        <label class="dw-field dw-field--full dw-field--wide"><span class="dw-field__label">评审意见 / 问题 <i>*</i></span><textarea class="dw-input" name="comment" rows="2" maxlength="2000" required placeholder="具体描述问题、位置与建议，便于后续逐条闭环"></textarea></label>
        <div class="dw-addform__actions"><button type="submit" class="btn btn--ghost dw-btn dw-btn--tiny">${icon('plus')}登记意见</button></div>
      </form></details>` : '';
    let signoff;
    if (internal.signed) {
      const session = internal.session;
      signoff = `<div class="dw-signoff is-done"><div class="dw-signoff__head"><div class="dw-signoff__title">${icon('shield')}内部评审已签出</div><span class="dw-badge dw-badge--success"><i></i>三视角覆盖 · 问题全部闭环</span></div><p class="dw-signoff__meta">签出人：${esc(session.reviewer)}${session.department ? ` · ${esc(session.department)}` : ''} · ${esc(fmtFull(session.created_at))}${session.note ? ` · ${esc(session.note)}` : ''}</p></div>`;
    } else if (internal.can_sign && editable) {
      signoff = `<div class="dw-signoff is-ready"><div class="dw-signoff__head"><div class="dw-signoff__title">${icon('shield')}内部评审签出</div><span class="dw-badge dw-badge--cyan"><i></i>已具备签出条件</span></div><form class="dw-signoff__form" data-form="internal-signoff"><label class="dw-field"><span class="dw-field__label">签出人 <i>*</i></span><input class="dw-input" name="reviewer" maxlength="80" required placeholder="如：产品委员会评审主持人" autocomplete="off"></label><label class="dw-field"><span class="dw-field__label">部门 / 机构</span><input class="dw-input" name="department" maxlength="80" placeholder="如：产品委员会" autocomplete="off"></label><label class="dw-field"><span class="dw-field__label">签出说明</span><input class="dw-input" name="note" maxlength="1000" placeholder="可选：评审会议、意见闭环结论" autocomplete="off"></label><button type="submit" class="btn btn--primary dw-btn dw-btn--sm">${icon('check')}确认签出</button></form></div>`;
    } else {
      signoff = `<div class="dw-signoff"><div class="dw-signoff__head"><div class="dw-signoff__title">${icon('shield')}内部评审签出</div><span class="dw-badge dw-badge--active"><i></i>尚有前置条件</span></div>${blockersHtml(internal.blockers, '必须先满足以下条件才能签出')}</div>`;
    }
    const internalCard = `<section class="dw-card dw-govcard" id="dw-gov-internal" aria-labelledby="dw-internal-title">
      <div class="dw-govcard__head"><div><p class="dw-card__eyebrow">5.7.2 · INTERNAL REVIEW</p><div class="dw-govcard__titleline"><h3 class="dw-govcard__title" id="dw-internal-title">内部评审 · 部门与公司两级</h3><span class="dw-govcard__stamp ${internal.signed ? 'dw-govcard__stamp--done' : 'dw-govcard__stamp--active'}">${internal.signed ? '已签出' : `待闭环 ${internal.open} 条`}</span></div><p class="dw-govcard__desc">组织部门与公司两级评审，覆盖设计、本体、业务三个视角；登记问题、跟踪闭环、签署意见。<strong>问题必须全部闭环后才可签出</strong>，不以“基本通过”代替闭环。</p></div><div class="dw-govcard__side"><span class="dw-badge dw-badge--violet">设计视角</span><span class="dw-badge dw-badge--teal">本体视角</span><span class="dw-badge dw-badge--blue">业务视角</span></div></div>
      <div class="dw-comments">${internalComments}</div>${internalAdd}${signoff}
    </section>`;

    const dualFooter = gov.dual.complete
      ? `<div class="dw-dual__done">${icon('checkCircle')}目标用户业务线与 IT 线评审均已完成，形成再次修订版设计包。</div><span class="dw-badge dw-badge--success"><i></i>5.7.3 已完成</span>`
      : `<div class="dw-dual__status">${blockersHtml(gov.dual.blockers, gov.dual.can_complete ? '已具备完成条件' : '双线评审完成条件')}</div><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="dual-complete" ${gov.dual.can_complete && editable ? '' : 'disabled'}>${icon('check')}确认双线评审完成</button>`;
    const dualCard = `<section class="dw-card dw-govcard" id="dw-gov-dual" aria-labelledby="dw-dual-title">
      <div class="dw-govcard__head"><div><p class="dw-card__eyebrow">5.7.3 · TARGET USER BUSINESS + IT REVIEW</p><div class="dw-govcard__titleline"><h3 class="dw-govcard__title" id="dw-dual-title">目标用户业务 + IT 双线评审</h3><span class="dw-govcard__stamp ${gov.dual.complete ? 'dw-govcard__stamp--done' : internal.signed ? 'dw-govcard__stamp--active' : ''}">${gov.dual.complete ? '已完成' : internal.signed ? '进行中' : '待内部签出'}</span></div><p class="dw-govcard__desc">分别组织目标用户业务线、IT 线评审，收集意见并逐条标注采纳 / 不采纳，修改设计文档形成再次修订版设计包。<strong>两条线都要覆盖，不采纳必须写明理由并留痕</strong>。</p></div><div class="dw-govcard__side"><span class="dw-badge dw-badge--teal">业务线 ${gov.business.disposed}/${gov.business.total}</span><span class="dw-badge dw-badge--blue">IT 线 ${gov.it.disposed}/${gov.it.total}</span></div></div>
      <div class="dw-dual__cols">${renderDualLine('business', '目标用户业务线', 'BUSINESS LINE', gov.business, gov, editable)}${renderDualLine('it', '目标用户 IT 线', 'IT LINE', gov.it, gov, editable)}</div>
      <div class="dw-dual__foot">${dualFooter}</div>
    </section>`;

    let confirmationHtml;
    if (gov.confirmation) {
      const c = gov.confirmation;
      confirmationHtml = `<div class="dw-doc"><div><div class="dw-doc__meta"><div><span>确认书编号</span><strong class="mono">${esc(c.doc_no)}</strong></div><div><span>用户确认人 / 角色</span><strong>${esc(c.signer)}</strong></div><div><span>确认日期</span><strong class="mono">${esc(c.signed_at)}</strong></div><div><span>登记时间</span><strong class="mono">${esc(fmtFull(c.updated_at || c.created_at))}</strong></div></div><div class="dw-doc__scope"><b>确认范围与效力</b>${esc(c.scope)}</div>${c.note ? `<div class="dw-doc__scope"><b>备注</b>${esc(c.note)}</div>` : ''}</div><div class="dw-doc__seal"><strong>已确认</strong><span>USER CONFIRMED</span><em>${esc(String(c.signed_at).slice(0, 10))}</em></div></div>`;
    } else {
      const ready = gov.dual.complete;
      const blockers = [];
      if (!internal.signed) blockers.push('内部评审尚未签出');
      if (!gov.dual.complete) blockers.push('目标用户业务线、IT 线评审尚未完成并确认');
      const disabled = !ready || !editable ? ' disabled' : '';
      const year = new Date().getFullYear();
      confirmationHtml = `${!ready ? blockersHtml(blockers, '办理确认前须完成') : ''}
        <form class="dw-formgrid dw-confirmform" data-form="confirmation" style="margin-top:${ready ? '16px' : '12px'};" novalidate>
          <label class="dw-field"><span class="dw-field__label">确认书编号 <i>*</i></span><input class="dw-input" name="doc_no" maxlength="80" value="SJQR-${year}-001" required autocomplete="off"${disabled}></label>
          <label class="dw-field"><span class="dw-field__label">用户确认人 / 角色 <i>*</i></span><input class="dw-input" name="signer" maxlength="80" placeholder="如：分管风险副行长（用户授权代表）" required autocomplete="off"${disabled}></label>
          <label class="dw-field"><span class="dw-field__label">确认日期 <i>*</i></span><input class="dw-input" type="date" name="signed_at" value="${todayLocal()}" required${disabled}></label>
          <label class="dw-field"><span class="dw-field__label">备注</span><input class="dw-input" name="note" maxlength="1000" placeholder="可选：确认会议、确认方式等" autocomplete="off"${disabled}></label>
          <label class="dw-field dw-field--wide"><span class="dw-field__label">确认范围与效力 <i>*</i></span><textarea class="dw-input" name="scope" rows="4" maxlength="3000" required${disabled}>${esc(defaultScope())}</textarea></label>
          <div class="dw-formactions" style="grid-column:1/-1;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;"><span class="dw-dialog__note">确认书是商务基准文件；范围外不新增成本，后续变更须走正式设计变更流程，不接受口头临时需求。</span><button type="submit" class="btn btn--primary dw-btn dw-btn--sm"${ready && editable ? '' : ' disabled'}>${icon('check')}登记用户设计确认书</button></div>
        </form>`;
    }
    const confirmationCard = `<section class="dw-card dw-govcard" id="dw-gov-confirm" aria-labelledby="dw-confirm-title">
      <div class="dw-govcard__head"><div><p class="dw-card__eyebrow">5.7.4 · USER DESIGN CONFIRMATION</p><div class="dw-govcard__titleline"><h3 class="dw-govcard__title" id="dw-confirm-title">用户设计确认</h3><span class="dw-govcard__stamp ${gov.confirmation ? 'dw-govcard__stamp--done' : gov.dual.complete ? 'dw-govcard__stamp--active' : ''}">${gov.confirmation ? '已确认 · 商务基准' : gov.dual.complete ? '可办理确认' : '待前置'}</span></div><p class="dw-govcard__desc">向用户说明确认范围与效力，完成用户正式确认：基于该设计开发、交付、试运行验收、付款结算、后续跟踪运维。确认后设计基线进入只读，修改必须先走独立设计变更流程。</p></div></div>
      ${confirmationHtml}
    </section>`;

    let releaseInner;
    if (latest) {
      const meta = latest.meta || {};
      const history = gov.releases.length > 1 ? `<div class="dw-versionhistory"><div class="dw-versionhistory__title">版本记录 · 只增不覆盖</div>${gov.releases.map((rel) => `<div class="dw-versionrow"><b>${esc(rel.version)}</b><span>${esc(rel.note || '设计成果发布')}</span><time>${esc(fmtShort(rel.created_at))}</time></div>`).join('')}</div>` : '';
      releaseInner = `<div class="dw-releasegrid"><div class="dw-releasecard"><div class="dw-releasecard__top"><div class="dw-release__version">${esc(latest.version)}<small>当前受控版本</small></div><span class="dw-badge dw-badge--${gov.open_changes ? 'amber' : 'success'}"><i></i>${gov.open_changes ? '变更中 · 待再发布' : '已发布 · 基线只读'}</span></div><div class="dw-release__meta"><div><span>成果包摘要 · SHA-256 前 16 位</span><strong class="mono">${esc(latest.digest)}</strong></div><div><span>发布人 · 时间</span><strong>${esc(latest.created_by)} · ${esc(fmtFull(latest.created_at))}</strong></div><div><span>移交对象</span><strong>${esc(meta.handoff_to || '产品生成阶段')}</strong></div><div><span>发布说明</span><strong>${esc(latest.note || '—')}</strong></div></div><div class="dw-release__block"><b>可复用资产清单与增购可复用范围</b>${esc(meta.reusable_assets || '—')}</div><div class="dw-release__block"><b>变更控制规程</b>${esc(meta.change_control || '—')}</div>${history}</div><div class="dw-releasepanel">${latestPanel(gov, editable)}</div></div>`;
    } else if (gov.can_release) {
      releaseInner = `<div class="dw-releasegrid" style="grid-template-columns:1fr;"><div class="dw-releasepanel">${renderReleaseForm()}</div></div>`;
    } else {
      releaseInner = `<div style="margin-top:15px;">${blockersHtml(gov.release_blockers, `达到内部发布条件还差 ${gov.release_blockers.length} 项`)}</div>`;
    }
    const releaseCard = `<section class="dw-card dw-govcard" id="dw-gov-release" aria-labelledby="dw-release-title">
      <div class="dw-govcard__head"><div><p class="dw-card__eyebrow">5.7.5 · RELEASE &amp; HANDOFF TO GENERATION</p><div class="dw-govcard__titleline"><h3 class="dw-govcard__title" id="dw-release-title">内部发布与移交生成</h3><span class="dw-govcard__stamp ${latest ? 'dw-govcard__stamp--done' : gov.can_release ? 'dw-govcard__stamp--active' : ''}">${latest ? esc(latest.version) + (gov.open_changes ? ' · 变更中' : ' · 已受控') : gov.can_release ? '可发布' : '待前置'}</span></div><p class="dw-govcard__desc">发布设计成果（含全部交付物与版本号），移交产品生成阶段，建立变更控制规程与可复用资产清单，登记增购可复用范围。<strong>版本不得覆盖式修改，只做增量变更</strong>；每次发布写入不可变快照与摘要。</p></div></div>
      ${releaseInner}
    </section>`;

    const changesHtml = gov.changes.length
      ? `<div class="dw-changeitems">${gov.changes.map((change) => `<article class="dw-changeitem${change.status === 'open' ? ' is-open' : ''}"><div class="dw-changeitem__head"><span class="dw-changeitem__title">${esc(change.title)}</span><span class="dw-badge dw-badge--${change.status === 'open' ? 'active' : 'success'}"><i></i>${change.status === 'open' ? '开放 · 基线已解锁' : '已随版本关闭'}</span><span class="dw-changeitem__time">${esc(fmtFull(change.created_at))}</span></div><div class="dw-changeitem__rows"><div class="dw-changeitem__row"><b>变更原因 / 依据</b><span>${esc(change.reason)}</span></div><div class="dw-changeitem__row"><b>影响的工作项 / 交付物</b><span>${esc(change.affected || '未填写')}</span></div><div class="dw-changeitem__row"><b>影响初判</b><span>${esc(change.impact || '未填写')}</span></div><div class="dw-changeitem__row"><b>状态</b><span>${change.status === 'open' ? '等待修改相关底稿并以增量版本重新发布。' : '已纳入受控发布归档，原版本快照保留。'}</span></div></div></article>`).join('')}</div>`
      : `<div class="dw-empty dw-empty--sm" style="margin-top:14px;"><strong class="dw-empty__title">暂无设计变更</strong><p class="dw-empty__desc">设计确认或发布后，任何范围、规则、接口或个性化差异的修改都须先登记独立变更，留存原因与影响分析。</p></div>`;
    const changesCard = `<section class="dw-card dw-changes" id="dw-gov-changes" aria-labelledby="dw-changes-title">
      <div class="dw-govcard__head"><div><p class="dw-card__eyebrow">DESIGN CHANGE CONTROL · 独立变更流程</p><h3 class="dw-card__title" id="dw-changes-title">设计变更控制</h3><p class="dw-card__desc">需求变更启动独立【设计变更流程】。版本不得覆盖式修改，只做增量变更：开放变更解锁当前基线，完成修改后重新发布生成下一个版本，原版本快照保持不变。</p></div><div class="dw-govcard__side"><button type="button" class="btn btn--ghost dw-btn dw-btn--sm" data-action="open-change-dialog">${icon('edit')}发起设计变更</button></div></div>
      ${changesHtml}
    </section>`;

    return `<div class="dw-govstack" style="margin-top:0;">
      <section class="dw-card dw-govhead">
        <div class="dw-govcard__head"><div><p class="dw-card__eyebrow">REVIEW · CONFIRM · RELEASE · GOVERNANCE</p><h3 class="dw-card__title" style="font-size:20px;">让设计在闭环中签出，在受控中移交</h3><p class="dw-card__desc">先内部评审闭环，再由目标用户业务与 IT 双条线逐条处置意见，然后形成用户设计确认书；只有用户确认后的设计包才可发布移交，版本只增不改。当前项目：<strong>${esc(project.name)}</strong>（${esc(gov.status_label)}）。</p></div><span class="dw-badge dw-badge--${latestsuccess(gov)}"><i></i>${esc(gov.status_label)}</span></div>
        ${renderGatesSteps(gov.gates)}
      </section>
      ${reportCard}${internalCard}${dualCard}${confirmationCard}${releaseCard}${changesCard}
    </div>`;
  }

  function latestsuccess(gov) {
    if (gov.latest_release && !gov.open_changes) return 'success';
    if (gov.open_changes) return 'amber';
    return 'cyan';
  }

  function latestPanel(gov, editable) {
    if (gov.can_release) {
      return `<div class="dw-release-success">${icon('checkCircle')}${gov.open_changes ? '开放变更已记录。确认修改完成后，可在此重新发布以生成下一个增量版本。' : '前置条件已全部满足，请填写发布与移交信息，生成不可变成果包。'}</div>${renderReleaseForm()}`;
    }
    if (gov.open_changes && editable) return blockersHtml(gov.release_blockers, '再次发布前尚待完成');
    if (gov.open_changes) return blockersHtml(gov.release_blockers, '当前变更待处理');
    return `<div class="dw-release-success" style="margin-bottom:0">${icon('checkCircle')}版本 ${esc(gov.latest_release.version)} 已发布并受控，当前基线只读。若用户提出新需求，请先发起独立设计变更。</div><div class="dw-special__actions" style="margin-top:12px;"><button type="button" class="btn btn--primary dw-btn dw-btn--sm" data-action="open-change-dialog">${icon('edit')}发起设计变更</button></div>`;
  }

  function renderReleaseForm() {
    return `<form class="dw-releaseform" data-form="release" novalidate>
      <div class="dw-releaseform__title">${icon('layers')}内部发布与移交登记</div>
      <div class="dw-formgrid">
        <label class="dw-field"><span class="dw-field__label">发布人 <i>*</i></span><input class="dw-input" name="released_by" maxlength="80" required placeholder="如：产品总设计师" autocomplete="off"></label>
        <label class="dw-field"><span class="dw-field__label">移交对象</span><input class="dw-input" name="handoff_to" maxlength="80" value="产品生成阶段" autocomplete="off"></label>
        <label class="dw-field dw-field--wide"><span class="dw-field__label">发布说明</span><input class="dw-input" name="note" maxlength="2000" placeholder="本次发布的主要内容、范围与说明" autocomplete="off"></label>
        <label class="dw-field dw-field--wide"><span class="dw-field__label">可复用资产清单与增购可复用范围 <i>*</i></span><textarea class="dw-input" name="reusable_assets" rows="3" maxlength="3000" required placeholder="列出沉淀的设计模板、本体构件、IPO/矩阵模板、评审模板等，以及增购可复用边界"></textarea></label>
        <label class="dw-field dw-field--wide"><span class="dw-field__label">变更控制规程</span><textarea class="dw-input" name="change_control" rows="2" maxlength="3000">版本只增不覆盖；需求变更须登记独立设计变更单，经影响评估与复核后随增量版本发布。</textarea></label>
      </div>
      <div class="dw-releaseform__foot"><span class="dw-releaseform__hint">发布后生成不可变成果包快照与 SHA-256 摘要；原版本永久保留。确认书界定的范围之外不新增成本。</span><button type="submit" class="btn btn--primary dw-btn dw-btn--sm">${icon('check')}发布并移交生成</button></div>
    </form>`;
  }

  // -------------------------------------------------------------------------
  // ACTIONS · saves & workflow
  // -------------------------------------------------------------------------
  function markInvalid(control) {
    if (control) { control.classList.add('is-invalid'); control.focus(); }
  }

  async function closeInternalComment(commentId) {
    const textarea = $(`#dw-panel-governance textarea[data-resolution="${commentId}"]`);
    const resolution = textarea ? textarea.value.trim() : '';
    if (!resolution) { markInvalid(textarea); toast('闭环内部评审问题须填写处理结果：改了什么、落在哪个工作项。', 'error'); return; }
    startBusy('正在闭环内部评审问题…');
    try {
      const payload = await api(projectUrl(`/reviews/${commentId}`), { method: 'PATCH', body: JSON.stringify({ status: 'closed', resolution }) });
      refreshPayload(payload, { resetMatrix: true });
      toast('内部评审意见已闭环。问题全部闭环且三视角覆盖后，即可签出。', 'success');
    } catch (error) { showError(error); } finally { stopBusy(); }
  }

  async function disposeDualComment(commentId) {
    const container = $(`#dw-panel-governance .dw-comment[data-comment-id="${commentId}"]`);
    const select = container && $(`select[data-disposition="${commentId}"]`, container);
    const textarea = container && $(`textarea[data-resolution="${commentId}"]`, container);
    const status = select ? select.value : '';
    const resolution = textarea ? textarea.value.trim() : '';
    if (!status) { markInvalid(select); toast('请选择处理结论：采纳或不采纳。', 'error'); return; }
    if (!resolution) { markInvalid(textarea); toast(status === 'rejected' ? '不采纳必须写明理由并留痕。' : '采纳须写明落实位置或处理方式。', 'error'); return; }
    startBusy('正在登记目标用户评审意见处理…');
    try {
      const payload = await api(projectUrl(`/reviews/${commentId}`), { method: 'PATCH', body: JSON.stringify({ status, resolution }) });
      refreshPayload(payload, { resetMatrix: true });
      toast(status === 'rejected' ? '已登记不采纳并留存理由。' : '已登记采纳及落实说明。', 'success');
    } catch (error) { showError(error); } finally { stopBusy(); }
  }

  async function completeDualReview() {
    startBusy('正在确认目标用户双线评审完成…');
    try {
      const payload = await api(projectUrl('/reviews/dual/complete'), { method: 'POST', body: JSON.stringify({ note: '' }) });
      refreshPayload(payload, { resetMatrix: true });
      toast('目标用户业务线与 IT 线评审已完成，5.7.3 已受控完成。请办理用户设计确认。', 'success');
    } catch (error) { showError(error); } finally { stopBusy(); }
  }

  async function generateReport() {
    startBusy('正在汇总全部成果生成设计完整报告…');
    try {
      const result = await api(projectUrl('/report/generate'), { method: 'POST', body: JSON.stringify({}) });
      state.report = result.report;
      refreshPayload(result.payload, { resetMatrix: true });
      toast('设计完整报告已生成并受控完成 5.7.1。可预览或下载完整报告。', 'success');
    } catch (error) { showError(error); } finally { stopBusy(); }
  }

  async function openReportPreview() {
    if (!state.payload) return;
    const dialog = $('#dw-report-dialog');
    const body = $('.dw-reportbody', dialog);
    const pre = $('#dw-report-preview', dialog);
    body.classList.remove('has-report');
    pre.textContent = '';
    $('#dw-report-meta').textContent = '由当前工作底稿实时汇总，逐项对应全部交付物。';
    $('#dw-report-download').href = `${projectUrl('/export')}?download=true`;
    if (!dialog.open) dialog.showModal();
    try {
      const report = await api(projectUrl('/report'));
      state.report = report;
      pre.textContent = report.markdown;
      body.classList.add('has-report');
      $('#dw-report-meta').textContent = `${report.title} · ${report.char_count.toLocaleString()} 字符 · 摘要 ${report.digest} · ${fmtFull(report.generated_at)}`;
    } catch (error) {
      dialog.close();
      showError(error);
    }
  }

  function triggerExport() {
    if (!state.payload) return;
    const anchor = document.createElement('a');
    anchor.href = `${projectUrl('/export')}?download=true`;
    anchor.download = '';
    anchor.style.display = 'none';
    document.body.appendChild(anchor);
    anchor.click();
    window.setTimeout(() => anchor.remove(), 1000);
    toast(state.payload.governance.latest_release ? '正在下载已发布版本对应的设计成果包报告…' : '正在导出当前设计成果包（Markdown）…', 'info');
  }

  function openProjectDialog() {
    const dialog = $('#dw-project-dialog');
    const form = $('#dw-project-form');
    form.reset();
    $$('.is-invalid', form).forEach((el) => el.classList.remove('is-invalid'));
    if (!dialog.open) dialog.showModal();
    const first = $('input[name="name"]', form);
    if (first) window.setTimeout(() => first.focus(), 60);
  }

  function openChangeDialog() {
    if (!state.payload) return;
    const dialog = $('#dw-change-dialog');
    const form = $('#dw-change-form');
    form.reset();
    $$('.is-invalid', form).forEach((el) => el.classList.remove('is-invalid'));
    if (!dialog.open) dialog.showModal();
    const first = $('input[name="title"]', form);
    if (first) window.setTimeout(() => first.focus(), 60);
  }

  async function submitProjectForm(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    const name = String(data.name || '').trim();
    if (name.length < 2) { const input = form.elements.name; input.classList.add('is-invalid'); input.focus(); toast('请填写至少 2 个字符的项目名称。', 'error'); return; }
    $$('.is-invalid', form).forEach((el) => el.classList.remove('is-invalid'));
    startBusy('正在创建项目并初始化 50 项工作底稿…');
    try {
      const payload = await api('/api/design/projects', { method: 'POST', body: JSON.stringify(data) });
      $('#dw-project-dialog').close();
      state.currentId = payload.project.id;
      state.payload = payload;
      state.projects = state.projects.filter((project) => project.id !== payload.project.id);
      syncProjectSummary();
      state.stage = 1;
      state.selectedItem = '1.1';
      state.dirty = false;
      state.matrixDraft = null;
      state.matrixDirty = false;
      state.view = 'workbench';
      state.report = null;
      try { window.localStorage.setItem('dw.project', payload.project.id); } catch (_) { /* ignore */ }
      updateTabUI();
      renderProjectPicker();
      renderKpis();
      renderActiveView();
      $('#workbench').scrollIntoView({ behavior: 'smooth', block: 'start' });
      toast('空白设计项目已创建，五阶段 50 项工作底稿已就绪；请从 1.1 导入商务获客线索开始。', 'success');
    } catch (error) { showError(error); } finally { stopBusy(); }
  }

  async function submitChangeForm(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    const title = String(data.title || '').trim();
    const reason = String(data.reason || '').trim();
    if (title.length < 2) { const input = form.elements.title; input.classList.add('is-invalid'); input.focus(); toast('请填写至少 2 个字符的变更标题。', 'error'); return; }
    if (!reason) { const input = form.elements.reason; input.classList.add('is-invalid'); input.focus(); toast('请填写变更原因与依据。', 'error'); return; }
    $$('.is-invalid', form).forEach((el) => el.classList.remove('is-invalid'));
    startBusy('正在登记独立设计变更…');
    try {
      const wasLocked = state.payload && ['confirmed', 'released'].includes(state.payload.project.status);
      const payload = await api(projectUrl('/changes'), { method: 'POST', body: JSON.stringify(data) });
      $('#dw-change-dialog').close();
      refreshPayload(payload, { resetMatrix: true });
      const gov = state.payload.governance;
      if (gov.editable && wasLocked) toast('设计变更已登记，当前基线已解锁。请修改受影响的工作底稿，完成后重新发布增量版本。', 'success');
      else toast('设计变更已登记为开放状态，将纳入下一次发布归档。', 'success');
    } catch (error) { showError(error); } finally { stopBusy(); }
  }

  function jumpGovernance(key) {
    const section = GATE_SECTION[key] || 'dw-gov-report';
    if (state.view !== 'governance') {
      if (!setView('governance')) return;
    }
    window.setTimeout(() => {
      const target = document.getElementById(section);
      if (target) { target.scrollIntoView({ behavior: 'smooth', block: 'start' }); target.classList.remove('dw-flash-target'); void target.offsetWidth; target.classList.add('dw-flash-target'); }
    }, 80);
  }

  function gotoPhase(phaseId) {
    const id = Number(phaseId);
    if (!state.catalog || !phaseOf(id)) return;
    if (!confirmLeaveCurrent()) return;
    state.dirty = false; state.matrixDirty = false; state.matrixDraft = null;
    state.stage = id;
    const phaseItems = state.catalog.items.filter((item) => item.phase === id);
    state.selectedItem = phaseItems[0] ? phaseItems[0].code : '1.1';
    state.view = 'workbench';
    updateTabUI();
    renderActiveView();
    $('#workbench').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function selectItem(code) {
    const item = state.itemMap[code];
    if (!item) return;
    if (!confirmLeaveCurrent()) return;
    state.dirty = false; state.matrixDirty = false; state.matrixDraft = null;
    state.stage = item.phase;
    state.selectedItem = code;
    const changed = state.view !== 'workbench';
    state.view = 'workbench';
    updateTabUI();
    renderActiveView();
    if (changed || code === '5.7.5') $('#workbench').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function handleFormSubmit(event) {
    const form = event.target.closest('form[data-form]');
    if (!form) return;
    event.preventDefault();
    const kind = form.dataset.form;
    const data = Object.fromEntries(new FormData(form).entries());
    try {
      if (kind === 'comment-add') {
        const phase = form.dataset.phase;
        const body = { phase, perspective: phase === 'internal' ? data.perspective : '', reviewer: String(data.reviewer || '').trim(), department: String(data.department || '').trim(), comment: String(data.comment || '').trim() };
        if (!body.reviewer || !body.comment || (phase === 'internal' && !body.perspective)) { toast('请完整填写评审人、评审视角（内部）与评审意见。', 'error'); return; }
        startBusy('正在登记评审意见…');
        try {
          const payload = await api(projectUrl('/reviews'), { method: 'POST', body: JSON.stringify(body) });
          refreshPayload(payload, { resetMatrix: true });
          toast(phase === 'internal' ? '内部评审意见已登记，请逐条闭环。' : '目标用户评审意见已登记，请逐条标注采纳或不采纳。', 'success');
        } finally { stopBusy(); }
      } else if (kind === 'internal-signoff') {
        const body = { reviewer: String(data.reviewer || '').trim(), department: String(data.department || '').trim(), note: String(data.note || '').trim() };
        if (!body.reviewer) { toast('请填写内部评审签出人。', 'error'); return; }
        startBusy('正在签出内部评审…');
        try {
          const payload = await api(projectUrl('/reviews/internal/signoff'), { method: 'POST', body: JSON.stringify(body) });
          refreshPayload(payload, { resetMatrix: true });
          toast('内部评审已签出，5.7.2 已完成。请组织目标用户业务线与 IT 线评审。', 'success');
        } finally { stopBusy(); }
      } else if (kind === 'confirmation') {
        const body = { doc_no: String(data.doc_no || '').trim(), scope: String(data.scope || '').trim(), signer: String(data.signer || '').trim(), signed_at: String(data.signed_at || '').trim(), note: String(data.note || '').trim() };
        if (!body.doc_no || !body.scope || !body.signer || !body.signed_at) { toast('请完整填写确认书编号、确认人、确认日期与确认范围。', 'error'); return; }
        startBusy('正在登记用户设计确认书…');
        try {
          const payload = await api(projectUrl('/confirmation'), { method: 'POST', body: JSON.stringify(body) });
          refreshPayload(payload, { resetMatrix: true });
          toast('用户设计确认书已登记，设计基线进入只读。下一步可办理内部发布与移交生成。', 'success');
        } finally { stopBusy(); }
      } else if (kind === 'release') {
        const body = { released_by: String(data.released_by || '').trim(), note: String(data.note || '').trim(), reusable_assets: String(data.reusable_assets || '').trim(), handoff_to: String(data.handoff_to || '').trim(), change_control: String(data.change_control || '').trim() };
        if (!body.released_by || !body.reusable_assets) { toast('请填写发布人，以及可复用资产清单与增购可复用范围。', 'error'); return; }
        startBusy('正在固化不可变版本快照并发布移交…');
        try {
          const payload = await api(projectUrl('/release'), { method: 'POST', body: JSON.stringify(body) });
          refreshPayload(payload, { resetMatrix: true });
          const rel = payload.governance.latest_release;
          toast(`设计成果 ${rel.version} 已发布并移交，快照摘要 ${rel.digest}；当前基线只读，后续变更须走独立流程。`, 'success');
        } finally { stopBusy(); }
      }
    } catch (error) { showError(error); }
  }

  async function handleAction(button) {
    const action = button.dataset.action;
    if (action === 'save-draft') { await saveDeliverable(false); return; }
    if (action === 'save-complete') { await saveDeliverable(true); return; }
    if (action === 'add-row') { addTableRow(button.dataset.block); return; }
    if (action === 'delete-row') { deleteTableRow(button); return; }
    if (action === 'goto-matrix') { if (setView('matrix')) { const target = $('#dw-panel-matrix'); if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' }); } return; }
    if (action === 'goto-governance') { if (state.view !== 'governance') setView('governance'); if (button.dataset.section) window.setTimeout(() => { const target = document.getElementById(button.dataset.section); if (target) { target.scrollIntoView({ behavior: 'smooth', block: 'start' }); target.classList.remove('dw-flash-target'); void target.offsetWidth; target.classList.add('dw-flash-target'); } }, 80); return; }
    if (action === 'preview-report') { await openReportPreview(); return; }
    if (action === 'generate-report') { await generateReport(); return; }
    if (action === 'open-change-dialog') { openChangeDialog(); return; }
    if (action === 'open-project-dialog') { openProjectDialog(); return; }
    if (action === 'matrix-apply-recommended') { applyMatrixRecommendation(); return; }
    if (action === 'save-matrix') { await saveMatrix(); return; }
    if (action === 'comment-close') { await closeInternalComment(Number(button.dataset.commentId)); return; }
    if (action === 'comment-dispose') { await disposeDualComment(Number(button.dataset.commentId)); return; }
    if (action === 'dual-complete') { await completeDualReview(); return; }
  }

  // -------------------------------------------------------------------------
  // EVENT WIRING
  // -------------------------------------------------------------------------
  function bindStaticEvents() {
    document.addEventListener('click', (event) => {
      const closer = event.target.closest('[data-close-dialog]');
      if (closer) { const dialog = closer.closest('dialog'); if (dialog) dialog.close(); return; }
      const dialog = event.target.closest('dialog');
      if (dialog && event.target === dialog) dialog.close();
    }, true);

    root.addEventListener('click', async (event) => {
      const anchor = event.target.closest('a[href]');
      if (anchor && anchor.getAttribute('href').startsWith('#')) {
        // 页内锚点：工作台入口不丢弃用户正在编辑的内容。
        return;
      }
      const actionButton = event.target.closest('[data-action]');
      if (actionButton) { event.preventDefault(); await handleAction(actionButton); return; }
      const tab = event.target.closest('.dw-tab[data-view]');
      if (tab) { setView(tab.dataset.view); return; }
      const phaseLink = event.target.closest('[data-jump-phase]');
      if (phaseLink) { gotoPhase(phaseLink.dataset.jumpPhase); return; }
      const govJump = event.target.closest('[data-gov-jump]');
      if (govJump) { jumpGovernance(govJump.dataset.govJump); return; }
      const stageSelect = event.target.closest('[data-stage-select]');
      if (stageSelect) {
        const id = Number(stageSelect.dataset.stageSelect);
        if (id === state.stage) return;
        if (!confirmLeaveCurrent()) return;
        state.dirty = false; state.matrixDirty = false; state.matrixDraft = null;
        state.stage = id;
        const items = state.catalog.items.filter((item) => item.phase === id);
        state.selectedItem = items[0] ? items[0].code : state.selectedItem;
        renderActiveView();
        const list = $('.dw-itemlist');
        if (list) list.scrollTop = 0;
        return;
      }
      const selectButton = event.target.closest('[data-select-item]');
      if (selectButton) { selectItem(selectButton.dataset.selectItem); return; }
      const nodeCard = event.target.closest('.dw-nodecard[data-node-id]');
      if (nodeCard) { focusScoreRow(nodeCard.dataset.nodeId); return; }
    });

    const projectSelect = $('#dw-project-select');
    if (projectSelect) {
      projectSelect.addEventListener('change', async (event) => {
        const previous = state.currentId;
        const nextId = event.target.value;
        if (!nextId || nextId === previous) return;
        if (!confirmLeaveCurrent()) { event.target.value = previous; return; }
        state.dirty = false; state.matrixDirty = false; state.matrixDraft = null;
        startBusy('正在切换设计项目…');
        try { await loadProject(nextId); toast(`已切换到「${state.payload.project.name}」。`, 'info'); }
        catch (error) { event.target.value = previous; showError(error); }
        finally { stopBusy(); }
      });
    }
    const newBtn = $('#dw-new-project');
    if (newBtn) newBtn.addEventListener('click', openProjectDialog);
    const exportBtn = $('#dw-export-btn');
    if (exportBtn) exportBtn.addEventListener('click', triggerExport);

    const projectForm = $('#dw-project-form');
    if (projectForm) {
      projectForm.addEventListener('submit', submitProjectForm);
      projectForm.addEventListener('input', (event) => { event.target.classList.remove('is-invalid'); });
    }
    const changeForm = $('#dw-change-form');
    if (changeForm) {
      changeForm.addEventListener('submit', submitChangeForm);
      changeForm.addEventListener('input', (event) => { event.target.classList.remove('is-invalid'); });
    }

    root.addEventListener('submit', handleFormSubmit);

    const workbenchPanel = $('#dw-panel-workbench');
    workbenchPanel.addEventListener('input', (event) => {
      const target = event.target;
      if (!target.closest('#dw-editor')) return;
      if (!target.matches('input, textarea, select')) return;
      target.classList.remove('is-invalid');
      markWorkbenchDirty();
      clearEditorErrors();
    });
    workbenchPanel.addEventListener('change', (event) => {
      const target = event.target;
      if (!target.closest('#dw-editor')) return;
      if (!target.matches('input, textarea, select')) return;
      target.classList.remove('is-invalid');
      markWorkbenchDirty();
      clearEditorErrors();
    });

    const matrixPanel = $('#dw-panel-matrix');
    matrixPanel.addEventListener('input', (event) => {
      if (event.target.matches('textarea[data-score-rationale]')) handleMatrixInput(event);
    });
    matrixPanel.addEventListener('change', (event) => {
      if (event.target.matches('[data-score-toggle], [data-metric], [data-score-exclusion]')) handleMatrixInput(event);
    });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        const open = $$('dialog[open]', document);
        if (open.length) { event.preventDefault(); open[open.length - 1].close(); }
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        if (state.view === 'workbench' && state.payload && state.payload.governance.editable) { event.preventDefault(); saveDeliverable(false); }
        else if (state.view === 'matrix' && state.payload && state.payload.governance.editable) { event.preventDefault(); saveMatrix(); }
      }
    });

    window.addEventListener('beforeunload', (event) => {
      if ((state.view === 'workbench' && state.dirty) || (state.view === 'matrix' && state.matrixDirty)) {
        event.preventDefault();
        event.returnValue = '';
      }
    });
  }

  init();
})();
