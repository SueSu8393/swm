/* ==========================================================================
   m01.js — 形式化搜集工作台
   - 四环节流程状态机（本地持久化）
   - 大模型配置弹窗（OpenAI 兼容）
   - 结果渲染 / JSON 复制 / CSV 导出
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m01.workbench.v1';
  const STAGE_NAMES = ['requirement', 'scope', 'template', 'execute'];
  const STAGE_LABELS = ['确认搜集需求', '圈选搜集范围', '设计样例模板', '任务执行与检验'];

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

  function frag() {
    return document.createDocumentFragment();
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
    const node = $('#m01-toast');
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

  function isSafeUrl(url) {
    return /^https?:\/\//i.test(String(url || ''));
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
      `m01-${name}-${stamp}.csv`,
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

  function buildPayload(stage) {
    const forms = state.forms;
    const base = { domain: forms.domain, task: forms.task };
    const requirement = state.results[1] && state.results[1].data;
    const scope = state.results[2] && state.results[2].data;

    if (stage === 1) {
      return { ...base, needs: forms.needs, scale: forms.scale };
    }
    if (stage === 2) {
      return {
        ...base,
        themes: (requirement && requirement.themes) || [],
        channel_hints: forms.channel_hints,
        mode: forms.mode,
      };
    }
    if (stage === 3) {
      return {
        ...base,
        themes: (requirement && requirement.themes) || [],
        channels: (scope && scope.channels) || [],
        basic_attributes: (scope && scope.basic_attributes) || [],
        sample_size: Number(forms.sample_size) || 3,
      };
    }
    return { ...base, material: forms.material };
  }

  /* ----------------------------------------------------------------------
     导航 / 状态渲染
     ---------------------------------------------------------------------- */
  function setStage(stage) {
    const next = Math.min(4, Math.max(1, Number(stage) || 1));
    state.stage = next;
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

    const count = $('[data-side-records]');
    if (count) {
      const result = state.results[4];
      const records = result && result.data && result.data.records;
      count.textContent = String(Array.isArray(records) ? records.length : 0);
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
    } else if (config) {
      detail = '自动使用内置样例数据';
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
    if (stage === 1) return (data && data.task) || '确认搜集需求';
    if (stage === 2) return `${STAGE_LABELS[1]}`;
    if (stage === 3) return '样例模板';
    return '执行结果与入库抽检';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const head = el('div', 'm01-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));
    head.appendChild(copy);

    const meta = el('div', 'm01-res__meta');
    if (result) {
      const badge = el('span', 'm01-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m01-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm01-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm01-res__tools');

    const copyButton = el('button', 'm01-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 3) {
      const button = el('button', 'm01-res__tool', '导出 CSV 模板');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[3];
        if (!result) return;
        const fields = result.data.fields || [];
        const headers = fields.map((field) => field.name);
        exportCsv('template', headers, result.data.rows || []);
      });
      tools.appendChild(button);
    }

    if (stage === 4) {
      const button = el('button', 'm01-res__tool', '导出记录 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[4];
        if (!result) return;
        const headers = ['资源编号', '标题', '体裁', '发布者', '发布日期', '主题分类', '采集地址', '摘要'];
        exportCsv('records', headers, result.data.records || []);
      });
      tools.appendChild(button);
    }

    const saveButton = el('button', 'm01-res__tool m01-res__tool--project', '保存到项目');
    saveButton.type = 'button';
    saveButton.addEventListener('click', async () => {
      if (!window.SwmDkeBridge) {
        toast('初始化就绪桥接服务未加载，请刷新页面后重试', true);
        return;
      }
      const original = saveButton.textContent;
      saveButton.disabled = true;
      saveButton.textContent = '保存中…';
      try {
        const summary = await window.SwmDkeBridge.save('m01', state.results, stage);
        toast(summary.message);
      } catch (error) {
        toast(error.message || '保存到项目失败', true);
      } finally {
        saveButton.disabled = false;
        saveButton.textContent = original;
      }
    });
    tools.appendChild(saveButton);

    return tools;
  }

  function emptyResult() {
    const wrap = el('div', 'm01-result__empty');
    const icon = el('span', 'm01-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML =
      '<svg viewBox="0 0 48 48"><path d="M10 14h28M10 24h20M10 34h24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><circle cx="37" cy="31" r="7" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="m42 36 4 4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', `等待生成 · ${STAGE_LABELS[state.stage - 1]}`));
    wrap.appendChild(
      el(
        'p',
        '',
        '配置大模型后由模型生成；未配置时自动使用内置样例数据，方便先看完整效果。'
      )
    );
    const actions = el('div', 'm01-result__error-actions');
    const sampleAll = el('button', 'btn btn--primary', '一键载入示例结果');
    sampleAll.type = 'button';
    sampleAll.addEventListener('click', loadAllSamples);
    actions.appendChild(sampleAll);
    wrap.appendChild(actions);
    return wrap;
  }

  function loadingResult() {
    const wrap = el('div', 'm01-result__loading');
    wrap.appendChild(el('span', 'm01-spinner'));
    wrap.appendChild(el('strong', '', state.config && state.config.configured ? '大模型生成中…' : '正在准备样例数据…'));
    wrap.appendChild(el('p', '', '通常需要 5–30 秒；模型输出会做 JSON 结构校验后再展示。'));
    return wrap;
  }

  function errorResult(stage) {
    const message = state.errors[stage] || '未知错误';
    const wrap = el('div', 'm01-result__error');
    const icon = el('span', 'm01-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '!';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', '本环节没有完成'));
    wrap.appendChild(el('p', '', message));
    const actions = el('div', 'm01-result__error-actions');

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

  function buildTable(headers, rows, buildRow) {
    const wrap = el('div', 'm01-table-wrap');
    const table = el('table', 'm01-table');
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

  function chips(items) {
    const list = el('ul', 'm01-theme__chips');
    items.forEach((item) => list.appendChild(el('li', '', item)));
    return list;
  }

  function note(text) {
    return el('p', 'm01-res__note', text);
  }

  function renderStage1(result) {
    const data = result.data || {};
    const body = el('div', 'm01-res__body');

    if (Array.isArray(data.keywords) && data.keywords.length) {
      body.appendChild(chips(data.keywords));
    }

    const themes = Array.isArray(data.themes) ? data.themes : [];
    const table = buildTable(['一级主题词', '二级主题词', '三级主题词'], themes, (theme) => {
      const row = el('tr');
      row.appendChild(el('td', '', theme.level1 || ''));
      row.appendChild(el('td', '', theme.level2 || ''));
      const cell = el('td');
      const list = el('ul', 'm01-theme__chips');
      (theme.level3 || []).forEach((item) => list.appendChild(el('li', '', item)));
      cell.appendChild(list);
      row.appendChild(cell);
      return row;
    });
    body.appendChild(table);

    if (data.notes) body.appendChild(note(data.notes));
    return body;
  }

  function renderStage2(result) {
    const data = result.data || {};
    const body = el('div', 'm01-res__body');

    const channels = Array.isArray(data.channels) ? data.channels : [];
    body.appendChild(
      buildTable(['渠道', '栏目', '体裁', '方式', '说明'], channels, (channel) => {
        const row = el('tr');
        const nameCell = el('td');
        const strong = el('strong', '', channel.name || '');
        nameCell.appendChild(strong);
        if (channel.url) {
          if (isSafeUrl(channel.url)) {
            const link = el('a', 'm01-table__sub', channel.url);
            link.href = channel.url;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            nameCell.appendChild(link);
          } else {
            nameCell.appendChild(el('span', 'm01-table__sub', channel.url));
          }
        }
        row.appendChild(nameCell);
        row.appendChild(el('td', '', channel.section || '—'));
        row.appendChild(el('td', '', channel.genre || '—'));
        const modeCell = el('td');
        modeCell.appendChild(
          el('span', channel.mode === '人工' ? 'm01-mode m01-mode--human' : 'm01-mode m01-mode--auto', channel.mode || '自动')
        );
        row.appendChild(modeCell);
        row.appendChild(el('td', '', channel.note || '—'));
        return row;
      })
    );

    const base = el('div', 'm01-attr-block');
    base.appendChild(el('h4', '', '基础属性'));
    base.appendChild(chips(Array.isArray(data.basic_attributes) ? data.basic_attributes : []));
    body.appendChild(base);

    const extended = Array.isArray(data.extended_attributes) ? data.extended_attributes : [];
    body.appendChild(
      buildTable(['体裁', '扩展属性'], extended, (item) => {
        const row = el('tr');
        row.appendChild(el('td', '', item.genre || ''));
        row.appendChild(el('td', '', (item.items || []).join('、')));
        return row;
      })
    );

    if (data.mode_advice) body.appendChild(note(data.mode_advice));
    return body;
  }

  function renderStage3(result) {
    const data = result.data || {};
    const fields = Array.isArray(data.fields) ? data.fields : [];
    const rows = Array.isArray(data.rows) ? data.rows : [];
    const body = el('div', 'm01-res__body');

    body.appendChild(
      buildTable(['字段', '类型', '必填', '示例'], fields, (field) => {
        const row = el('tr');
        row.appendChild(el('td', '', field.name || ''));
        row.appendChild(el('td', '', field.type || '文本'));
        row.appendChild(el('td', '', field.required ? '是' : '否'));
        row.appendChild(el('td', '', field.example || '—'));
        return row;
      })
    );

    const previewBlock = el('div');
    previewBlock.appendChild(el('p', 'eyebrow', 'PREVIEW · 样例记录'));
    const headers = fields.map((field) => field.name);
    previewBlock.appendChild(
      buildTable(headers, rows, (row) => {
        const tr = el('tr');
        headers.forEach((header) => tr.appendChild(el('td', '', row[header] || '')));
        return tr;
      })
    );
    body.appendChild(previewBlock);
    return body;
  }

  function renderStage4(result) {
    const data = result.data || {};
    const body = el('div', 'm01-res__body');

    const verdict = el(
      'div',
      data.verdict === 'rework' ? 'm01-verdict m01-verdict--rework' : 'm01-verdict'
    );
    verdict.appendChild(el('span', 'm01-verdict__mark', data.verdict === 'rework' ? '!' : '✓'));
    const verdictText = el('div');
    verdictText.appendChild(
      el('strong', '', data.verdict === 'rework' ? '抽检未通过 · 需要重新搜集' : '抽检通过 · 可以交付入库')
    );
    verdictText.appendChild(
      el(
        'span',
        '',
        data.verdict === 'rework'
          ? '回到第一步重新提取主题词，修正后再进入下一轮。'
          : '记录已按样例模板结构化，可进入主题化标引。'
      )
    );
    verdict.appendChild(verdictText);
    body.appendChild(verdict);

    const records = Array.isArray(data.records) ? data.records : [];
    const recordList = el('div', 'm01-records');
    records.forEach((record) => {
      const card = el('article', 'm01-record');
      const top = el('div', 'm01-record__top');
      top.appendChild(el('strong', '', record['标题'] || '未命名记录'));
      top.appendChild(el('span', '', record['资源编号'] || ''));
      card.appendChild(top);

      const meta = el('div', 'm01-record__meta');
      ['体裁', '发布者', '发布日期', '主题分类'].forEach((key) => {
        if (record[key]) meta.appendChild(el('span', '', `${key} · ${record[key]}`));
      });
      card.appendChild(meta);
      if (record['摘要']) card.appendChild(el('p', '', record['摘要']));
      recordList.appendChild(card);
    });
    body.appendChild(recordList);

    const checks = Array.isArray(data.checks) ? data.checks : [];
    const checkList = el('div', 'm01-checks');
    checks.forEach((check) => {
      const status = check.status || 'warn';
      const item = el('div', `m01-check-item m01-check-item--${status}`);
      item.appendChild(el('span', 'm01-check-item__mark', status === 'pass' ? '✓' : status === 'fail' ? '×' : '!'));
      item.appendChild(el('strong', '', check.item || ''));
      item.appendChild(el('span', '', check.detail || ''));
      checkList.appendChild(item);
    });
    body.appendChild(checkList);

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
    container.appendChild(buildResHead(stage, `STEP 0${stage} · ${STAGE_LABELS[stage - 1].toUpperCase()}`));
    container.appendChild(buildTools(stage));

    if (stage === 1) container.appendChild(renderStage1(result));
    else if (stage === 2) container.appendChild(renderStage2(result));
    else if (stage === 3) container.appendChild(renderStage3(result));
    else container.appendChild(renderStage4(result));

    if (result.note) container.appendChild(el('p', 'm01-res__foot', result.note));

    if (stage < 4) {
      const next = el('button', 'btn m01-res__next', `下一步 · ${STAGE_LABELS[stage]}`);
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
    if (stage === 3) return Boolean(state.results[1]) && Boolean(state.results[2]);
    return true;
  }

  async function loadAllSamples() {
    if (state.busyStage) return;
    state.busyStage = 1;
    state.errors = {};
    renderAll();
    try {
      for (let stage = 1; stage <= 4; stage += 1) {
        const response = await fetchJson('/api/m01/stage', {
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
      const missing = stage === 3 && !state.results[1] ? 1 : stage - 1;
      toast(`请先完成 0${missing} · ${STAGE_LABELS[missing - 1]}`, true);
      setStage(missing);
      return;
    }
    if (stage === 4 && !String(state.forms.material || '').trim()) {
      toast('请先填写待采集素材', true);
      return;
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m01/stage', {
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
    const dialog = $('#m01-config-dialog');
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
      const button = el('button', 'm01-preset', preset.label);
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
    $$('.m01-preset', ui.presets).forEach((button) => {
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
    ui.result.className = `m01-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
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
      const data = await fetchJson('/api/m01/config', {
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
      const data = await fetchJson('/api/m01/config/test', {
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
      state.config = await fetchJson('/api/m01/config', { headers: { Accept: 'application/json' } });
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
          toast('四个环节已完成，可导出记录或重置流程');
          return;
        }
        setStage(state.stage + 1);
      });
    }

    const sampleMaterial = $('[data-sample-material]');
    if (sampleMaterial) {
      sampleMaterial.addEventListener('click', async () => {
        try {
          const data = await fetchJson('/api/m01/sample-material');
          state.forms.material = data.material;
          const input = $('[data-input="material"]');
          if (input) input.value = data.material;
          debounceSave();
          toast('已载入示例素材');
        } catch (error) {
          toast('载入示例素材失败', true);
        }
      });
    }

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
    if (Array.isArray(saved && saved.results) || typeof state.results !== 'object') {
      state.results = {};
    }

    initForms(saved);
    bindForms();
    bindCaseTabs();
    bindWorkbench();
    bindConfig();
    renderAll();

    loadConfig().catch(() => {});

    // 首次打开时，若还没有任何结果，提示可直接使用样例
    if (!Object.keys(state.results).length) {
      window.setTimeout(() => {
        const bar = $('[data-modelbar]');
        if (bar && state.config && !state.config.configured) {
          bar.title = '未配置大模型时将使用内置样例数据';
        }
      }, 600);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
