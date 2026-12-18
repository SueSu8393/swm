/* ==========================================================================
   m03.js — 逻辑化存储工作台
   - 两环节四步骤状态机（本地持久化）
   - 大模型配置弹窗（OpenAI 兼容）
   - 映射关系表 / 技术要求渲染、JSON 复制与 CSV 导出
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m03.workbench.v1';
  const STAGE_NAMES = ['info_classify', 'data_map', 'storage_select', 'requirements'];
  const STAGE_LABELS = ['信息分类', '数据分类与映射', '存储技术选型', '最低参数与可行性'];
  const DIMENSIONS = ['运维成本', '稳定性', '性能', '安全'];
  const DIM_DOTS = { 运维成本: 'dot--cyan', 稳定性: 'dot--teal', 性能: 'dot--green', 安全: 'dot--gold' };
  const REL_CLASS = { '1:1': 'm03-rel--one', '1:N': 'm03-rel--n', 'N:N': 'm03-rel--nn' };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const state = {
    stage: 1,
    results: {},
    errors: {},
    forms: {},
    config: null,
    busyStage: 0,
  };

  let saveTimer = 0;
  let toastTimer = 0;

  /* ----------------------------------------------------------------------
     工具
     ---------------------------------------------------------------------- */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function debounceSave() {
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(() => {
      try {
        window.localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({ stage: state.stage, results: state.results, forms: state.forms })
        );
      } catch (error) {
        /* 本地存储不可用时忽略 */
      }
    }, 220);
  }

  function loadSaved() {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const data = JSON.parse(raw);
      return data && typeof data === 'object' ? data : null;
    } catch (error) {
      return null;
    }
  }

  function toast(message, isError = false) {
    const node = $('#m03-toast');
    if (!node) return;
    node.textContent = message;
    node.classList.toggle('is-error', Boolean(isError));
    node.classList.add('is-show');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => node.classList.remove('is-show'), 3400);
  }

  async function fetchJson(url, options) {
    const response = await fetch(url, options);
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const detail = data && data.detail ? data.detail : `请求失败（HTTP ${response.status}）`;
      throw new Error(detail);
    }
    return data;
  }

  function downloadBlob(filename, blob) {
    const url = URL.createObjectURL(blob);
    const link = el('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1200);
  }

  function csvCell(value) {
    const text = value === undefined || value === null ? '' : String(value);
    return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  }

  function exportCsv(name, headers, rows) {
    const lines = [headers.map(csvCell).join(',')];
    rows.forEach((row) => lines.push(headers.map((key) => csvCell(row[key])).join(',')));
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`;
    downloadBlob(
      `m03-${name}-${stamp}.csv`,
      new Blob([`\ufeff${lines.join('\r\n')}`], { type: 'text/csv;charset=utf-8' })
    );
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(
        () => toast('已复制 JSON'),
        () => fallbackCopy(text)
      );
    }
    return fallbackCopy(text);
  }

  function fallbackCopy(text) {
    const area = el('textarea');
    area.value = text;
    area.setAttribute('readonly', 'readonly');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand('copy');
      toast('已复制 JSON');
    } catch (error) {
      toast('复制失败，请手动选择', true);
    }
    area.remove();
  }

  function buildTable(headers, rows, buildRow, extraClass) {
    const wrap = el('div', 'm03-table-wrap');
    const table = el('table', extraClass ? `m03-table ${extraClass}` : 'm03-table');
    const thead = el('thead');
    const headRow = el('tr');
    headers.forEach((header) => headRow.appendChild(el('th', '', header)));
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el('tbody');
    if (!rows.length) {
      const row = el('tr');
      const cell = el('td', '', '暂无数据');
      cell.colSpan = headers.length;
      cell.style.textAlign = 'center';
      row.appendChild(cell);
      tbody.appendChild(row);
    } else {
      rows.forEach((row, index) => tbody.appendChild(buildRow(row, index)));
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    return wrap;
  }

  function relBadge(relation) {
    const key = String(relation || '1:1');
    return el('span', `m03-rel ${REL_CLASS[key] || 'm03-rel--one'}`, key);
  }

  function gradeBadge(grade) {
    const key = String(grade || '一般');
    const cls = key === '核心' ? 'm03-grade--core' : key === '重要' ? 'm03-grade--key' : 'm03-grade--normal';
    return el('span', `m03-grade ${cls}`, key);
  }

  function note(text) {
    return el('p', 'm03-res__note', text);
  }

  function statChips(items) {
    const list = el('ul', 'm03-keywords');
    items.forEach((item) => list.appendChild(el('li', '', item)));
    return list;
  }

  /* ----------------------------------------------------------------------
     表单状态
     ---------------------------------------------------------------------- */
  function initForms(saved) {
    const savedForms = (saved && saved.forms) || {};
    $$('[data-input]').forEach((input) => {
      const key = input.dataset.input;
      const value = Object.prototype.hasOwnProperty.call(savedForms, key)
        ? savedForms[key]
        : input.value;
      state.forms[key] = value;
      input.value = value;
    });
  }

  function bindForms() {
    $$('[data-input]').forEach((input) => {
      const key = input.dataset.input;
      const update = () => {
        state.forms[key] = input.value;
        debounceSave();
      };
      input.addEventListener('input', update);
      input.addEventListener('change', update);
    });
  }

  function setFormValue(key, value) {
    state.forms[key] = value;
    const input = $(`[data-input="${key}"]`);
    if (input) input.value = value;
  }

  function buildPayload(stage) {
    const forms = state.forms;
    const base = { domain: forms.domain, task: forms.task, scenario: forms.scenario };
    const info = state.results[1] && state.results[1].data;
    const map = state.results[2] && state.results[2].data;
    const storage = state.results[3] && state.results[3].data;

    if (stage === 1) {
      return {
        ...base,
        channels: forms.channels,
        granularity: forms.granularity,
      };
    }
    if (stage === 2) {
      return {
        ...base,
        categories: (info && info.categories) || [],
        data_hints: forms.data_hints,
        carrier_hints: forms.carrier_hints,
        relation_focus: forms.relation_focus,
      };
    }
    if (stage === 3) {
      return {
        ...base,
        formats: (map && map.formats) || [],
        mappings: (map && map.mappings) || [],
        volume: forms.volume,
        write_rate: forms.write_rate,
        query_mode: forms.query_mode,
        deploy: forms.deploy,
      };
    }
    return {
      ...base,
      technology: (storage && storage.recommended && storage.recommended.tech) || '',
      category: (storage && storage.recommended && storage.recommended.category) || '',
      recommended: (storage && storage.recommended) || {},
      candidates: (storage && storage.candidates) || [],
      volume: forms.volume,
      write_rate: forms.write_rate,
      budget: forms.budget,
      stability: forms.stability,
      security: forms.security,
      retention: forms.retention,
    };
  }

  /* ----------------------------------------------------------------------
     导航 / 状态
     ---------------------------------------------------------------------- */
  function setStage(stage) {
    state.stage = Math.min(4, Math.max(1, Number(stage) || 1));
    debounceSave();
    renderAll();
  }

  function renderAll() {
    renderModelStatus();
    renderStepper();
    renderForms();
    renderResult();
    renderSidebar();
  }

  function renderStepper() {
    $$('[data-step-to]').forEach((button) => {
      const stage = Number(button.dataset.stepTo);
      const done = Boolean(state.results[stage]);
      button.classList.toggle('is-active', stage === state.stage);
      button.classList.toggle('is-done', done && stage !== state.stage);
      if (stage === state.stage) {
        button.setAttribute('aria-current', 'step');
      } else {
        button.removeAttribute('aria-current');
      }
      const stateNode = $(`[data-step-state="${stage}"]`);
      if (stateNode) {
        stateNode.textContent =
          state.busyStage === stage
            ? '生成中'
            : done
              ? '已生成'
              : state.errors[stage]
                ? '失败'
                : '待生成';
      }
    });
  }

  function renderForms() {
    $$('[data-form-step]').forEach((panel) => {
      panel.hidden = Number(panel.dataset.formStep) !== state.stage;
    });
  }

  function renderSidebar() {
    let done = 0;
    for (let stage = 1; stage <= 4; stage += 1) {
      const item = $(`[data-side-step="${stage}"]`);
      const value = $(`[data-side-value="${stage}"]`);
      const ok = Boolean(state.results[stage]);
      if (ok) done += 1;
      if (item) {
        item.classList.toggle('is-done', ok);
        item.classList.toggle('is-current', stage === state.stage);
      }
      if (value) value.textContent = ok ? '已生成' : state.errors[stage] ? '失败' : '未生成';
    }

    const badge = $('[data-side-badge]');
    if (badge) badge.textContent = done === 4 ? '已完成' : done > 0 ? `进行中 ${done}/4` : '待开始';

    const count = $('[data-side-mappings]');
    if (count) {
      const result = state.results[2];
      const mappings = result && result.data && result.data.mappings;
      count.textContent = String(Array.isArray(mappings) ? mappings.length : 0);
    }
  }

  function renderModelStatus() {
    const config = state.config;
    const names = $$('[data-llm-name]');
    const details = $$('[data-llm-detail]');
    const dots = $$('[data-llm-dot]');

    let name = '未配置大模型';
    let detail = '自动使用内置样例数据';
    let online = false;

    if (config && config.configured) {
      name = `${config.label || config.provider} · ${config.model}`;
      detail = config.has_key ? `Key ${config.key_hint}` : '本地服务 · 无需 Key';
      online = true;
    }

    names.forEach((node) => {
      node.textContent = name;
    });
    details.forEach((node) => {
      node.textContent = detail;
    });
    dots.forEach((node) => node.classList.toggle('is-online', online));
  }

  /* ----------------------------------------------------------------------
     结果区
     ---------------------------------------------------------------------- */
  function resultTitle(stage) {
    const result = state.results[stage];
    const data = result && result.data;
    if (stage === 1) return (data && data.task) || '信息分类';
    if (stage === 2) return '信息数据交错映射关系表';
    if (stage === 3) return '存储技术选型建议';
    return '数据存储技术要求与可行性';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const head = el('div', 'm03-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));
    head.appendChild(copy);

    const meta = el('div', 'm03-res__meta');
    if (result) {
      const badge = el('span', 'm03-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m03-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm03-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm03-res__tools');

    const copyButton = el('button', 'm03-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 2) {
      const button = el('button', 'm03-res__tool', '导出映射表 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[2];
        if (!result) return;
        exportCsv(
          'mapping',
          ['信息项', '信息分类', '数据', '格式', '关系', '频率', '分级', '载体设备', '说明'],
          (result.data.mappings || []).map((row) => ({
            信息项: row.info,
            信息分类: row.info_level,
            数据: row.data,
            格式: row.data_format,
            关系: row.relation,
            频率: row.frequency,
            分级: row.grade,
            载体设备: row.device,
            说明: row.note,
          }))
        );
      });
      tools.appendChild(button);

      const formatButton = el('button', 'm03-res__tool', '导出数据格式 CSV');
      formatButton.type = 'button';
      formatButton.addEventListener('click', () => {
        const result = state.results[2];
        if (!result) return;
        exportCsv(
          'formats',
          ['数据名称', '扩展名', '分类', '载体', '设备或软件', '说明'],
          (result.data.formats || []).map((row) => ({
            数据名称: row.name,
            扩展名: row.extension,
            分类: row.category,
            载体: row.carrier,
            '设备或软件': row.device,
            说明: row.note,
          }))
        );
      });
      tools.appendChild(formatButton);
    }

    if (stage === 4) {
      const button = el('button', 'm03-res__tool', '导出技术要求 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[4];
        if (!result) return;
        exportCsv(
          'requirements',
          ['维度', '要求项', '最低要求', '目标要求', '单位', '状态', '说明'],
          (result.data.requirements || []).map((row) => ({
            维度: row.dimension,
            要求项: row.item,
            最低要求: row.minimum,
            目标要求: row.target,
            单位: row.unit,
            状态: row.status,
            说明: row.note,
          }))
        );
      });
      tools.appendChild(button);
    }

    return tools;
  }

  function emptyResult() {
    const wrap = el('div', 'm03-result__empty');
    const icon = el('span', 'm03-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML =
      '<svg viewBox="0 0 48 48"><ellipse cx="24" cy="12" rx="14" ry="5" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M10 12v10c0 2.8 6.3 5 14 5s14-2.2 14-5V12" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M10 22v10c0 2.8 6.3 5 14 5s14-2.2 14-5V22" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', `等待生成 · ${STAGE_LABELS[state.stage - 1]}`));
    wrap.appendChild(
      el('p', '', '配置大模型后由模型生成；未配置时自动使用内置样例数据，方便先看完整效果。')
    );
    const actions = el('div', 'm03-result__error-actions');
    const sampleAll = el('button', 'btn btn--primary', '一键载入示例结果');
    sampleAll.type = 'button';
    sampleAll.addEventListener('click', loadAllSamples);
    actions.appendChild(sampleAll);
    wrap.appendChild(actions);
    return wrap;
  }

  function loadingResult() {
    const wrap = el('div', 'm03-result__loading');
    wrap.appendChild(el('span', 'm03-spinner'));
    wrap.appendChild(
      el('strong', '', state.config && state.config.configured ? '大模型生成中…' : '正在准备样例数据…')
    );
    wrap.appendChild(el('p', '', '通常需要 5–30 秒；模型输出会做 JSON 结构校验后再展示。'));
    return wrap;
  }

  function errorResult(stage) {
    const message = state.errors[stage] || '未知错误';
    const wrap = el('div', 'm03-result__error');
    const icon = el('span', 'm03-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '!';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', '本环节没有完成'));
    wrap.appendChild(el('p', '', message));
    const actions = el('div', 'm03-result__error-actions');

    const retry = el('button', 'btn btn--ghost', '重试');
    retry.type = 'button';
    retry.addEventListener('click', () => runStage(stage));
    actions.appendChild(retry);

    const sample = el('button', 'btn btn--primary', '改用内置样例');
    sample.type = 'button';
    sample.addEventListener('click', () => runStage(stage, { useSample: true }));
    actions.appendChild(sample);

    wrap.appendChild(actions);
    return wrap;
  }

  /* ----------------------------------------------------------------------
     分环节渲染
     ---------------------------------------------------------------------- */
  function renderStage1(result) {
    const data = result.data || {};
    const body = el('div', 'm03-res__body');
    const categories = Array.isArray(data.categories) ? data.categories : [];
    const itemCount = categories.reduce(
      (total, category) => total + (Array.isArray(category.items) ? category.items.length : 0),
      0
    );

    body.appendChild(
      statChips([
        `领域 · ${data.domain || '—'}`,
        `任务 · ${data.task || '—'}`,
        `${categories.length} 个二级类目`,
        `${itemCount} 个信息项`,
      ])
    );

    const grid = el('div', 'm03-cat-grid');
    categories.forEach((category) => {
      const card = el('article', 'm03-cat');
      const head = el('div', 'm03-cat__head');
      head.appendChild(el('span', '', category.level1 || '信息类'));
      head.appendChild(el('strong', '', category.level2 || ''));
      card.appendChild(head);

      const items = el('div', 'm03-cat__items');
      (Array.isArray(category.items) ? category.items : []).forEach((item) => {
        const row = el('div', 'm03-cat__item');
        const top = el('div', 'm03-cat__item-top');
        top.appendChild(el('strong', '', item.name || ''));
        top.appendChild(el('em', '', item.frequency || ''));
        row.appendChild(top);
        if (item.description) row.appendChild(el('p', '', item.description));
        items.appendChild(row);
      });
      card.appendChild(items);
      grid.appendChild(card);
    });
    body.appendChild(grid);

    if (data.scenario) body.appendChild(note(`任务场景：${data.scenario}`));
    if (data.summary) body.appendChild(note(data.summary));
    return body;
  }

  function renderStage2(result) {
    const data = result.data || {};
    const body = el('div', 'm03-res__body');
    const formats = Array.isArray(data.formats) ? data.formats : [];
    const mappings = Array.isArray(data.mappings) ? data.mappings : [];

    const counts = { '1:1': 0, '1:N': 0, 'N:N': 0 };
    mappings.forEach((mapping) => {
      if (counts[mapping.relation] !== undefined) counts[mapping.relation] += 1;
    });
    body.appendChild(
      statChips([
        `${formats.length} 种数据格式`,
        `${mappings.length} 条映射`,
        `一对一 ${counts['1:1']}`,
        `一对多 ${counts['1:N']}`,
        `多对多 ${counts['N:N']}`,
      ])
    );

    body.appendChild(el('p', 'eyebrow', 'FORMATS · 数据分类'));
    body.appendChild(
      buildTable(['数据名称', '格式', '分类', '载体', '设备 / 软件'], formats, (row) => {
        const tr = el('tr');
        tr.appendChild(el('td', '', row.name || ''));
        const formatCell = el('td');
        formatCell.appendChild(el('code', '', row.extension || '—'));
        tr.appendChild(formatCell);
        tr.appendChild(el('td', '', row.category || '—'));
        tr.appendChild(el('td', '', row.carrier || '—'));
        tr.appendChild(el('td', '', row.device || '—'));
        return tr;
      })
    );

    body.appendChild(el('p', 'eyebrow', 'MAPPINGS · 信息数据交错映射关系'));
    const mapList = el('div', 'm03-map-list');
    mappings.forEach((row) => {
      const card = el('article', 'm03-map-card');
      const pair = el('div', 'm03-map-card__pair');
      pair.appendChild(el('strong', '', row.info || ''));
      pair.appendChild(el('span', 'm03-map-card__arrow', '→'));
      pair.appendChild(el('span', 'm03-map-card__data', row.data || ''));
      pair.appendChild(relBadge(row.relation));
      card.appendChild(pair);

      const meta = el('div', 'm03-map-card__meta');
      if (row.data_format) {
        const format = el('span');
        format.appendChild(el('code', '', row.data_format));
        meta.appendChild(format);
      }
      if (row.info_level) meta.appendChild(el('span', '', row.info_level));
      if (row.frequency) meta.appendChild(el('span', '', row.frequency));
      if (row.grade) meta.appendChild(gradeBadge(row.grade));
      if (row.device) meta.appendChild(el('span', '', row.device));
      card.appendChild(meta);

      if (row.note) card.appendChild(el('p', '', row.note));
      mapList.appendChild(card);
    });
    body.appendChild(mapList);

    if (data.notes) body.appendChild(note(data.notes));
    return body;
  }

  function renderStage3(result) {
    const data = result.data || {};
    const body = el('div', 'm03-res__body');
    const candidates = Array.isArray(data.candidates) ? data.candidates : [];
    const recommended = data.recommended || {};

    const rec = el('div', 'm03-rec');
    rec.appendChild(el('span', 'm03-rec__score', String(recommended.score ?? '—')));
    const recText = el('div', 'm03-rec__text');
    recText.appendChild(
      el('strong', '', `${recommended.tech || '推荐技术'} · ${recommended.category || '类别待定'}`)
    );
    recText.appendChild(el('span', '', recommended.why || ''));
    rec.appendChild(recText);
    body.appendChild(rec);

    body.appendChild(el('p', 'eyebrow', 'CANDIDATES · 候选技术对比'));
    const list = el('div', 'm03-candidates');
    candidates.forEach((candidate) => {
      const card = el(
        'article',
        candidate.tech === recommended.tech ? 'm03-cand m03-cand--pick' : 'm03-cand'
      );
      const top = el('div', 'm03-cand__top');
      top.appendChild(el('strong', '', candidate.tech || ''));
      top.appendChild(el('span', 'm03-cand__cat', candidate.category || '—'));
      top.appendChild(el('span', 'm03-cand__score', String(candidate.score ?? 0)));
      card.appendChild(top);

      const bar = el('div', 'm03-score-bar');
      const fill = el('i');
      fill.style.width = `${Math.max(0, Math.min(100, Number(candidate.score) || 0))}%`;
      bar.appendChild(fill);
      card.appendChild(bar);

      if (candidate.reason) card.appendChild(el('p', 'm03-cand__reason', candidate.reason));
      if (Array.isArray(candidate.risks) && candidate.risks.length) {
        const risks = el('ul', 'm03-cand__risks');
        candidate.risks.forEach((risk) => risks.appendChild(el('li', '', risk)));
        card.appendChild(risks);
      }
      list.appendChild(card);
    });
    body.appendChild(list);

    if (data.architecture) {
      const block = el('div', 'm03-req-list');
      const header = el('header');
      header.appendChild(el('h4', '', '分层建议'));
      block.appendChild(header);
      block.appendChild(el('p', 'm03-cand__reason', data.architecture));
      body.appendChild(block);
    }
    if (data.notes) body.appendChild(note(data.notes));
    return body;
  }

  function reqItem(row) {
    const status = row.status || 'warn';
    const item = el('li', `m03-req-item m03-req-item--${status}`);
    const top = el('div', 'm03-req-item__top');
    top.appendChild(el('strong', '', row.item || ''));
    top.appendChild(el('em', '', status === 'pass' ? '通过' : status === 'fail' ? '不满足' : '待确认'));
    item.appendChild(top);
    const values = [];
    if (row.minimum) values.push(`最低 ${row.minimum}`);
    if (row.target) values.push(`目标 ${row.target}`);
    if (row.unit && row.unit !== '—') values.push(row.unit);
    if (values.length) item.appendChild(el('p', '', values.join(' · ')));
    if (row.note) item.appendChild(el('p', 'm03-req-note', row.note));
    return item;
  }

  function renderStage4(result) {
    const data = result.data || {};
    const body = el('div', 'm03-res__body');
    const requirements = Array.isArray(data.requirements) ? data.requirements : [];
    const rework = data.verdict === 'rework';

    const verdict = el('div', rework ? 'm03-verdict m03-verdict--rework' : 'm03-verdict');
    verdict.appendChild(el('span', 'm03-verdict__mark', rework ? '!' : '✓'));
    const verdictText = el('div');
    verdictText.appendChild(
      el(
        'strong',
        '',
        rework ? '可行性待返工 · 存在不满足项' : '可行性通过 · 可以进入采购与验收'
      )
    );
    verdictText.appendChild(
      el(
        'span',
        '',
        rework
          ? '先修正不满足的参数，再重新评估存储技术选型。'
          : `${data.technology || '推荐技术'} 的最低参数已覆盖四个维度，可作为验收基线。`
      )
    );
    verdict.appendChild(verdictText);
    body.appendChild(verdict);

    body.appendChild(el('p', 'eyebrow', 'REQUIREMENTS · 四个维度'));
    const cols = el('div', 'm03-req-cols');
    DIMENSIONS.forEach((dimension) => {
      const rows = requirements.filter((row) => row.dimension === dimension);
      if (!rows.length) return;
      const block = el('div', 'm03-req-list');
      const header = el('header');
      header.appendChild(el('span', `dot ${DIM_DOTS[dimension] || 'dot--cyan'}`));
      header.appendChild(el('h4', '', dimension));
      block.appendChild(header);
      const list = el('ul');
      rows.forEach((row) => list.appendChild(reqItem(row)));
      block.appendChild(list);
      cols.appendChild(block);
    });
    body.appendChild(cols);

    if (Array.isArray(data.risks) && data.risks.length) {
      body.appendChild(el('p', 'eyebrow', 'RISKS · 风险提示'));
      const risks = el('ul', 'm03-risk-list');
      data.risks.forEach((risk) => risks.appendChild(el('li', '', risk)));
      body.appendChild(risks);
    }
    if (data.advice) body.appendChild(note(data.advice));
    return body;
  }

  function renderResult() {
    const container = $('[data-result]');
    if (!container) return;
    container.textContent = '';

    const stage = state.stage;
    if (state.busyStage === stage) {
      container.appendChild(loadingResult());
      return;
    }
    if (state.errors[stage]) {
      container.appendChild(errorResult(stage));
      return;
    }
    if (!state.results[stage]) {
      container.appendChild(emptyResult());
      return;
    }

    const result = state.results[stage];
    container.appendChild(buildResHead(stage, `STEP 0${stage} · ${STAGE_LABELS[stage - 1]}`));
    container.appendChild(buildTools(stage));

    if (stage === 1) container.appendChild(renderStage1(result));
    else if (stage === 2) container.appendChild(renderStage2(result));
    else if (stage === 3) container.appendChild(renderStage3(result));
    else container.appendChild(renderStage4(result));

    if (result.note) container.appendChild(el('p', 'm03-res__foot', result.note));

    if (stage < 4) {
      const next = el('button', 'btn m03-res__next', `下一步 · ${STAGE_LABELS[stage]}`);
      next.type = 'button';
      next.style.marginTop = '14px';
      next.addEventListener('click', () => setStage(stage + 1));
      container.appendChild(next);
    }
  }

  /* ----------------------------------------------------------------------
     执行环节
     ---------------------------------------------------------------------- */
  function prerequisitesMet(stage) {
    if (stage === 2) return Boolean(state.results[1]);
    if (stage === 3) return Boolean(state.results[2]);
    if (stage === 4) return Boolean(state.results[3]);
    return true;
  }

  async function loadAllSamples() {
    if (state.busyStage) return;
    state.busyStage = 1;
    state.errors = {};
    renderAll();
    try {
      for (let stage = 1; stage <= 4; stage += 1) {
        const response = await fetchJson('/api/m03/stage', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({
            stage: STAGE_NAMES[stage - 1],
            payload: buildPayload(stage),
            use_sample: true,
          }),
        });
        state.results[stage] = response;
      }
      state.stage = 1;
      toast('四个环节的示例结果已载入');
    } catch (error) {
      toast(error.message || '载入示例失败', true);
    } finally {
      state.busyStage = 0;
      debounceSave();
      renderAll();
    }
  }

  async function runStage(stage, options = {}) {
    if (state.busyStage) return;
    if (!prerequisitesMet(stage)) {
      const missing = stage - 1;
      toast(`请先完成 0${missing} · ${STAGE_LABELS[missing - 1]}`, true);
      setStage(missing);
      return;
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m03/stage', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          stage: STAGE_NAMES[stage - 1],
          payload: buildPayload(stage),
          use_sample: Boolean(options.useSample),
        }),
      });
      state.results[stage] = response;
      state.stage = stage;
      toast(response.source === 'sample' ? '已使用内置样例数据生成' : `已由 ${response.model} 生成`);
    } catch (error) {
      state.errors[stage] = error.message || '请求失败';
      toast(error.message || '生成失败', true);
    } finally {
      state.busyStage = 0;
      buttons.forEach((button) => button.classList.remove('is-busy'));
      debounceSave();
      renderAll();
      const resultNode = $('[data-result]');
      if (resultNode && window.matchMedia('(max-width: 900px)').matches) {
        resultNode.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  }

  /* ----------------------------------------------------------------------
     大模型配置
     ---------------------------------------------------------------------- */
  function dialogElements() {
    const dialog = $('#m03-config-dialog');
    if (!dialog) return null;
    return {
      dialog,
      provider: $('[data-config-field="provider"]', dialog),
      baseUrl: $('[data-config-field="base_url"]', dialog),
      model: $('[data-config-field="model"]', dialog),
      apiKey: $('[data-config-field="api_key"]', dialog),
      temperature: $('[data-config-field="temperature"]', dialog),
      maxTokens: $('[data-config-field="max_tokens"]', dialog),
      clearKey: $('[data-config-field="clear_key"]', dialog),
      temperatureValue: $('[data-temp-value]', dialog),
      keyHint: $('[data-key-hint]', dialog),
      result: $('[data-config-result]', dialog),
      presets: $('[data-presets]', dialog),
    };
  }

  function presetList() {
    return (state.config && state.config.presets) || [];
  }

  function renderPresets() {
    const ui = dialogElements();
    if (!ui || !ui.presets) return;
    ui.presets.textContent = '';
    presetList().forEach((preset) => {
      const button = el('button', 'm03-preset', preset.label);
      button.type = 'button';
      button.dataset.preset = preset.id;
      button.addEventListener('click', () => {
        ui.provider.value = preset.id;
        applyPreset(preset, { force: true });
      });
      ui.presets.appendChild(button);
    });
    syncPresetActive();
  }

  function syncPresetActive() {
    const ui = dialogElements();
    if (!ui || !ui.presets) return;
    $$('.m03-preset', ui.presets).forEach((button) => {
      button.classList.toggle('is-active', button.dataset.preset === ui.provider.value);
    });
  }

  function applyPreset(preset, options = {}) {
    const ui = dialogElements();
    if (!ui || !preset) return;
    if (preset.base_url || options.force) ui.baseUrl.value = preset.base_url || '';
    if (preset.model || options.force) ui.model.value = preset.model || '';
    ui.provider.value = preset.id;
    syncPresetActive();
  }

  function fillProviderOptions() {
    const ui = dialogElements();
    if (!ui) return;
    const current = ui.provider.value;
    ui.provider.textContent = '';
    presetList().forEach((preset) => {
      const option = el('option', '', preset.label);
      option.value = preset.id;
      ui.provider.appendChild(option);
    });
    if (current) ui.provider.value = current;
  }

  function openConfigDialog() {
    const ui = dialogElements();
    if (!ui) return;
    if (!ui.dialog.open) {
      if (!ui.provider.options.length) fillProviderOptions();
      renderPresets();
      applyConfigToForm();
      ui.dialog.showModal();
    }
    window.setTimeout(() => ui.apiKey.focus(), 60);
  }

  function closeConfigDialog() {
    const ui = dialogElements();
    if (ui && ui.dialog.open) ui.dialog.close();
  }

  function applyConfigToForm() {
    const ui = dialogElements();
    if (!ui || !state.config) return;
    const config = state.config;
    ui.provider.value = config.provider || 'deepseek';
    ui.baseUrl.value = config.base_url || '';
    ui.model.value = config.model || '';
    ui.temperature.value = String(config.temperature ?? 0.3);
    ui.temperatureValue.textContent = String(config.temperature ?? 0.3);
    ui.maxTokens.value = String(config.max_tokens ?? 3072);
    ui.apiKey.value = '';
    ui.apiKey.placeholder = config.has_key
      ? `已保存 ${config.key_hint}，留空则不修改`
      : '输入 API Key（本地模型可留空）';
    ui.keyHint.textContent = config.has_key ? `已保存：${config.key_hint}` : '尚未保存 Key';
    ui.clearKey.checked = false;
    syncPresetActive();
  }

  function setConfigResult(kind, message) {
    const ui = dialogElements();
    if (!ui || !ui.result) return;
    ui.result.className = `m03-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
    ui.result.textContent = message;
  }

  function readConfigForm() {
    const ui = dialogElements();
    const payload = {
      provider: ui.provider.value,
      base_url: ui.baseUrl.value.trim(),
      model: ui.model.value.trim(),
      temperature: Number(ui.temperature.value),
      max_tokens: Number(ui.maxTokens.value),
      clear_key: ui.clearKey.checked,
    };
    const key = ui.apiKey.value.trim();
    if (key) payload.api_key = key;
    return payload;
  }

  async function saveConfig(options = {}) {
    const ui = dialogElements();
    if (!ui) return null;
    const payload = readConfigForm();
    if (!payload.base_url) {
      setConfigResult('error', '请填写 Base URL。');
      ui.baseUrl.focus();
      return null;
    }
    if (!payload.model) {
      setConfigResult('error', '请填写模型名称。');
      ui.model.focus();
      return null;
    }

    setConfigResult('', '正在保存配置…');
    try {
      const data = await fetchJson('/api/m03/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload),
      });
      state.config = data;
      renderPresets();
      fillProviderOptions();
      applyConfigToForm();
      renderModelStatus();
      setConfigResult('ok', '配置已保存到本机 SQLite；下一次生成即使用新配置。');
      if (!options.silent) toast('大模型配置已保存');
      return data;
    } catch (error) {
      setConfigResult('error', error.message || '保存失败');
      return null;
    }
  }

  async function testConfig() {
    const ui = dialogElements();
    if (!ui) return;
    setConfigResult('', '正在保存并测试连接…');
    const saved = await saveConfig({ silent: true });
    if (!saved) return;

    try {
      const data = await fetchJson('/api/m03/config/test', {
        method: 'POST',
        headers: { Accept: 'application/json' },
      });
      setConfigResult(
        'ok',
        `连接成功 · ${data.latency_ms} ms · ${data.model} · 回复：${(data.message || '').slice(0, 40)}`
      );
      toast('连接成功');
    } catch (error) {
      setConfigResult('error', `连接失败：${error.message || '未知错误'}`);
      toast('连接失败', true);
    }
  }

  function bindConfig() {
    const ui = dialogElements();
    if (!ui) return;

    $$('[data-open-config]').forEach((button) => button.addEventListener('click', openConfigDialog));
    $$('[data-close-config]').forEach((button) => button.addEventListener('click', closeConfigDialog));

    ui.provider.addEventListener('change', () => {
      const preset = presetList().find((item) => item.id === ui.provider.value);
      if (preset) applyPreset(preset, { force: true });
      syncPresetActive();
    });

    ui.temperature.addEventListener('input', () => {
      ui.temperatureValue.textContent = Number(ui.temperature.value).toFixed(1);
    });

    const testButton = $('[data-test-config]', ui.dialog);
    const saveButton = $('[data-save-config]', ui.dialog);
    if (testButton) {
      testButton.addEventListener('click', async () => {
        testButton.disabled = true;
        saveButton.disabled = true;
        await testConfig();
        testButton.disabled = false;
        saveButton.disabled = false;
      });
    }
    if (saveButton) {
      saveButton.addEventListener('click', async () => {
        saveButton.disabled = true;
        await saveConfig();
        saveButton.disabled = false;
      });
    }

    ui.dialog.addEventListener('click', (event) => {
      if (event.target === ui.dialog) closeConfigDialog();
    });
  }

  async function loadConfig() {
    try {
      state.config = await fetchJson('/api/m03/config', { headers: { Accept: 'application/json' } });
      fillProviderOptions();
      renderPresets();
      applyConfigToForm();
    } catch (error) {
      state.config = null;
    }
    renderModelStatus();
  }

  /* ----------------------------------------------------------------------
     其他交互
     ---------------------------------------------------------------------- */
  function bindCaseTabs() {
    const tabs = $$('[data-case-tab]');
    const panels = $$('[data-case-panel]');
    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const key = tab.dataset.caseTab;
        tabs.forEach((item) => {
          const active = item === tab;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-selected', String(active));
        });
        panels.forEach((panel) => {
          panel.hidden = panel.dataset.casePanel !== key;
        });
      });
    });
  }

  function bindMapFilters() {
    const buttons = $$('[data-map-filter]');
    const table = $('[data-map-table]');
    if (!buttons.length || !table) return;
    buttons.forEach((button) => {
      button.addEventListener('click', () => {
        const value = button.dataset.mapFilter;
        buttons.forEach((item) => item.classList.toggle('is-active', item === button));
        $$('tbody tr', table).forEach((row) => {
          row.hidden = value !== 'all' && row.dataset.relation !== value;
        });
      });
    });
  }

  async function loadSampleBrief() {
    try {
      const brief = await fetchJson('/api/m03/sample-brief', { headers: { Accept: 'application/json' } });
      Object.keys(brief).forEach((key) => {
        if ($(`[data-input="${key}"]`)) setFormValue(key, brief[key]);
      });
      debounceSave();
      toast('已载入鲜虫草示例任务');
    } catch (error) {
      toast('载入示例任务失败', true);
    }
  }

  function bindWorkbench() {
    $$('[data-step-to]').forEach((button) => {
      button.addEventListener('click', () => setStage(Number(button.dataset.stepTo)));
    });

    $$('[data-run]').forEach((button) => {
      button.addEventListener('click', () => runStage(Number(button.dataset.run)));
    });

    const prev = $('[data-prev]');
    if (prev) {
      prev.addEventListener('click', () => setStage(Math.max(1, state.stage - 1)));
    }
    const next = $('[data-next]');
    if (next) {
      next.addEventListener('click', () => {
        if (!state.results[state.stage]) {
          toast(`请先生成 0${state.stage} · ${STAGE_LABELS[state.stage - 1]}`, true);
          return;
        }
        if (state.stage >= 4) {
          toast('两个环节已完成，可导出技术要求或重置流程');
          return;
        }
        setStage(state.stage + 1);
      });
    }

    const sampleBrief = $('[data-sample-brief]');
    if (sampleBrief) sampleBrief.addEventListener('click', loadSampleBrief);

    const reset = $('[data-reset]');
    if (reset) {
      reset.addEventListener('click', () => {
        if (!window.confirm('重置后四个环节的结果会被清空，确定继续吗？')) return;
        state.results = {};
        state.errors = {};
        state.busyStage = 0;
        state.stage = 1;
        try {
          window.localStorage.removeItem(STORAGE_KEY);
        } catch (error) {
          /* ignore */
        }
        renderAll();
        toast('工作台已重置');
        const workbench = $('#workbench');
        if (workbench) workbench.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  }

  /* ----------------------------------------------------------------------
     启动
     ---------------------------------------------------------------------- */
  function init() {
    const saved = loadSaved();
    state.stage = saved && saved.stage >= 1 && saved.stage <= 4 ? Number(saved.stage) : 1;
    state.results = (saved && saved.results) || {};
    if (Array.isArray(state.results) || typeof state.results !== 'object') {
      state.results = {};
    }

    initForms(saved);
    bindForms();
    bindCaseTabs();
    bindMapFilters();
    bindWorkbench();
    bindConfig();
    renderAll();

    loadConfig().catch(() => {});
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
