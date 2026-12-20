/* ==========================================================================
   技能管理 · Skill Library 控制器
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

  const ACCENTS = { cyan: '#22d3ee', teal: '#2dd4bf', violet: '#a78bfa', amber: '#fbbf24', blue: '#60a5fa', green: '#34d399' };
  const ICONS = {
    spark: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5c.6 5.2 3.1 7.7 8.3 8.3-5.2.6-7.7 3.1-8.3 8.3-.6-5.2-3.1-7.7-8.3-8.3 5.2-.6 7.7-3.1 8.3-8.3Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>',
    compass: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.6" fill="none" stroke="currentColor" stroke-width="1.45"/><path d="m15.4 8.6-2 4.8-4.8 2 2-4.8 4.8-2Z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>',
    cube: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 2.8 8 4.4v9.6l-8 4.4-8-4.4V7.2l8-4.4Zm0 9.2 8-4.4M12 12v9.2M4 7.2l8 4.8" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round"/></svg>',
    flow: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="6" height="5" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.4"/><rect x="15" y="15" width="6" height="5" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M9 6.5h4.2a3 3 0 0 1 3 3v5.5M5 9v4.5a3 3 0 0 0 3 3h7" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>',
    book: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4.5h6.2A3 3 0 0 1 12 6a3 3 0 0 1 1.8-1.5H20v13h-6.2A3 3 0 0 0 12 19a3 3 0 0 0-1.8-1.5H4v-13ZM12 6v13" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round"/></svg>',
    shield: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 19 5.8v5.4c0 4.2-2.8 7.3-7 8.8-4.2-1.5-7-4.6-7-8.8V5.8L12 3Z" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round"/><path d="m8.8 11.7 2.2 2.1 4.2-4.5" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };
  const ACT = {
    edit: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m10.9 2.3 2.8 2.8-7.6 7.6-3.4.6.6-3.4 7.6-7.6ZM9.6 3.7l2.8 2.8" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    copy: '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5.4" y="5.4" width="7.6" height="7.6" rx="1.6" fill="none" stroke="currentColor" stroke-width="1.25"/><path d="M10.4 5.2V4.3a1.3 1.3 0 0 0-1.3-1.3H4.3A1.3 1.3 0 0 0 3 4.3v4.8a1.3 1.3 0 0 0 1.3 1.3h.9" fill="none" stroke="currentColor" stroke-width="1.25"/></svg>',
    download: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v7.4M5.2 6.8 8 9.6l2.8-2.8M2.8 10.4v2.7h10.4v-2.7" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    trash: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.8 4.4h10.4M6 4.3V2.8h4v1.5m-5.6 0 .6 8.9h5.8l.6-8.9M6.7 6.8v3.8m2.6-3.8v3.8" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    power: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v5.3M4.4 4.2a5 5 0 1 0 7.2 0" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round"/></svg>',
    source: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 2.7h7L12.8 5.5v7.8H3V2.7Zm6.8.4v2.7h2.7M5.2 8.2h5.6M5.2 10.5h4" fill="none" stroke="currentColor" stroke-width="1.15" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    chevron: '<svg class="sk-stage__chevron" viewBox="0 0 12 12" aria-hidden="true"><path d="m2.5 4.2 3.5 3.6 3.5-3.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };
  const TYPE_LABELS = { text: '单行文本', textarea: '多行文本', rows: '表格' };

  const DEFAULT_STAGE = {
    key: 'start',
    title: '开始',
    english: 'START',
    summary: '定义这个 Skill 的输入与产出。',
    objective: '把任务背景、输入材料和期望产出写清楚。',
    instructions: ['可直接编辑本阶段字段定义，保存后即可在本阶段记录内容。'],
    deliverables: ['任务说明'],
    sections: [
      {
        key: 'brief',
        label: '任务说明',
        type: 'textarea',
        required: true,
        placeholder: '描述要完成的任务、输入依据与期望结果。',
        help: '这是新建 Skill 的示例字段，可在“流程定义”中修改。',
      },
    ],
  };

  const state = {
    skills: [],
    detail: null,
    selectedId: null,
    filter: '',
    booted: false,
    detailRequest: 0,
    toastTimer: 0,
    saving: false,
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
      if (Array.isArray(detail)) detail = detail.map((item) => item.msg || '请求内容不合法').join('；');
      else if (detail && typeof detail === 'object') detail = detail.message || JSON.stringify(detail);
      throw new Error(detail || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  function toast(message, kind = 'ok') {
    const node = $('#sk-toast');
    if (!node) return;
    window.clearTimeout(state.toastTimer);
    node.textContent = message;
    node.dataset.kind = kind;
    node.classList.add('is-visible');
    state.toastTimer = window.setTimeout(() => node.classList.remove('is-visible'), kind === 'error' ? 4500 : 2800);
  }

  function accentOf(skill) {
    return ACCENTS[skill?.accent] || ACCENTS.cyan;
  }

  function iconOf(skill) {
    return ICONS[skill?.icon] || ICONS.spark;
  }

  function showError(error) {
    $('#sk-loading').hidden = true;
    $('#sk-layout').hidden = true;
    $('#sk-error').hidden = false;
    $('#sk-error-text').textContent = error?.message || '未知错误';
  }

  async function loadSkills(preferredId = null) {
    if (!state.booted) {
      state.booted = true;
      $('#sk-loading').hidden = false;
      $('#sk-error').hidden = true;
    }
    try {
      const data = await api('/api/skills');
      state.skills = data.items || [];
      $('#sk-total').textContent = String(state.skills.length);
      $('#sk-enabled').textContent = String(state.skills.filter((item) => item.enabled).length);
      $('#sk-loading').hidden = true;
      $('#sk-error').hidden = true;
      $('#sk-layout').hidden = false;
      const stored = sessionStorage.getItem('swm.skills.selected');
      const wanted = preferredId || state.selectedId || stored;
      const selected = state.skills.find((item) => item.id === wanted) || state.skills[0] || null;
      renderList();
      if (selected) await selectSkill(selected.id, { silent: true });
      else renderEmptyDetail();
    } catch (error) {
      showError(error);
    }
  }

  function renderList() {
    const keyword = state.filter.trim().toLowerCase();
    const items = state.skills.filter((item) => {
      if (!keyword) return true;
      return `${item.name} ${item.code} ${item.description}`.toLowerCase().includes(keyword);
    });
    $('#sk-list-count').textContent = String(items.length);
    const list = $('#sk-list');
    if (!items.length) {
      list.innerHTML = `<div class="sk-list-empty">${state.skills.length ? '没有匹配的 Skill，换个关键词试试。' : '还没有 Skill，点击右上角新建一个。'}</div>`;
      return;
    }
    list.innerHTML = items
      .map(
        (item) => `<button type="button" class="sk-item${item.id === state.selectedId ? ' is-active' : ''}${item.enabled ? '' : ' is-disabled'}" data-skill-id="${esc(item.id)}" style="--item-accent:${accentOf(item)}" aria-current="${item.id === state.selectedId ? 'true' : 'false'}">
          <span class="sk-item__icon">${iconOf(item)}</span>
          <span class="sk-item__copy">
            <span class="sk-item__name"><span>${esc(item.name)}</span><i class="sk-dot${item.enabled ? '' : ' is-off'}" title="${item.enabled ? '已启用' : '已停用'}"></i></span>
            <span class="sk-item__desc">${esc(item.description || '暂无描述')}</span>
            <span class="sk-item__meta"><span>v${esc(item.version)}</span><span>·</span><span>${item.stage_count} 个阶段</span><span class="sk-mini-tag${item.is_builtin ? ' sk-mini-tag--builtin' : ''}">${item.is_builtin ? '内置' : '自定义'}</span>${item.enabled ? '' : '<span class="sk-mini-tag">已停用</span>'}</span>
          </span>
        </button>`
      )
      .join('');
  }

  function renderEmptyDetail() {
    state.detail = null;
    $('#sk-detail').innerHTML = '<div class="sk-detail-empty">还没有可查看的 Skill。点击「新建 Skill」开始定义第一个可复用流程。</div>';
  }

  async function selectSkill(skillId, opts = {}) {
    state.selectedId = skillId;
    sessionStorage.setItem('swm.skills.selected', skillId);
    renderList();
    const requestId = ++state.detailRequest;
    if (!opts.silent) {
      const known = state.detail?.id === skillId;
      if (!known) $('#sk-detail').innerHTML = '<div class="sk-detail-empty"><span class="sk-spinner" aria-hidden="true"></span>&nbsp; 正在读取 Skill 详情…</div>';
    }
    try {
      const detail = await api(`/api/skills/${encodeURIComponent(skillId)}`);
      if (state.selectedId !== skillId || requestId !== state.detailRequest) return;
      state.detail = detail;
      renderDetail(detail);
    } catch (error) {
      if (state.selectedId === skillId && requestId === state.detailRequest) {
        $('#sk-detail').innerHTML = `<div class="sk-detail-empty">读取详情失败：${esc(error.message || '未知错误')}</div>`;
      }
    }
  }

  function stageMarkup(stage, index) {
    const sections = stage.sections || [];
    const fields = sections
      .map((section) => {
        const columns = section.type === 'rows' ? ` · ${(section.columns || []).map((col) => col.label).join(' / ')}` : '';
        return `<div class="sk-fieldchip">
          <div><strong>${esc(section.label)}</strong><small>${esc(TYPE_LABELS[section.type] || section.type)}${esc(columns)}</small></div>
          <em class="${section.required ? '' : 'is-optional'}">${section.required ? '必填' : '选填'}</em>
        </div>`;
      })
      .join('');
    const instructions = stage.instructions?.length
      ? `<div class="sk-stage__block"><h4>执行指令</h4><ol>${stage.instructions.map((line) => `<li>${esc(line)}</li>`).join('')}</ol></div>`
      : '';
    const deliverables = stage.deliverables?.length
      ? `<div class="sk-stage__block"><h4>阶段交付物</h4><ul class="sk-stage__chips">${stage.deliverables.map((item) => `<li>${esc(item)}</li>`).join('')}</ul></div>`
      : '';
    return `<details class="sk-stage">
      <summary>
        <span class="sk-stage__no">${String(index + 1).padStart(2, '0')}</span>
        <span class="sk-stage__summary">
          <span class="sk-stage__title">${esc(stage.title)} <em>${esc(stage.english || '')}</em></span>
          <span class="sk-stage__brief">${esc(stage.summary || stage.objective || '')}</span>
        </span>
        <span class="sk-stage__meta"><span>${sections.length} 个字段</span>${deliverables ? `<span>${stage.deliverables.length} 项交付</span>` : ''}</span>
        ${ACT.chevron}
      </summary>
      <div class="sk-stage__body">
        ${stage.objective ? `<div class="sk-stage__block"><h4>阶段目标</h4><p>${esc(stage.objective)}</p></div>` : ''}
        ${instructions}
        ${deliverables}
        <div class="sk-stage__block"><h4>字段契约</h4><div class="sk-fields">${fields}</div></div>
      </div>
    </details>`;
  }

  function renderDetail(skill) {
    const accent = accentOf(skill);
    const stages = skill.definition?.stages || [];
    const tags = (skill.tags || []).map((tag) => `<span>${esc(tag)}</span>`).join('');
    const canDelete = !skill.is_builtin;
    const blockedByUsage = Number(skill.usage_count || 0) > 0;
    const actions = [
      skill.is_builtin
        ? ''
        : `<button type="button" class="sk-action${skill.enabled ? ' sk-action--enabled' : ''}" data-action="toggle" title="${skill.enabled ? '停用后不能用于新项目' : '启用后可用于新项目'}">${ACT.power}${skill.enabled ? '停用' : '启用'}</button>`,
      `<button type="button" class="sk-action" data-action="edit">${ACT.edit}编辑</button>`,
      `<button type="button" class="sk-action" data-action="duplicate">${ACT.copy}复制</button>`,
      `<button type="button" class="sk-action" data-action="export">${ACT.download}导出定义</button>`,
      canDelete
        ? `<button type="button" class="sk-action sk-action--danger" data-action="delete"${blockedByUsage ? ` disabled title="已有 ${skill.usage_count} 个项目在使用，先删除相关项目"` : ''}>${ACT.trash}删除</button>`
        : '',
    ].join('');
    $('#sk-detail').innerHTML = `
      <div class="sk-hero" style="--sk-accent:${accent}">
        <div class="sk-hero__top">
          <span class="sk-hero__icon">${iconOf(skill)}</span>
          <div class="sk-hero__copy">
            <div class="sk-hero__badges">
              <span class="sk-badge${skill.is_builtin ? ' sk-badge--builtin' : ''}">${skill.is_builtin ? '内置 Skill' : '自定义 Skill'}</span>
              <span class="sk-badge ${skill.enabled ? 'sk-badge--enabled' : 'sk-badge--disabled'}">${skill.enabled ? '已启用' : '已停用'}</span>
              <span class="sk-badge">v${esc(skill.version)}</span>
            </div>
            <h2>${esc(skill.name)}</h2>
            <p class="sk-hero__code">${esc(skill.code)}</p>
          </div>
        </div>
        <p class="sk-hero__desc">${esc(skill.description || '暂无描述')}</p>
        ${skill.source ? `<p class="sk-hero__source">${ACT.source}<span>方法来源：${esc(skill.source)}</span></p>` : ''}
        ${tags ? `<div class="sk-hero__tags">${tags}</div>` : ''}
        <div class="sk-hero__foot">
          <div class="sk-hero__stats">
            <span><strong>${skill.stage_count}</strong> 个阶段</span>
            <span><strong>${skill.section_count}</strong> 个字段</span>
            <span><strong>${Number(skill.usage_count || 0)}</strong> 个项目在用</span>
          </div>
          <div class="sk-actions">${actions}</div>
        </div>
      </div>
      <div class="sk-stages">
        <div class="sk-stages__head">
          <div><p class="sk-kicker">WORKFLOW &amp; CONTRACT</p><h3>阶段、指令与字段契约</h3></div>
          <p>展开任一阶段查看它的做法与产出</p>
        </div>
        <div class="sk-stage-list">${stages.length ? stages.map(stageMarkup).join('') : '<div class="sk-list-empty">这个 Skill 还没有阶段定义，点击「编辑」补充。</div>'}</div>
      </div>`;
  }

  // ------------------------------------------------------------------------
  // 新建 / 编辑
  // ------------------------------------------------------------------------
  function setJsonStatus(text, kind = '') {
    const node = $('#sk-json-status');
    node.textContent = text;
    node.classList.toggle('is-error', kind === 'error');
    node.classList.toggle('is-ok', kind === 'ok');
    $('#sk-stages-json').classList.toggle('is-invalid', kind === 'error');
  }

  function showFormError(message) {
    const node = $('#sk-form-error');
    node.textContent = message || '';
    node.hidden = !message;
  }

  function openEditor(skill = null) {
    showFormError('');
    const editing = Boolean(skill);
    $('#sk-id').value = skill?.id || '';
    $('#sk-name').value = skill?.name || '';
    $('#sk-code').value = skill?.code || '';
    $('#sk-code').disabled = Boolean(skill?.is_builtin);
    $('#sk-version').value = skill?.version || '1.0.0';
    $('#sk-description').value = skill?.description || '';
    $('#sk-enabled').checked = editing ? Boolean(skill.enabled) : true;
    $('#sk-enabled').disabled = Boolean(skill?.is_builtin);
    const stages = editing ? clone(skill.definition?.stages || []) : [clone(DEFAULT_STAGE)];
    $('#sk-stages-json').value = JSON.stringify(stages, null, 2);
    $('#sk-dialog-kicker').textContent = editing ? (skill.is_builtin ? 'BUILT-IN SKILL · EDIT DEFINITION' : 'CUSTOM SKILL · EDIT') : 'NEW SKILL';
    $('#sk-dialog-title').textContent = editing ? `编辑「${skill.name}」` : '新建 Skill';
    $('#sk-dialog-sub').textContent = editing
      ? '修改会立即影响后续打开的技能详情；已有项目保留已保存的阶段内容。'
      : '定义基本信息、阶段指令与字段契约，保存后即可在技能列表中查看。';
    setJsonStatus(`已载入 ${stages.length} 个阶段定义。`, 'ok');
    const save = $('#sk-save');
    save.disabled = false;
    save.textContent = '保存 Skill';
    $('#sk-editor-dialog').showModal();
    window.setTimeout(() => $('#sk-name').focus(), 80);
  }

  function formatJson() {
    const input = $('#sk-stages-json');
    try {
      const parsed = JSON.parse(input.value);
      if (!Array.isArray(parsed)) throw new Error('顶层必须是阶段数组');
      input.value = JSON.stringify(parsed, null, 2);
      setJsonStatus(`JSON 格式正确，共 ${parsed.length} 个阶段。`, 'ok');
    } catch (error) {
      setJsonStatus(`JSON 格式有误：${error.message}`, 'error');
    }
  }

  async function submitEditor(event) {
    event.preventDefault();
    if (state.saving) return;
    showFormError('');
    const id = $('#sk-id').value;
    const editing = Boolean(id);
    const current = state.skills.find((item) => item.id === id);
    const name = $('#sk-name').value.trim();
    const code = $('#sk-code').value.trim();
    const version = $('#sk-version').value.trim() || '1.0.0';
    const description = $('#sk-description').value.trim();
    const enabled = $('#sk-enabled').checked;
    if (!name) {
      showFormError('请填写 Skill 名称。');
      $('#sk-name').focus();
      return;
    }
    if (editing && !current?.is_builtin && !/^[a-z][a-z0-9-]{1,47}$/.test(code)) {
      showFormError('标识仅允许小写字母、数字和连字符，长度 2–48，且以字母开头。');
      $('#sk-code').focus();
      return;
    }
    let stages;
    try {
      stages = JSON.parse($('#sk-stages-json').value);
      if (!Array.isArray(stages)) throw new Error('顶层必须是阶段数组');
    } catch (error) {
      setJsonStatus(`JSON 格式有误：${error.message}`, 'error');
      showFormError(`流程定义不是合法 JSON：${error.message}`);
      $('#sk-stages-json').focus();
      return;
    }
    const payload = { name, version, description, stages };
    if (!editing) {
      payload.enabled = enabled;
      if (code) payload.code = code;
    } else if (!current?.is_builtin) {
      payload.code = code;
      payload.enabled = enabled;
    }
    state.saving = true;
    const save = $('#sk-save');
    save.disabled = true;
    save.textContent = '正在保存…';
    try {
      const saved = await api(editing ? `/api/skills/${encodeURIComponent(id)}` : '/api/skills', {
        method: editing ? 'PUT' : 'POST',
        body: payload,
      });
      $('#sk-editor-dialog').close();
      state.detail = null;
      toast(editing ? 'Skill 已更新。' : 'Skill 已创建，可在列表中选择使用。');
      await loadSkills(saved.id);
    } catch (error) {
      setJsonStatus('保存失败，请按错误提示修正后重试。', 'error');
      showFormError(error.message || '保存失败，请稍后重试。');
    } finally {
      state.saving = false;
      save.disabled = false;
      save.textContent = '保存 Skill';
    }
  }

  async function handleAction(action) {
    const skill = state.detail;
    if (!skill) return;
    const id = encodeURIComponent(skill.id);
    if (action === 'edit') {
      openEditor(skill);
    } else if (action === 'duplicate') {
      try {
        const copy = await api(`/api/skills/${id}/duplicate`, { method: 'POST' });
        state.detail = null;
        toast(`已复制为「${copy.name}」，可以自由编辑。`);
        await loadSkills(copy.id);
      } catch (error) {
        toast(error.message || '复制失败', 'error');
      }
    } else if (action === 'export') {
      const link = document.createElement('a');
      link.href = `/api/skills/${id}/export`;
      link.download = '';
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast('正在导出 Skill 定义 JSON。');
    } else if (action === 'toggle') {
      try {
        const updated = await api(`/api/skills/${id}`, { method: 'PATCH', body: { enabled: !skill.enabled } });
        state.detail = null;
        toast(updated.enabled ? 'Skill 已启用。' : 'Skill 已停用，不可用于新项目。');
        await loadSkills(updated.id);
      } catch (error) {
        toast(error.message || '操作失败', 'error');
      }
    } else if (action === 'delete') {
      if (!window.confirm(`确定删除自定义 Skill「${skill.name}」吗？此操作无法恢复。`)) return;
      try {
        await api(`/api/skills/${id}`, { method: 'DELETE' });
        state.detail = null;
        state.selectedId = null;
        sessionStorage.removeItem('swm.skills.selected');
        toast('Skill 已删除。');
        await loadSkills();
      } catch (error) {
        toast(error.message || '删除失败', 'error');
      }
    }
  }

  function bindEvents() {
    $('#sk-retry')?.addEventListener('click', () => {
      state.booted = false;
      loadSkills();
    });
    $('#sk-new')?.addEventListener('click', () => openEditor(null));
    $('#sk-search')?.addEventListener('input', (event) => {
      state.filter = event.target.value || '';
      renderList();
    });
    $('#sk-list')?.addEventListener('click', (event) => {
      const item = event.target.closest('[data-skill-id]');
      if (item) selectSkill(item.dataset.skillId);
    });
    $('#sk-detail')?.addEventListener('click', (event) => {
      const button = event.target.closest('[data-action]');
      if (button && !button.disabled) handleAction(button.dataset.action);
    });
    $('#sk-form')?.addEventListener('submit', submitEditor);
    $('#sk-editor-dialog')?.addEventListener('click', (event) => {
      if (event.target === event.currentTarget) event.currentTarget.close();
    });
    $('#sk-dialog-close')?.addEventListener('click', () => $('#sk-editor-dialog').close());
    $('#sk-cancel')?.addEventListener('click', () => $('#sk-editor-dialog').close());
    $('#sk-format-json')?.addEventListener('click', formatJson);
    $('#sk-stages-json')?.addEventListener('input', () => {
      setJsonStatus('流程定义已修改，保存时将由服务端校验。', '');
    });
    $('#sk-editor-dialog')?.addEventListener('close', () => {
      showFormError('');
    });
  }

  function init() {
    if (!$('#sk-list')) return;
    bindEvents();
    loadSkills();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
