/* ==========================================================================
   产品设计工作区 · Skill 驱动的六阶段编辑器
   原生 JS；所有 HTML 片段来自已清洗的服务端数据或本文件固定模板。
   ========================================================================== */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = (value) =>
    String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  const clone = (value) => JSON.parse(JSON.stringify(value));

  const ICONS = {
    bank: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9.5 12 4l9 5.5M5 10v8m4.6-8v8m4.8-8v8M19 10v8M3 20h18M3 10h18" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    heart: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h4l2.2-5.2L12.8 17 15 12h6" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M19.2 4.7a4.2 4.2 0 0 0-5.9 0L12 6l-1.3-1.3a4.2 4.2 0 0 0-5.9 5.9L12 17.7l7.2-7.1a4.2 4.2 0 0 0 0-5.9Z" fill="none" stroke="currentColor" stroke-width="1.2" opacity=".55"/></svg>',
    factory: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 20V9.2l5.3 3V9.2l5.3 3V9.2l5.4 3V4h2v16H3Z" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/><path d="M7 16h2m4 0h2m3 0h1" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    spark: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5c.6 5.2 3.1 7.7 8.3 8.3-5.2.6-7.7 3.1-8.3 8.3-.6-5.2-3.1-7.7-8.3-8.3 5.2-.6 7.7-3.1 8.3-8.3Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>',
  };
  const STATE_LABELS = { not_started: '未开始', in_progress: '进行中', completed: '已完成' };
  const CHECK_SVG = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2.4 6.2 2.3 2.3 4.9-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const PLUS_SVG = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 2v8M2 6h8" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>';
  const REMOVE_SVG = '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 4h9M5.2 4V2.7h3.6V4m-5 0 .5 7.4h4.4L9.2 4M5.8 6.2v3.2m2.4-3.2v3.2" fill="none" stroke="currentColor" stroke-width="1.15" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ARROW_SVG = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  const state = {
    booted: false,
    projects: [],
    presets: [],
    payload: null,
    currentKey: null,
    values: {},
    dirty: false,
    saving: false,
    savePromise: null,
    revision: 0,
    saveTimer: 0,
    toastTimer: 0,
    previewTab: 'doc',
    preview: null,
    draft: null,
    creating: false,
  };

  async function api(url, options = {}) {
    const opts = { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } };
    if (opts.body && typeof opts.body !== 'string') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(url, opts);
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) {
      let detail = data?.detail;
      if (Array.isArray(detail)) {
        detail = detail.map((item) => item.msg || '请求内容不合法').join('；');
      } else if (detail && typeof detail === 'object') {
        detail = detail.message || JSON.stringify(detail);
      }
      throw new Error(detail || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  function toast(message, kind = 'ok') {
    const node = $('#ds-toast');
    if (!node) return;
    window.clearTimeout(state.toastTimer);
    node.textContent = message;
    node.dataset.kind = kind;
    node.classList.add('is-visible');
    state.toastTimer = window.setTimeout(() => node.classList.remove('is-visible'), kind === 'error' ? 4800 : 2800);
  }

  function showView(name) {
    for (const view of ['loading', 'error', 'empty', 'workspace']) {
      const node = $(`#ds-${view}`);
      if (node) node.hidden = view !== name;
    }
  }

  function setSaveState(kind, text) {
    const wrap = $('#ds-save-state');
    if (!wrap) return;
    wrap.dataset.state = kind;
    $('#ds-save-text').textContent = text;
  }

  function setFootNote(text, kind = '') {
    const node = $('#ds-foot-note');
    if (!node) return;
    node.textContent = text;
    node.classList.toggle('is-warn', kind === 'warn');
    node.classList.toggle('is-error', kind === 'error');
  }

  function dispatchProjectChanged() {
    if (!state.payload) return;
    window.dispatchEvent(
      new CustomEvent('swm:design-project-changed', {
        detail: { projectId: state.payload.project.id, projectName: state.payload.project.name },
      })
    );
  }

  // ------------------------------------------------------------------------
  // 加载项目与领域模板
  // ------------------------------------------------------------------------
  async function boot() {
    if (state.booted) return;
    state.booted = true;
    showView('loading');
    try {
      const [presets, projects] = await Promise.all([api('/api/skill-projects/domains'), api('/api/skill-projects')]);
      state.presets = presets.presets || [];
      state.projects = projects.items || [];
      if (!state.projects.length) {
        showView('empty');
        return;
      }
      const stored = sessionStorage.getItem('swm.design.project');
      const preferred = state.projects.some((item) => item.id === stored) ? stored : state.projects[0].id;
      await openProject(preferred, { initial: true });
    } catch (error) {
      showError(error);
    }
  }

  function showError(error) {
    showView('error');
    $('#ds-error-text').textContent = error?.message || '未知错误，请稍后重试。';
  }

  async function refreshProjects() {
    const projects = await api('/api/skill-projects');
    state.projects = projects.items || [];
    renderProjectSelect();
  }

  async function openProject(projectId, opts = {}) {
    if (state.dirty) {
      const ok = await saveCurrent({ autosave: false });
      if (!ok) return false;
    }
    if (!opts.silent) showView('loading');
    try {
      const payload = await api(`/api/skill-projects/${encodeURIComponent(projectId)}`);
      state.payload = payload;
      state.values = clone(payload.values || {});
      state.dirty = false;
      state.revision = 0;
      state.saving = false;
      state.savePromise = null;
      window.clearTimeout(state.saveTimer);
      const validKeys = payload.stages.map((stage) => stage.key);
      const perProject = sessionStorage.getItem(`swm.design.stage.${projectId}`);
      const legacyStage = sessionStorage.getItem('swm.design.stage');
      let preferred = perProject || legacyStage;
      if (!validKeys.includes(preferred)) {
        preferred = payload.progress.next_stage || payload.stages[0]?.key || null;
      }
      state.currentKey = preferred;
      if (state.currentKey) sessionStorage.setItem(`swm.design.stage.${projectId}`, state.currentKey);
      sessionStorage.setItem('swm.design.project', projectId);
      setSaveState('saved', '已保存');
      setFootNote('内容会实时保存，也可以按 Ctrl / ⌘ + S 立即保存。');
      renderWorkspace();
      showView('workspace');
      dispatchProjectChanged();
      return true;
    } catch (error) {
      if (!opts.silent) showError(error);
      else toast(error.message || '切换项目失败', 'error');
      return false;
    }
  }

  function renderProjectSelect() {
    const select = $('#ds-project-select');
    if (!select) return;
    const currentId = state.payload?.project.id || '';
    const items = state.projects.length
      ? state.projects
      : state.payload
        ? [{ id: currentId, name: state.payload.project.name }]
        : [];
    select.innerHTML = items
      .map((item) => `<option value="${esc(item.id)}"${item.id === currentId ? ' selected' : ''}>${esc(item.name)}</option>`)
      .join('');
  }

  function renderWorkspace() {
    const payload = state.payload;
    if (!payload) return;
    renderProjectSelect();
    $('#ds-project-title').textContent = payload.project.name;
    $('#ds-project-domain').textContent =
      `${payload.project.domain || '领域待补充'} · ${payload.skill.name} v${payload.skill.version}${payload.project.is_sample ? ' · 示例草案，可修改' : ''}`;
    $('#ds-skill-chip').textContent = `${payload.skill.name} · v${payload.skill.version}`;
    $('#ds-skill-chip').title = payload.skill.description || '';
    $$('#ds-export-doc, #ds-export-ttl').forEach((button) => {
      button.disabled = false;
    });
    renderProgress();
    renderStage();
  }

  function renderProgress() {
    const payload = state.payload;
    if (!payload) return;
    const progress = payload.progress;
    $('#ds-progress-percent').textContent = `${progress.progress_percent}%`;
    $('#ds-progress-caption').textContent = `已完成 ${progress.completed_stages} / ${progress.total_stages} 阶段`;
    $('#ds-progress-bar').style.width = `${Math.max(0, Math.min(100, progress.progress_percent))}%`;
    $('#ds-progress-track').setAttribute('aria-valuenow', String(progress.progress_percent));
    renderSteps();
  }

  function renderSteps() {
    const payload = state.payload;
    const list = $('#ds-steps');
    if (!payload || !list) return;
    list.innerHTML = payload.stages
      .map((stage) => {
        const active = stage.key === state.currentKey;
        const stageState = stage.state;
        const hint =
          stageState.state === 'completed'
            ? '已完成'
            : stageState.state === 'in_progress'
              ? `进行中 ${stageState.filled_sections}/${stageState.total_sections}`
              : '未填写';
        return `<li><button type="button" class="ds-step${active ? ' is-active' : ''}${stageState.completed ? ' is-completed' : ''}" data-stage-key="${esc(stage.key)}" aria-current="${active ? 'step' : 'false'}" title="${esc(stage.title)} · ${esc(STATE_LABELS[stageState.state])}">
          <span class="ds-step__no">${String(stage.index + 1).padStart(2, '0')}</span>
          <span class="ds-step__copy"><span class="ds-step__title">${esc(stage.title)}</span><span class="ds-step__hint">${esc(hint)}</span></span>
          <span class="ds-step__check" aria-hidden="true">${CHECK_SVG}</span>
        </button></li>`;
      })
      .join('');
  }

  // ------------------------------------------------------------------------
  // 阶段表单
  // ------------------------------------------------------------------------
  function stageByKey(key) {
    return state.payload?.stages.find((stage) => stage.key === key) || null;
  }

  function currentStage() {
    return stageByKey(state.currentKey);
  }

  function isBlankValue(section, value) {
    if (section.type === 'rows') return !Array.isArray(value) || value.length === 0;
    return !String(value ?? '').trim();
  }

  function sectionFilled(section, value) {
    if (section.type === 'rows') {
      return Array.isArray(value) && value.length >= Math.max(1, Number(section.min_rows || 0));
    }
    return Boolean(String(value ?? '').trim());
  }

  function computeStageState(stage, values) {
    const sections = stage.sections || [];
    const filled = sections.filter((section) => sectionFilled(section, values[section.key])).length;
    const requiredOk = sections
      .filter((section) => section.required)
      .every((section) => sectionFilled(section, values[section.key]));
    const anyRequired = stage.any_required || [];
    const anyOk =
      !anyRequired.length ||
      anyRequired.some((key) => {
        const section = sections.find((item) => item.key === key);
        return section && sectionFilled(section, values[key]);
      });
    const completed = requiredOk && anyOk;
    const started = filled > 0;
    return {
      state: completed ? 'completed' : started ? 'in_progress' : 'not_started',
      completed,
      filled_sections: filled,
      total_sections: sections.length,
    };
  }

  function updateLiveStageState() {
    const stage = currentStage();
    if (!stage) return;
    const values = state.values[stage.key] || {};
    const live = computeStageState(stage, values);
    const status = $('#ds-stage-status');
    if (status) {
      status.dataset.state = live.state;
      status.textContent = STATE_LABELS[live.state];
    }
    const meterText = $('#ds-stage-meter-text');
    const meterBar = $('#ds-stage-meter-bar');
    if (meterText) meterText.textContent = `${live.filled_sections} / ${live.total_sections}`;
    if (meterBar) meterBar.style.width = `${live.total_sections ? Math.round((live.filled_sections / live.total_sections) * 100) : 0}%`;
  }

  function columnWidth(column) {
    const label = `${column.label || ''}${column.placeholder || ''}`;
    const estimated = Math.max(String(column.label || '').length * 15 + 36, Math.min(String(column.placeholder || '').length * 13 + 36, 230));
    return Math.max(118, Math.min(230, Math.round(estimated || 140)));
  }

  function rowsMarkup(section, rows) {
    const columns = section.columns || [];
    const widths = columns.map(columnWidth);
    const minWidth = widths.reduce((sum, width) => sum + width, 0) + 44;
    const data = Array.isArray(rows) ? rows : [];
    let table = '';
    if (data.length) {
      table = `<table style="min-width:${minWidth}px">
        <colgroup>${widths.map((width) => `<col style="width:${width}px">`).join('')}<col style="width:44px"></colgroup>
        <thead><tr>${columns.map((column) => `<th scope="col">${esc(column.label)}</th>`).join('')}<th><span class="ds-sr-only">操作</span></th></tr></thead>
        <tbody>${data
          .map(
            (row, rowIndex) => `<tr>${columns
              .map(
                (column) =>
                  `<td><input type="text" data-row-index="${rowIndex}" data-col="${esc(column.key)}" aria-label="${esc(`${column.label}，第 ${rowIndex + 1} 行`)}" value="${esc(row?.[column.key] ?? '')}" placeholder="${esc(column.placeholder || '')}" maxlength="4000" spellcheck="false"></td>`
              )
              .join('')}<td class="ds-rows__action"><button type="button" class="ds-rowbtn ds-rowbtn--remove" data-row-action="remove" data-row-index="${rowIndex}" title="删除第 ${rowIndex + 1} 行" aria-label="删除第 ${rowIndex + 1} 行">${REMOVE_SVG}</button></td></tr>`
          )
          .join('')}</tbody></table>`;
    } else {
      table = '<div class="ds-rows__empty">暂无记录。点击下方「添加一行」开始填写。</div>';
    }
    return `<div class="ds-rows" data-rows-key="${esc(section.key)}">
      <div class="ds-rows__scroll">${table}</div>
      <div class="ds-rows__foot">
        <span class="ds-rows__count">共 ${data.length} 行${section.min_rows ? `，至少 ${section.min_rows} 行` : ''}</span>
        <button type="button" class="ds-addrow" data-row-action="add" data-rows-key="${esc(section.key)}">${PLUS_SVG}添加一行</button>
      </div>
    </div>`;
  }

  function renderSection(section, value) {
    const required = section.required
      ? '<span class="ds-req">必填</span>'
      : section.type === 'rows' && section.key && (currentStage()?.any_required || []).includes(section.key)
        ? '<span class="ds-req">至少填一类</span>'
        : '';
    const help = section.help ? `<p class="ds-field__help">${esc(section.help)}</p>` : '';
    if (section.type === 'rows') {
      return `<div class="ds-field is-rows" data-field="${esc(section.key)}">
        <span>${esc(section.label)} ${required}</span>
        <div data-rows-field="${esc(section.key)}">${rowsMarkup(section, value)}</div>
        ${help}
      </div>`;
    }
    if (section.type === 'text') {
      return `<label class="ds-field">
        <span>${esc(section.label)} ${required}</span>
        <input type="text" data-key="${esc(section.key)}" value="${esc(value ?? '')}" placeholder="${esc(section.placeholder || '')}" maxlength="1000" autocomplete="off">
        ${help}
      </label>`;
    }
    return `<label class="ds-field ds-field--wide">
      <span>${esc(section.label)} ${required}</span>
      <textarea data-key="${esc(section.key)}" rows="4" placeholder="${esc(section.placeholder || '')}" maxlength="30000">${esc(value ?? '')}</textarea>
      ${help}
    </label>`;
  }

  function renderStage() {
    const stage = currentStage();
    if (!stage) return;
    const values = state.values[stage.key] || {};
    $('#ds-stage-index').textContent = String(stage.index + 1).padStart(2, '0');
    $('#ds-stage-english').textContent = stage.english || stage.key.toUpperCase();
    $('#ds-stage-title').textContent = stage.title;
    $('#ds-stage-summary').textContent = stage.summary || '';
    $('#ds-stage-guide').open = false;
    $('#ds-stage-guide-body').innerHTML = `<h4>阶段目标</h4><p>${esc(stage.objective || '')}</p>${
      stage.instructions?.length
        ? `<h4>执行指令</h4><ol>${stage.instructions.map((line) => `<li>${esc(line)}</li>`).join('')}</ol>`
        : ''
    }`;
    $('#ds-deliverables').innerHTML = (stage.deliverables || []).map((item) => `<li>${esc(item)}</li>`).join('');
    const form = $('#ds-stage-form');
    form.dataset.stage = stage.key;
    form.innerHTML = (stage.sections || []).map((section) => renderSection(section, values[section.key])).join('');
    updateLiveStageState();
    const keys = state.payload.stages.map((item) => item.key);
    const index = keys.indexOf(stage.key);
    $('#ds-prev-stage').disabled = index <= 0;
    const next = $('#ds-next-stage');
    const last = index >= keys.length - 1;
    next.innerHTML = last ? `保存设计 ${CHECK_SVG}` : `保存并继续 ${ARROW_SVG}`;
    $('#ds-prev-stage').innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M9.5 3.2 4.7 8l4.8 4.8" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg> 上一阶段`;
    $('#ds-ai-mode').textContent = '可填写补充要求，也可直接起草。';
  }

  function rerenderRows(key, focusIndex = null) {
    const stage = currentStage();
    const section = stage?.sections.find((item) => item.key === key);
    if (!section) return;
    const wrap = $(`[data-rows-field="${CSS.escape(key)}"]`, $('#ds-stage-form'));
    if (!wrap) return;
    wrap.innerHTML = rowsMarkup(section, state.values[stage.key]?.[key] || []);
    if (focusIndex !== null) {
      const input = $(`input[data-row-index="${focusIndex}"]`, wrap);
      if (input) input.focus({ preventScroll: false });
    }
  }

  // ------------------------------------------------------------------------
  // 脏状态、自动保存与阶段切换
  // ------------------------------------------------------------------------
  function markDirty(schedule = true) {
    state.dirty = true;
    state.revision += 1;
    setSaveState('dirty', '未保存');
    setFootNote('有修改尚未保存，正在自动保存…', 'warn');
    updateLiveStageState();
    if (schedule) scheduleAutosave();
  }

  function scheduleAutosave(delay = 1400) {
    window.clearTimeout(state.saveTimer);
    state.saveTimer = window.setTimeout(() => {
      saveCurrent({ autosave: true });
    }, delay);
  }

  async function saveCurrent(opts = {}) {
    window.clearTimeout(state.saveTimer);
    if (!state.payload) return false;
    if (state.saving && state.savePromise) {
      try {
        await state.savePromise;
      } catch {
        /* 下方按 dirty 状态决定是否重试 */
      }
    }
    if (!state.dirty && !opts.force) return true;
    const projectId = state.payload.project.id;
    const stageKey = state.currentKey;
    const stage = stageByKey(stageKey);
    if (!stage) return false;
    const revisionAtStart = state.revision;
    const snapshot = clone(state.values[stageKey] || {});
    state.saving = true;
    setSaveState('saving', '正在保存…');
    setFootNote('正在保存当前阶段…');
    const request = (async () => {
      try {
        const payload = await api(`/api/skill-projects/${encodeURIComponent(projectId)}/stages/${encodeURIComponent(stageKey)}`, {
          method: 'PUT',
          body: { values: snapshot },
        });
        if (!state.payload || state.payload.project.id !== projectId) return true;
        state.payload = payload;
        if (state.revision === revisionAtStart) {
          state.values = clone(payload.values || {});
          state.dirty = false;
          setSaveState('saved', '已保存');
          setFootNote('已保存。内容会继续实时保存，也可以按 Ctrl / ⌘ + S 立即保存。');
        } else {
          state.dirty = true;
          setSaveState('dirty', '有新的修改未保存');
          setFootNote('部分修改已保存，正在继续保存最新内容…', 'warn');
        }
        renderProgress();
        if (state.currentKey === stageKey) {
          if (state.revision === revisionAtStart) renderStage();
          else updateLiveStageState();
        }
        dispatchProjectChanged();
        refreshProjects().catch(() => {});
        if (!state.dirty) {
          state.projects = state.projects.map((item) =>
            item.id === payload.project.id ? { ...item, ...payload.project, progress: payload.progress } : item
          );
          state.projects.sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')));
        }
        return true;
      } catch (error) {
        state.dirty = true;
        setSaveState('error', '保存失败');
        setFootNote(`保存失败：${error.message || '请检查网络'}。内容仍在页面中，可重试保存。`, 'error');
        if (!opts.autosave) toast(error.message || '保存失败，请重试', 'error');
        return false;
      } finally {
        state.saving = false;
        state.savePromise = null;
      }
    })();
    state.savePromise = request;
    const ok = await request;
    if (ok && state.dirty) scheduleAutosave(700);
    return ok;
  }

  async function selectStage(key, opts = {}) {
    const stage = stageByKey(key);
    if (!stage || key === state.currentKey) return;
    if (state.dirty) {
      const ok = await saveCurrent({ autosave: false });
      if (!ok) {
        toast('当前阶段尚未保存成功，请先重试保存。', 'error');
        return;
      }
    }
    state.currentKey = key;
    sessionStorage.setItem(`swm.design.stage.${state.payload.project.id}`, key);
    sessionStorage.setItem('swm.design.stage', key);
    setFootNote('内容会实时保存，也可以按 Ctrl / ⌘ + S 立即保存。');
    renderSteps();
    renderStage();
    if (opts.focusHeading) {
      $('#ds-stage-title').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }

  async function saveAndContinue() {
    const ok = await saveCurrent({ autosave: false });
    if (!ok) {
      toast('保存未成功，请先处理页面上的提示。', 'error');
      return;
    }
    const keys = state.payload.stages.map((stage) => stage.key);
    const index = keys.indexOf(state.currentKey);
    if (index >= keys.length - 1) {
      toast(state.payload.progress.complete ? '设计已保存，六阶段必填内容已齐备。' : '设计草稿已保存，可继续补充未完成阶段。');
      await openPreview('doc');
    } else {
      await selectStage(keys[index + 1], { focusHeading: true });
    }
  }

  async function goPrevious() {
    const keys = state.payload.stages.map((stage) => stage.key);
    const index = keys.indexOf(state.currentKey);
    if (index > 0) await selectStage(keys[index - 1], { focusHeading: true });
  }

  // ------------------------------------------------------------------------
  // 表单输入事件
  // ------------------------------------------------------------------------
  function onFormInput(event) {
    const target = event.target;
    const stage = currentStage();
    if (!stage || !state.payload) return;
    const values = state.values[stage.key];
    if (!values) return;
    if (target.matches('.ds-rows input[data-col]')) {
      const key = target.closest('.ds-rows')?.dataset.rowsKey;
      const row = key ? values[key]?.[Number(target.dataset.rowIndex)] : null;
      if (!row) return;
      row[target.dataset.col] = target.value;
    } else if (target.dataset.key) {
      values[target.dataset.key] = target.value;
    } else {
      return;
    }
    markDirty(true);
  }

  function onFormClick(event) {
    const button = event.target.closest('[data-row-action]');
    if (!button) return;
    const stage = currentStage();
    if (!stage) return;
    const action = button.dataset.rowAction;
    const key = button.dataset.rowsKey || button.closest('.ds-rows')?.dataset.rowsKey;
    const section = stage.sections.find((item) => item.key === key);
    if (!section || section.type !== 'rows') return;
    const values = state.values[stage.key];
    if (!Array.isArray(values[key])) values[key] = [];
    if (action === 'add') {
      if (values[key].length >= 200) {
        toast('该表格最多 200 行。', 'error');
        return;
      }
      const row = {};
      for (const column of section.columns || []) row[column.key] = '';
      values[key].push(row);
      rerenderRows(key, values[key].length - 1);
      markDirty(true);
    } else if (action === 'remove') {
      const index = Number(button.dataset.rowIndex);
      if (!Number.isInteger(index) || index < 0 || index >= values[key].length) return;
      values[key].splice(index, 1);
      rerenderRows(key);
      markDirty(true);
    }
  }

  // ------------------------------------------------------------------------
  // 新建项目与领域选择
  // ------------------------------------------------------------------------
  function renderDomainCards() {
    const wrap = $('#ds-domain-cards');
    if (!wrap) return;
    if (!state.presets.length) {
      wrap.innerHTML = '<p class="ds-foot-note">暂未载入领域模板，可直接从下方空白领域创建。</p>';
      return;
    }
    const colors = { cyan: '#22d3ee', teal: '#2dd4bf', amber: '#fbbf24', violet: '#a78bfa' };
    wrap.innerHTML = state.presets
      .map(
        (preset) => `<button type="button" class="ds-domain-card" data-preset-id="${esc(preset.id)}" style="--accent:${colors[preset.accent] || colors.cyan}">
          <span class="ds-domain-card__top">
            <span class="ds-domain-card__icon">${ICONS[preset.icon] || ICONS.spark}</span>
            <span class="ds-domain-card__go">${ARROW_SVG}</span>
          </span>
          <h3>${esc(preset.short_name || preset.name)}</h3>
          <p>${esc(preset.tagline || preset.description || '')}</p>
          <small>${esc(preset.industry || '')} · 六阶段示例模板</small>
        </button>`
      )
      .join('');
    $$('.ds-domain-card', wrap).forEach((card) => {
      card.disabled = false;
    });
  }

  async function openNewDialog() {
    if (state.dirty) {
      const ok = await saveCurrent({ autosave: true });
      if (!ok) return;
    }
    renderDomainCards();
    const form = $('#ds-custom-form');
    form.reset();
    const dialog = $('#ds-new-dialog');
    if (!dialog.open) dialog.showModal();
  }

  async function createProject(payload) {
    if (state.creating) return;
    state.creating = true;
    $$('#ds-new-dialog .ds-domain-card, #ds-custom-form button').forEach((button) => {
      button.disabled = true;
    });
    try {
      const detail = await api('/api/skill-projects', { method: 'POST', body: payload });
      $('#ds-new-dialog').close();
      await refreshProjects().catch(() => {});
      await openProject(detail.project.id, { silent: true });
      toast(payload.preset_id ? '已载入领域示例草案，请按真实业务材料逐项校正。' : '已创建空白设计，请从领域阶段开始填写。');
    } catch (error) {
      toast(error.message || '创建失败，请重试', 'error');
    } finally {
      state.creating = false;
      $$('#ds-new-dialog .ds-domain-card, #ds-custom-form button').forEach((button) => {
        button.disabled = false;
      });
    }
  }

  // ------------------------------------------------------------------------
  // 重命名 / 删除 / 导出预览
  // ------------------------------------------------------------------------
  async function renameProject() {
    if (!state.payload) return;
    const current = state.payload.project.name;
    const name = window.prompt('输入新的项目名称（最多 120 个字符）', current);
    if (name === null) return;
    const next = name.trim();
    if (!next || next === current) return;
    try {
      const payload = await api(`/api/skill-projects/${encodeURIComponent(state.payload.project.id)}`, {
        method: 'PATCH',
        body: { name: next },
      });
      state.payload = payload;
      await refreshProjects().catch(() => {});
      renderWorkspace();
      dispatchProjectChanged();
      toast('项目已重命名。');
    } catch (error) {
      toast(error.message || '重命名失败', 'error');
    }
  }

  async function deleteProject() {
    if (!state.payload) return;
    const name = state.payload.project.name;
    if (!window.confirm(`确定删除设计项目「${name}」吗？六个阶段的已保存内容会一并删除，且无法恢复。`)) return;
    window.clearTimeout(state.saveTimer);
    state.dirty = false;
    try {
      const id = state.payload.project.id;
      await api(`/api/skill-projects/${encodeURIComponent(id)}`, { method: 'DELETE' });
      if (sessionStorage.getItem('swm.design.project') === id) sessionStorage.removeItem('swm.design.project');
      state.payload = null;
      state.dirty = false;
      state.currentKey = null;
      await refreshProjects();
      if (state.projects.length) await openProject(state.projects[0].id);
      else {
        showView('empty');
        $('#ds-export-doc').disabled = true;
        $('#ds-export-ttl').disabled = true;
        window.dispatchEvent(new CustomEvent('swm:design-project-changed', { detail: { projectId: null } }));
      }
      toast('项目已删除。');
    } catch (error) {
      toast(error.message || '删除失败', 'error');
    }
  }

  function exportUrls() {
    return state.payload?.exports || null;
  }

  function triggerDownload(url) {
    if (!url) return;
    const link = document.createElement('a');
    link.href = url;
    link.download = '';
    link.rel = 'noopener';
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  function downloadDocument() {
    const urls = exportUrls();
    if (!urls) return;
    triggerDownload(urls.document);
    toast('正在下载设计文档（Markdown）。');
  }

  function downloadOntology() {
    const urls = exportUrls();
    if (!urls) return;
    triggerDownload(urls.ontology);
    toast('正在下载 OWL/TTL 领域模型。');
  }

  async function openPreview(tab = 'doc') {
    if (!state.payload) return;
    if (state.dirty) {
      const ok = await saveCurrent({ autosave: true });
      if (!ok) {
        toast('尚有修改未保存成功，无法生成最新预览。', 'error');
        return;
      }
    }
    const dialog = $('#ds-preview-dialog');
    if (!dialog.open) dialog.showModal();
    await switchPreviewTab(tab);
  }

  async function switchPreviewTab(tab) {
    if (!state.payload) return;
    state.previewTab = tab;
    state.preview = null;
    $('#ds-preview-tab-doc').classList.toggle('is-active', tab === 'doc');
    $('#ds-preview-tab-ttl').classList.toggle('is-active', tab === 'ttl');
    $('#ds-preview-title').textContent = tab === 'ttl' ? 'OWL / TTL 领域模型预览' : '设计文档预览';
    $('#ds-preview-meta').textContent = tab === 'ttl' ? 'OWL 2 Turtle 序列化；与保存的六阶段数据同步生成。' : '由当前已保存数据实时生成；字段未齐时自动标注为草稿。';
    const code = $('#ds-preview-code');
    const loading = $('#ds-preview-loading');
    loading.hidden = false;
    code.hidden = true;
    code.textContent = '';
    $('#ds-preview-filename').textContent = '';
    const urls = exportUrls();
    try {
      const data = await api(tab === 'ttl' ? urls.ontology_preview : urls.document_preview);
      if (state.previewTab !== tab) return;
      state.preview = data;
      code.textContent = tab === 'ttl' ? data.ttl : data.markdown;
      $('#ds-preview-filename').textContent = `${data.filename} · 生成于 ${data.generated_at || ''}`;
      code.hidden = false;
      code.scrollTop = 0;
    } catch (error) {
      if (state.previewTab !== tab) return;
      code.textContent = `预览生成失败：${error.message || '未知错误'}`;
      code.hidden = false;
    } finally {
      if (state.previewTab === tab) loading.hidden = true;
    }
  }

  function downloadPreview() {
    const urls = exportUrls();
    if (!urls) return;
    if (state.previewTab === 'ttl') downloadOntology();
    else downloadDocument();
  }

  // ------------------------------------------------------------------------
  // 智能体起草阶段建议
  // ------------------------------------------------------------------------
  function openDraftDialog() {
    if (!currentStage()) return;
    state.draft = null;
    $('#ds-draft-instruction').value = '';
    $('#ds-draft-note').textContent = '建议尚未写入项目。可补充要求后生成，再决定是否应用到表单。';
    $('#ds-draft-result').hidden = true;
    $('#ds-draft-result').innerHTML = '';
    $('#ds-draft-overwrite-wrap').hidden = true;
    $('#ds-draft-overwrite').checked = false;
    $('#ds-draft-apply').hidden = true;
    const generate = $('#ds-draft-generate');
    generate.hidden = false;
    generate.disabled = false;
    generate.textContent = '生成建议';
    $('#ds-draft-dialog').showModal();
    window.setTimeout(() => $('#ds-draft-instruction').focus(), 80);
  }

  function draftFieldMarkup(section, proposed, current, overwrite) {
    const proposedBlank = isBlankValue(section, proposed);
    const currentBlank = isBlankValue(section, current);
    const same = JSON.stringify(proposed) === JSON.stringify(current);
    let badge = '';
    let skip = false;
    if (proposedBlank && currentBlank) {
      badge = '<em class="is-skip">建议为空</em>';
      skip = true;
    } else if (same) {
      badge = '<em>与现有内容一致</em>';
    } else if (currentBlank) {
      badge = '<em>将填入空白字段</em>';
    } else if (overwrite && !proposedBlank) {
      badge = '<em>将覆盖已有内容</em>';
    } else {
      badge = '<em class="is-skip">保留已有内容 · 未覆盖</em>';
      skip = true;
    }
    let body = '';
    if (!skip) {
      if (section.type === 'rows') {
        body = `<pre>${esc(JSON.stringify(proposed || [], null, 2))}</pre>`;
      } else {
        body = `<p>${esc(proposed || '')}</p>`;
      }
    }
    return `<div class="ds-draft-field"><h4>${esc(section.label)} ${badge}</h4>${body}</div>`;
  }

  function renderDraftPreview() {
    const stage = currentStage();
    const draft = state.draft;
    if (!stage || !draft) return;
    const current = state.values[stage.key] || {};
    const proposed = draft.values || {};
    const overwrite = $('#ds-draft-overwrite').checked;
    const hasOverwriteCandidates = stage.sections.some(
      (section) =>
        !isBlankValue(section, current[section.key]) &&
        JSON.stringify(proposed[section.key]) !== JSON.stringify(current[section.key])
    );
    $('#ds-draft-overwrite-wrap').hidden = !hasOverwriteCandidates;
    $('#ds-draft-result').innerHTML =
      `<p class="ds-draft-note">${esc(draft.note || '已生成建议，请核对后应用。')}</p>` +
      stage.sections.map((section) => draftFieldMarkup(section, proposed[section.key], current[section.key], overwrite)).join('');
    $('#ds-draft-result').hidden = false;
  }

  async function generateDraft() {
    const stage = currentStage();
    if (!stage || !state.payload) return;
    const button = $('#ds-draft-generate');
    const instruction = $('#ds-draft-instruction').value.trim();
    button.disabled = true;
    button.classList.add('is-busy');
    button.textContent = '智能体正在思考…';
    $('#ds-draft-note').textContent = '正在结合当前领域与已填写内容生成建议，通常需要几秒到几十秒。';
    $('#ds-draft-apply').hidden = true;
    try {
      if (state.dirty) {
        const ok = await saveCurrent({ autosave: true });
        if (!ok) throw new Error('当前阶段尚未保存成功，请先重试保存。');
      }
      const data = await api(
        `/api/skill-projects/${encodeURIComponent(state.payload.project.id)}/stages/${encodeURIComponent(stage.key)}/draft`,
        { method: 'POST', body: { instruction } }
      );
      state.draft = data;
      $('#ds-draft-note').textContent = `建议已生成（${data.model || '模型'}）。请核对每一项，再选择是否应用；不会直接写入。`;
      $('#ds-draft-overwrite').checked = false;
      renderDraftPreview();
      $('#ds-draft-apply').hidden = false;
      button.textContent = '重新生成';
    } catch (error) {
      $('#ds-draft-note').textContent = `未能生成建议：${error.message || '请稍后重试'}`;
      toast(error.message || '智能体起草失败', 'error');
      button.textContent = '生成建议';
    } finally {
      button.disabled = false;
      button.classList.remove('is-busy');
    }
  }

  function applyDraft() {
    const stage = currentStage();
    const draft = state.draft;
    if (!stage || !draft) return;
    const overwrite = $('#ds-draft-overwrite').checked;
    const current = state.values[stage.key] || {};
    let applied = 0;
    for (const section of stage.sections) {
      const proposed = draft.values?.[section.key];
      if (isBlankValue(section, proposed)) continue;
      if (isBlankValue(section, current[section.key]) || overwrite) {
        current[section.key] = clone(proposed);
        applied += 1;
      }
    }
    $('#ds-draft-dialog').close();
    state.draft = null;
    if (applied > 0) {
      renderStage();
      markDirty(false);
      setFootNote('已应用智能体建议，尚未保存。请检查表单，然后点击「保存草稿」或「保存并继续」。', 'warn');
      toast(`已应用 ${applied} 项建议，请核对后保存。`);
    } else {
      toast('没有可应用的空白字段或已选择覆盖，表单未改变。');
    }
  }

  // ------------------------------------------------------------------------
  // 事件绑定
  // ------------------------------------------------------------------------
  function bindEvents() {
    $('#ds-retry')?.addEventListener('click', () => {
      state.booted = false;
      boot();
    });
    $('#ds-new-project')?.addEventListener('click', openNewDialog);
    $('#ds-empty-new')?.addEventListener('click', openNewDialog);
    $('#ds-domain-cards')?.addEventListener('click', (event) => {
      const card = event.target.closest('[data-preset-id]');
      if (card) createProject({ preset_id: card.dataset.presetId });
    });
    $('#ds-custom-form')?.addEventListener('submit', (event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      createProject({ name: String(data.get('name') || '').trim(), domain: String(data.get('domain') || '').trim() });
    });
    $$('.ds-dialog').forEach((dialog) => {
      dialog.addEventListener('click', (event) => {
        if (event.target === dialog) dialog.close();
      });
      $$('[data-ds-close]', dialog).forEach((button) => {
        button.addEventListener('click', () => dialog.close());
      });
    });

    $('#ds-project-select')?.addEventListener('change', async (event) => {
      const select = event.target;
      const target = select.value;
      const ok = await openProject(target, { silent: true });
      if (!ok) select.value = state.payload?.project.id || '';
    });
    $('#ds-rename')?.addEventListener('click', renameProject);
    $('#ds-delete-project')?.addEventListener('click', deleteProject);
    $('#ds-export-doc')?.addEventListener('click', downloadDocument);
    $('#ds-export-ttl')?.addEventListener('click', downloadOntology);
    $('#ds-preview-doc')?.addEventListener('click', () => openPreview('doc'));
    $('#ds-preview-ttl')?.addEventListener('click', () => openPreview('ttl'));
    $('#ds-preview-tab-doc')?.addEventListener('click', () => switchPreviewTab('doc'));
    $('#ds-preview-tab-ttl')?.addEventListener('click', () => switchPreviewTab('ttl'));
    $('#ds-preview-download')?.addEventListener('click', downloadPreview);

    $('#ds-steps')?.addEventListener('click', (event) => {
      const button = event.target.closest('[data-stage-key]');
      if (button) selectStage(button.dataset.stageKey);
    });
    $('#ds-prev-stage')?.addEventListener('click', goPrevious);
    $('#ds-save-stage')?.addEventListener('click', async () => {
      const button = $('#ds-save-stage');
      button.disabled = true;
      try {
        const ok = await saveCurrent({ autosave: false, force: true });
        if (ok) toast('草稿已保存。');
      } finally {
        button.disabled = false;
      }
    });
    $('#ds-next-stage')?.addEventListener('click', saveAndContinue);
    $('#ds-stage-form')?.addEventListener('input', onFormInput);
    $('#ds-stage-form')?.addEventListener('click', onFormClick);

    $('#ds-ai-draft')?.addEventListener('click', openDraftDialog);
    $('#ds-draft-generate')?.addEventListener('click', generateDraft);
    $('#ds-draft-apply')?.addEventListener('click', applyDraft);
    $('#ds-draft-overwrite')?.addEventListener('change', renderDraftPreview);

    document.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        if ($('#ds-preview-dialog').open || $('#ds-new-dialog').open || $('#ds-draft-dialog').open) return;
        if (!state.payload) return;
        event.preventDefault();
        saveCurrent({ autosave: false, force: true }).then((ok) => {
          if (ok) toast('已保存。');
        });
      }
    });
    window.addEventListener('beforeunload', (event) => {
      if (!state.dirty || state.saving) return;
      event.preventDefault();
      event.returnValue = '';
    });
  }

  function init() {
    if (!$('#ds-stage-form')) return;
    bindEvents();
    boot();
  }

  window.SWMDesignStudio = {
    get projectId() {
      return state.payload?.project.id || null;
    },
    get stageKey() {
      return state.currentKey;
    },
    reload: async () => {
      if (state.payload) await openProject(state.payload.project.id, { silent: true });
    },
    save: async () => saveCurrent({ autosave: false, force: true }),
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
