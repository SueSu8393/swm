/* ==========================================================================
   m05.js — 数量化计算工作台
   - 四步流程状态机（本地持久化）：指标群 → 模型 → 算法 → 求解校验
   - 大模型配置弹窗（OpenAI 兼容）
   - 结果渲染 / JSON 复制 / CSV 与报告导出
   - 参保率互动算例（与页面公式一致，纯前端计算）
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m05.workbench.v1';
  const STAGE_NAMES = ['indicators', 'model', 'algorithm', 'solve'];
  const STAGE_LABELS = ['梳理指标群', '构建数学模型', '设计算法', '求解与校验'];
  const FIVE_VALUES = [
    ['current', '现状值'],
    ['ideal', '理想值'],
    ['problem', '问题值'],
    ['target', '目标值'],
    ['benchmark', '对标值'],
  ];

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
    const node = $('#m05-toast');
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
      `m05-${name}-${stamp}.csv`,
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

  function asList(value) {
    return Array.isArray(value) ? value : [];
  }

  function text(value) {
    return value === undefined || value === null ? '' : String(value);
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
    const indicators = state.results[1] && state.results[1].data;
    const model = state.results[2] && state.results[2].data;
    const algorithm = state.results[3] && state.results[3].data;

    if (stage === 1) {
      return {
        ...base,
        object_system: forms.object_system,
        material: forms.material,
        indicator_focus: forms.indicator_focus,
      };
    }
    if (stage === 2) {
      return {
        ...base,
        model_goal: forms.model_goal,
        model_path: forms.model_path,
        model_type: forms.model_type,
        assumptions: forms.assumptions,
        indicators_result: indicators || {},
      };
    }
    if (stage === 3) {
      return {
        ...base,
        solve_goal: forms.solve_goal,
        algorithm_focus: forms.algorithm_focus,
        data_condition: forms.data_condition,
        indicators_result: indicators || {},
        model_result: model || {},
      };
    }
    return {
      ...base,
      scenario: forms.scenario,
      parameters: forms.parameters,
      check_focus: forms.check_focus,
      indicators_result: indicators || {},
      model_result: model || {},
      algorithm_result: algorithm || {},
    };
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
      const indicators = state.results[1] && state.results[1].data;
      let total = 0;
      asList(indicators && indicators.groups).forEach((group) => {
        total += asList(group.indicators).length;
      });
      count.textContent = String(total);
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
     结果区外壳
     ---------------------------------------------------------------------- */
  function resultTitle(stage) {
    const data = state.results[stage] && state.results[stage].data;
    if (stage === 1) return data && data.domain ? `${data.domain} · 指标群` : '指标群';
    if (stage === 2) return (data && data.model_name) || '数学模型';
    if (stage === 3) return (data && data.algorithm_name) || '数学算法';
    return (data && data.scenario) || '求解与校验';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const head = el('div', 'm05-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));
    head.appendChild(copy);

    const meta = el('div', 'm05-res__meta');
    if (result) {
      const badge = el('span', 'm05-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m05-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm05-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm05-res__tools');

    const copyButton = el('button', 'm05-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 1) {
      const button = el('button', 'm05-res__tool', '导出指标 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[1];
        if (!result) return;
        const headers = ['指标群', '属性类型', '要素', '指标', '符号', '单位', '现状值', '理想值', '问题值', '目标值', '对标值', '来源'];
        const rows = [];
        asList(result.data.groups).forEach((group) => {
          asList(group.indicators).forEach((indicator) => {
            const values = indicator.values || {};
            rows.push({
              指标群: group.name,
              属性类型: group.kind,
              要素: group.element,
              指标: indicator.name,
              符号: indicator.symbol,
              单位: indicator.unit,
              现状值: values.current,
              理想值: values.ideal,
              问题值: values.problem,
              目标值: values.target,
              对标值: values.benchmark,
              来源: indicator.source,
            });
          });
        });
        exportCsv('indicators', headers, rows);
      });
      tools.appendChild(button);
    }

    if (stage === 4) {
      const button = el('button', 'm05-res__tool', '导出算例 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[4];
        if (!result) return;
        const headers = ['类型', '名称', '符号', '取值', '单位', '说明'];
        const rows = [];
        asList(result.data.inputs).forEach((item) => {
          rows.push({ 类型: '输入', 名称: item.name, 符号: item.symbol, 取值: item.value, 单位: item.unit, 说明: '' });
        });
        asList(result.data.calculations).forEach((item) => {
          rows.push({ 类型: '计算', 名称: item.step, 符号: '', 取值: item.result, 单位: '', 说明: item.formula });
        });
        asList(result.data.outputs).forEach((item) => {
          rows.push({ 类型: '输出', 名称: item.name, 符号: '', 取值: item.value, 单位: item.unit, 说明: item.interpretation });
        });
        exportCsv('solve', headers, rows);
      });
      tools.appendChild(button);

      const reportButton = el('button', 'm05-res__tool', '导出计算报告 .md');
      reportButton.type = 'button';
      reportButton.addEventListener('click', exportReport);
      tools.appendChild(reportButton);
    }

    return tools;
  }

  function emptyResult() {
    const wrap = el('div', 'm05-result__empty');
    const icon = el('span', 'm05-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML =
      '<svg viewBox="0 0 48 48"><path d="M12 36V20M20 36V12M28 36V24M36 36V16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><path d="M8 40h32" fill="none" stroke="currentColor" stroke-width="1.2" opacity=".6"/></svg>';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', `等待生成 · ${STAGE_LABELS[state.stage - 1]}`));
    wrap.appendChild(
      el('p', '', '配置大模型后由模型生成；未配置时自动使用内置样例数据，方便先看完整效果。')
    );
    const actions = el('div', 'm05-result__error-actions');
    const sampleAll = el('button', 'btn btn--primary', '一键载入示例结果');
    sampleAll.type = 'button';
    sampleAll.addEventListener('click', loadAllSamples);
    actions.appendChild(sampleAll);
    wrap.appendChild(actions);
    return wrap;
  }

  function loadingResult() {
    const wrap = el('div', 'm05-result__loading');
    wrap.appendChild(el('span', 'm05-spinner'));
    wrap.appendChild(el('strong', '', state.config && state.config.configured ? '大模型生成中…' : '正在准备样例数据…'));
    wrap.appendChild(el('p', '', '通常需要 5–40 秒；模型输出会做 JSON 结构校验后再展示。'));
    return wrap;
  }

  function errorResult(stage) {
    const message = state.errors[stage] || '未知错误';
    const wrap = el('div', 'm05-result__error');
    const icon = el('span', 'm05-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '!';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', '本环节没有完成'));
    wrap.appendChild(el('p', '', message));
    const actions = el('div', 'm05-result__error-actions');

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
    const wrap = el('div', 'm05-table-wrap');
    const table = el('table', 'm05-table');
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
    const list = el('ul', 'm05-theme__chips');
    items.forEach((item) => list.appendChild(el('li', '', item)));
    return list;
  }

  function note(content) {
    return el('p', 'm05-res__note', content);
  }

  function eyebrow(content) {
    return el('p', 'eyebrow', content);
  }

  function kvGrid(items) {
    const grid = el('div', 'm05-kv-grid');
    items.forEach(([label, value]) => {
      const box = el('div', 'm05-kv');
      box.appendChild(el('span', '', label));
      box.appendChild(el('b', '', value || '—'));
      grid.appendChild(box);
    });
    return grid;
  }

  /* ----------------------------------------------------------------------
     Stage 1 · 指标群
     ---------------------------------------------------------------------- */
  function renderIndicators(result) {
    const data = result.data || {};
    const body = el('div', 'm05-res__body');

    const groups = asList(data.groups);
    const indicatorCount = groups.reduce((sum, group) => sum + asList(group.indicators).length, 0);
    const kpis = el('div', 'm05-kpis');
    [
      ['指标群', groups.length, 'GROUPS'],
      ['指标数', indicatorCount, 'INDICATORS'],
      ['关系数', asList(data.relations).length, 'RELATIONS'],
    ].forEach(([label, value, en]) => {
      const card = el('div', 'm05-kpi');
      card.appendChild(el('span', '', label));
      card.appendChild(el('strong', '', String(value)));
      card.appendChild(el('em', '', en));
      kpis.appendChild(card);
    });
    body.appendChild(kpis);

    groups.forEach((group) => {
      const card = el('article', 'm05-ind-group');
      const head = el('div', 'm05-ind-group__head');
      const copy = el('div');
      copy.appendChild(el('h5', '', group.name || '未命名指标群'));
      if (group.description) copy.appendChild(el('p', '', group.description));
      head.appendChild(copy);
      const tags = el('div', 'm05-ind-group__tags');
      tags.appendChild(el('span', `m05-tag ${group.kind === '基础属性' ? 'm05-tag--cyan' : 'm05-tag--gold'}`, group.kind || '领域属性'));
      if (group.element) tags.appendChild(el('span', 'm05-tag', `要素 · ${group.element}`));
      head.appendChild(tags);
      card.appendChild(head);

      asList(group.indicators).forEach((indicator) => {
        const row = el('div', 'm05-indicator');
        const rowHead = el('div', 'm05-indicator__head');
        rowHead.appendChild(el('strong', '', indicator.name || ''));
        if (indicator.symbol) rowHead.appendChild(el('code', '', indicator.symbol));
        if (indicator.unit) rowHead.appendChild(el('span', 'm05-indicator__unit', indicator.unit));
        if (indicator.source) rowHead.appendChild(el('span', 'm05-indicator__source', indicator.source));
        row.appendChild(rowHead);

        const five = el('div', 'm05-five');
        FIVE_VALUES.forEach(([key, label]) => {
          const raw = indicator.values || {};
          const box = el('div');
          box.appendChild(el('span', '', label));
          box.appendChild(el('b', '', raw[key] || '—'));
          five.appendChild(box);
        });
        row.appendChild(five);
        card.appendChild(row);
      });
      body.appendChild(card);
    });

    const relations = asList(data.relations);
    if (relations.length) {
      body.appendChild(eyebrow('RELATIONS · 指标关系'));
      const list = el('div', 'm05-relations');
      relations.forEach((relation) => {
        const row = el('div', 'm05-rel');
        row.appendChild(el('span', 'm05-rel__from', relation.from || ''));
        row.appendChild(el('i', '', '→'));
        row.appendChild(el('span', 'm05-rel__to', relation.to || ''));
        row.appendChild(el('span', 'm05-rel__type', relation.type || '相关'));
        row.appendChild(el('span', 'm05-rel__note', relation.note || ''));
        list.appendChild(row);
      });
      body.appendChild(list);
    }

    if (asList(data.gaps).length) {
      body.appendChild(eyebrow('GAPS · 指标缺口'));
      body.appendChild(chips(asList(data.gaps)));
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  /* ----------------------------------------------------------------------
     Stage 2 · 模型
     ---------------------------------------------------------------------- */
  function renderModel(result) {
    const data = result.data || {};
    const body = el('div', 'm05-res__body');

    const headline = el('div', 'm05-verdict');
    headline.appendChild(el('span', 'm05-verdict__mark', 'ƒ'));
    const headlineText = el('div');
    headlineText.appendChild(el('strong', '', data.model_name || '数学模型'));
    headlineText.appendChild(el('span', '', data.problem || '在指标群基础上建立的数学模型'));
    headline.appendChild(headlineText);
    body.appendChild(headline);

    const meta = el('div', 'm05-meta-row');
    meta.appendChild(el('span', 'm05-tag m05-tag--gold', data.model_type || '专业模型'));
    meta.appendChild(el('span', 'm05-tag m05-tag--cyan', `路径 · ${data.path || '先验知识'}`));
    meta.appendChild(el('span', 'm05-tag', `${asList(data.variables).length} 个变量`));
    meta.appendChild(el('span', 'm05-tag', `${asList(data.equations).length} 个方程`));
    body.appendChild(meta);

    const assumptions = asList(data.assumptions);
    if (assumptions.length) {
      body.appendChild(eyebrow('ASSUMPTIONS · 建模假设'));
      const list = el('ul', 'm05-assumptions');
      assumptions.forEach((item) => list.appendChild(el('li', '', item)));
      body.appendChild(list);
    }

    const variables = asList(data.variables);
    if (variables.length) {
      body.appendChild(eyebrow('VARIABLES · 变量表'));
      body.appendChild(
        buildTable(['变量', '符号', '角色', '单位', '定义', '来源'], variables, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.name || ''));
          row.appendChild(el('td', '', item.symbol || ''));
          const roleCell = el('td');
          roleCell.appendChild(el('span', `m05-tag ${item.role === '输出' ? 'm05-tag--gold' : item.role === '输入' ? 'm05-tag--cyan' : ''}`, item.role || '输入'));
          row.appendChild(roleCell);
          row.appendChild(el('td', '', item.unit || ''));
          row.appendChild(el('td', '', item.definition || ''));
          row.appendChild(el('td', '', item.source || ''));
          return row;
        })
      );
    }

    const equations = asList(data.equations);
    if (equations.length) {
      body.appendChild(eyebrow('EQUATIONS · 方程'));
      equations.forEach((equation) => {
        const card = el('div', 'm05-equation');
        const head = el('div', 'm05-equation__head');
        head.appendChild(el('strong', '', equation.name || '方程'));
        card.appendChild(head);
        card.appendChild(el('code', '', equation.expression || ''));
        if (equation.meaning) card.appendChild(el('p', '', equation.meaning));
        body.appendChild(card);
      });
    }

    const dataNeeds = asList(data.data_needs);
    if (dataNeeds.length) {
      body.appendChild(eyebrow('DATA · 数据需求'));
      body.appendChild(
        buildTable(['数据项', '来源', '频率'], dataNeeds, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.item || ''));
          row.appendChild(el('td', '', item.source || ''));
          row.appendChild(el('td', '', item.frequency || ''));
          return row;
        })
      );
    }

    const validation = asList(data.validation);
    if (validation.length) {
      body.appendChild(eyebrow('VALIDATION · 验证方式'));
      body.appendChild(
        buildTable(['方法', '通过标准'], validation, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.method || ''));
          row.appendChild(el('td', '', item.criterion || ''));
          return row;
        })
      );
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  /* ----------------------------------------------------------------------
     Stage 3 · 算法
     ---------------------------------------------------------------------- */
  function renderAlgorithm(result) {
    const data = result.data || {};
    const body = el('div', 'm05-res__body');

    const headline = el('div', 'm05-verdict');
    headline.appendChild(el('span', 'm05-verdict__mark', '⟳'));
    const headlineText = el('div');
    headlineText.appendChild(el('strong', '', data.algorithm_name || '数学算法'));
    headlineText.appendChild(el('span', '', data.goal || '为模型求解设计的算法'));
    headline.appendChild(headlineText);
    body.appendChild(headline);

    const meta = el('div', 'm05-meta-row');
    meta.appendChild(el('span', 'm05-tag m05-tag--gold', data.category || '仿真模拟'));
    meta.appendChild(el('span', 'm05-tag', `${asList(data.steps).length} 步`));
    if (data.complexity_time) meta.appendChild(el('span', 'm05-tag', `时间 ${data.complexity_time}`));
    body.appendChild(meta);

    const features = asList(data.features);
    if (features.length) {
      body.appendChild(eyebrow('FEATURES · 算法五大特征'));
      const grid = el('div', 'm05-feature-grid');
      features.forEach((item) => {
        const box = el('div');
        box.appendChild(el('strong', '', item.name || ''));
        box.appendChild(el('span', '', item.note || ''));
        grid.appendChild(box);
      });
      body.appendChild(grid);
    }

    body.appendChild(
      kvGrid([
        ['数据结构', data.data_structure],
        ['数据规模', data.scale],
        ['时间复杂度', data.complexity_time],
        ['空间复杂度', data.complexity_space],
        ['收敛 / 终止条件', data.convergence],
      ])
    );

    const steps = asList(data.steps);
    if (steps.length) {
      body.appendChild(eyebrow('STEPS · 求解步骤'));
      const list = el('div', 'm05-step-list');
      steps.forEach((item) => {
        const row = el('div', 'm05-step');
        row.appendChild(el('span', 'm05-step__num', item.step || ''));
        const copy = el('div');
        copy.appendChild(el('p', '', item.action || ''));
        const metaLine = [item.output ? `产出：${item.output}` : '', item.stop ? `终止：${item.stop}` : '']
          .filter(Boolean)
          .join('　·　');
        if (metaLine) copy.appendChild(el('small', '', metaLine));
        row.appendChild(copy);
        list.appendChild(row);
      });
      body.appendChild(list);
    }

    if (data.pseudocode) {
      body.appendChild(eyebrow('PSEUDOCODE · 伪代码'));
      const code = el('pre', 'm05-code');
      code.textContent = data.pseudocode;
      body.appendChild(code);
    }

    const implementation = asList(data.implementation);
    if (implementation.length) {
      body.appendChild(eyebrow('IMPLEMENTATION · 实现建议'));
      body.appendChild(
        buildTable(['语言', '库 / 工具', '说明'], implementation, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.language || ''));
          row.appendChild(el('td', '', item.library || ''));
          row.appendChild(el('td', '', item.note || ''));
          return row;
        })
      );
    }

    const evaluation = asList(data.evaluation);
    if (evaluation.length) {
      body.appendChild(eyebrow('EVALUATION · 评估指标'));
      body.appendChild(
        buildTable(['指标', '目标', '测量方法'], evaluation, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.metric || ''));
          row.appendChild(el('td', '', item.target || ''));
          row.appendChild(el('td', '', item.method || ''));
          return row;
        })
      );
    }

    const validation = asList(data.validation);
    if (validation.length) {
      body.appendChild(eyebrow('VALIDATION · 校验项'));
      body.appendChild(
        buildTable(['校验项', '通过标准'], validation, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.check || ''));
          row.appendChild(el('td', '', item.criterion || ''));
          return row;
        })
      );
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  /* ----------------------------------------------------------------------
     Stage 4 · 求解与校验
     ---------------------------------------------------------------------- */
  function renderSolve(result) {
    const data = result.data || {};
    const body = el('div', 'm05-res__body');

    if (data.scenario) {
      const intro = el('div', 'm05-case__verdict');
      const strong = el('strong', '', '算例情景');
      intro.appendChild(strong);
      intro.appendChild(el('span', '', '　'));
      intro.appendChild(document.createTextNode(data.scenario));
      body.appendChild(intro);
    }

    const inputs = asList(data.inputs);
    if (inputs.length) {
      body.appendChild(eyebrow('INPUTS · 输入参数'));
      body.appendChild(
        buildTable(['参数', '符号', '取值', '单位'], inputs, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.name || ''));
          row.appendChild(el('td', '', item.symbol || ''));
          row.appendChild(el('td', '', item.value || ''));
          row.appendChild(el('td', '', item.unit || ''));
          return row;
        })
      );
    }

    const calculations = asList(data.calculations);
    if (calculations.length) {
      body.appendChild(eyebrow('CALCULATION · 中间计算'));
      const list = el('div', 'm05-step-list');
      calculations.forEach((item) => {
        const row = el('div', 'm05-step');
        const raw = text(item.step);
        const match = raw.match(/^(\d{1,2})(?:[·.、\s]+(.+))?$/);
        row.appendChild(el('span', 'm05-step__num', match ? match[1] : raw));
        const copy = el('div');
        if (match && match[2]) copy.appendChild(el('strong', 'm05-step__label', match[2]));
        copy.appendChild(el('p', '', item.formula || ''));
        copy.appendChild(el('small', '', `= ${item.result || ''}`));
        row.appendChild(copy);
        list.appendChild(row);
      });
      body.appendChild(list);
    }

    const outputs = asList(data.outputs);
    if (outputs.length) {
      body.appendChild(eyebrow('OUTPUTS · 结果'));
      const grid = el('div', 'm05-output-grid');
      outputs.forEach((item) => {
        const box = el('div', 'm05-output');
        box.appendChild(el('span', '', item.name || ''));
        const strong = el('strong', '', item.value || '');
        if (item.unit) strong.appendChild(el('em', '', item.unit));
        box.appendChild(strong);
        if (item.interpretation) box.appendChild(el('p', '', item.interpretation));
        grid.appendChild(box);
      });
      body.appendChild(grid);
    }

    const sensitivity = asList(data.sensitivity);
    if (sensitivity.length) {
      body.appendChild(eyebrow('SENSITIVITY · 敏感性'));
      body.appendChild(
        buildTable(['因子', '变动', '对结果的影响', '弹性'], sensitivity, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.factor || ''));
          row.appendChild(el('td', '', item.change || ''));
          row.appendChild(el('td', '', item.effect || ''));
          row.appendChild(el('td', '', item.elasticity || ''));
          return row;
        })
      );
    }

    const scenarios = asList(data.scenarios);
    if (scenarios.length) {
      body.appendChild(eyebrow('SCENARIOS · 情景对比'));
      const grid = el('div', 'm05-scenario-grid');
      scenarios.forEach((item) => {
        const box = el('div', 'm05-scenario');
        const top = el('div', 'm05-scenario__top');
        top.appendChild(el('strong', '', item.name || ''));
        top.appendChild(el('b', '', item.key_value || ''));
        box.appendChild(top);
        if (item.conclusion) box.appendChild(el('p', '', item.conclusion));
        grid.appendChild(box);
      });
      body.appendChild(grid);
    }

    const checks = asList(data.checks);
    if (checks.length) {
      body.appendChild(eyebrow('CHECKS · 校验结论'));
      const list = el('div', 'm05-check-list');
      checks.forEach((item) => {
        const row = el('div', `m05-check ${item.pass === 'pass' ? 'm05-check--pass' : 'm05-check--fail'}`);
        row.appendChild(el('span', 'm05-check__badge', item.pass === 'pass' ? 'PASS' : 'FAIL'));
        const copy = el('div');
        copy.appendChild(el('b', '', item.check || ''));
        copy.appendChild(document.createTextNode(`　${item.result || ''}`));
        row.appendChild(copy);
        list.appendChild(row);
      });
      body.appendChild(list);
    }

    const recommendations = asList(data.recommendations);
    if (recommendations.length) {
      body.appendChild(eyebrow('RECOMMENDATIONS · 行动建议'));
      const list = el('ul', 'm05-rec-list');
      recommendations.forEach((item) => list.appendChild(el('li', '', item)));
      body.appendChild(list);
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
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

    if (stage === 1) container.appendChild(renderIndicators(result));
    else if (stage === 2) container.appendChild(renderModel(result));
    else if (stage === 3) container.appendChild(renderAlgorithm(result));
    else container.appendChild(renderSolve(result));

    if (result.note) container.appendChild(el('p', 'm05-res__foot', result.note));

    if (stage < 4) {
      const next = el('button', 'btn m05-res__next', `下一步 · ${STAGE_LABELS[stage]}`);
      next.type = 'button';
      next.style.marginTop = '14px';
      next.addEventListener('click', () => setStage(stage + 1));
      container.appendChild(next);
    }
  }

  /* ----------------------------------------------------------------------
     报告
     ---------------------------------------------------------------------- */
  function reportCell(value) {
    return text(value).replace(/\|/g, '\\|').replace(/\r?\n/g, ' ');
  }

  function reportTable(headers, rows) {
    const lines = [
      `| ${headers.join(' | ')} |`,
      `| ${headers.map(() => '---').join(' | ')} |`,
    ];
    rows.forEach((row) => {
      lines.push(`| ${headers.map((header) => reportCell(row[header])).join(' | ')} |`);
    });
    return lines.join('\n');
  }

  function buildReport() {
    const indicators = state.results[1] && state.results[1].data;
    const model = state.results[2] && state.results[2].data;
    const algorithm = state.results[3] && state.results[3].data;
    const solve = state.results[4] && state.results[4].data;
    const domain = (indicators && indicators.domain) || state.forms.domain || '未指定领域';
    const lines = [
      `# 数量化计算报告 · ${domain}`,
      '',
      `- 任务范式：${(indicators && indicators.task) || state.forms.task || '—'}`,
      `- 生成时间：${new Date().toLocaleString('zh-CN')}`,
      '- 方法：数量化计算（梳理指标 → 构建模型 → 设计算法 → 求解与校验）',
      '',
    ];

    if (indicators) {
      lines.push('## 一、指标群', '');
      lines.push(`对象系统：${indicators.object_system || '—'}`, '');
      asList(indicators.groups).forEach((group) => {
        lines.push(`### ${group.name}（${group.kind} · ${group.element}）`, '');
        if (group.description) lines.push(group.description, '');
        lines.push(
          reportTable(
            ['指标', '符号', '单位', '现状值', '理想值', '问题值', '目标值', '对标值', '来源'],
            asList(group.indicators).map((item) => ({
              指标: item.name,
              符号: item.symbol,
              单位: item.unit,
              现状值: (item.values || {}).current,
              理想值: (item.values || {}).ideal,
              问题值: (item.values || {}).problem,
              目标值: (item.values || {}).target,
              对标值: (item.values || {}).benchmark,
              来源: item.source,
            }))
          ),
          ''
        );
      });
      if (asList(indicators.relations).length) {
        lines.push('### 指标关系', '');
        lines.push(
          reportTable(
            ['起点', '终点', '关系', '说明'],
            asList(indicators.relations).map((item) => ({
              起点: item.from,
              终点: item.to,
              关系: item.type,
              说明: item.note,
            }))
          ),
          ''
        );
      }
      if (indicators.conclusion) lines.push(`> ${indicators.conclusion}`, '');
    }

    if (model) {
      lines.push('## 二、数学模型', '');
      lines.push(`模型：**${model.model_name || '—'}**（${model.model_type || '—'} · ${model.path || '—'}）`, '');
      if (model.problem) lines.push(`- 问题：${model.problem}`);
      if (asList(model.assumptions).length) {
        lines.push('', '### 建模假设', '');
        asList(model.assumptions).forEach((item) => lines.push(`- ${item}`));
        lines.push('');
      }
      if (asList(model.variables).length) {
        lines.push('### 变量', '');
        lines.push(
          reportTable(
            ['变量', '符号', '角色', '单位', '定义'],
            asList(model.variables).map((item) => ({
              变量: item.name,
              符号: item.symbol,
              角色: item.role,
              单位: item.unit,
              定义: item.definition,
            }))
          ),
          ''
        );
      }
      if (asList(model.equations).length) {
        lines.push('### 方程', '');
        asList(model.equations).forEach((item) => {
          lines.push(`- **${item.name}**：\`${item.expression}\`${item.meaning ? ` —— ${item.meaning}` : ''}`);
        });
        lines.push('');
      }
      if (model.conclusion) lines.push(`> ${model.conclusion}`, '');
    }

    if (algorithm) {
      lines.push('## 三、数学算法', '');
      lines.push(`算法：**${algorithm.algorithm_name || '—'}**（${algorithm.category || '—'}）`, '');
      if (algorithm.goal) lines.push(`- 目标：${algorithm.goal}`);
      if (algorithm.data_structure) lines.push(`- 数据结构：${algorithm.data_structure}`);
      if (algorithm.complexity_time) lines.push(`- 时间复杂度：${algorithm.complexity_time}`);
      if (asList(algorithm.steps).length) {
        lines.push('', '### 求解步骤', '');
        asList(algorithm.steps).forEach((item) => {
          lines.push(`${item.step || ''}. ${item.action || ''}${item.output ? `（产出：${item.output}）` : ''}`);
        });
        lines.push('');
      }
      if (algorithm.pseudocode) {
        lines.push('### 伪代码', '', '```text', algorithm.pseudocode, '```', '');
      }
      if (algorithm.conclusion) lines.push(`> ${algorithm.conclusion}`, '');
    }

    if (solve) {
      lines.push('## 四、求解与校验', '');
      lines.push(`情景：${solve.scenario || '—'}`, '');
      if (asList(solve.inputs).length) {
        lines.push('### 输入参数', '');
        lines.push(
          reportTable(
            ['参数', '符号', '取值', '单位'],
            asList(solve.inputs).map((item) => ({
              参数: item.name,
              符号: item.symbol,
              取值: item.value,
              单位: item.unit,
            }))
          ),
          ''
        );
      }
      if (asList(solve.outputs).length) {
        lines.push('### 输出结果', '');
        lines.push(
          reportTable(
            ['指标', '结果', '单位', '解释'],
            asList(solve.outputs).map((item) => ({
              指标: item.name,
              结果: item.value,
              单位: item.unit,
              解释: item.interpretation,
            }))
          ),
          ''
        );
      }
      if (asList(solve.sensitivity).length) {
        lines.push('### 敏感性', '');
        lines.push(
          reportTable(
            ['因子', '变动', '影响', '弹性'],
            asList(solve.sensitivity).map((item) => ({
              因子: item.factor,
              变动: item.change,
              影响: item.effect,
              弹性: item.elasticity,
            }))
          ),
          ''
        );
      }
      if (asList(solve.checks).length) {
        lines.push('### 校验', '');
        asList(solve.checks).forEach((item) => {
          lines.push(`- [${item.pass === 'pass' ? 'x' : ' '}] ${item.check}：${item.result}`);
        });
        lines.push('');
      }
      if (asList(solve.recommendations).length) {
        lines.push('### 行动建议', '');
        asList(solve.recommendations).forEach((item) => lines.push(`- ${item}`));
        lines.push('');
      }
      if (solve.conclusion) lines.push(`> ${solve.conclusion}`, '');
    }

    if (lines.length === 6) {
      lines.push('工作台尚未生成任何结果，请先完成四个步骤。', '');
    }
    return lines.join('\n');
  }

  function exportReport() {
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`;
    downloadBlob(
      `m05-report-${stamp}.md`,
      new Blob([`\ufeff${buildReport()}`], { type: 'text/markdown;charset=utf-8' })
    );
    toast('已导出计算报告');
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
        const response = await fetchJson('/api/m05/stage', {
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
      toast('四个步骤的示例结果已载入');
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
    if (stage === 1 && !String(state.forms.material || '').trim()) {
      toast('请先填写指标素材', true);
      return;
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m05/stage', {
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
     参保率互动算例
     ---------------------------------------------------------------------- */
  function initCalculator() {
    const root = $('[data-calculator]');
    if (!root) return;

    const N = 100;
    const ETA_STAR = 35;
    const EASY_MAX = 100;

    const read = (key) => Number(root.querySelector(`[data-calc="${key}"]`).value);

    function willingness(eta, b) {
      if (eta < ETA_STAR) return 0;
      return (eta / 100 + b / 100) / (1 + EASY_MAX / 100);
    }

    function participation(n, n0, xi, i, C) {
      return (((n - n0) * xi * (i / 100) + C) / N) * 100;
    }

    function setText(key, value) {
      const node = root.querySelector(`[data-calc-value="${key}"]`);
      if (node) node.textContent = value;
    }

    function renderSensitivity(n, n0, eta, b, i, C, xi, base) {
      const body = root.querySelector('[data-calc="sensitivity"]');
      if (!body) return;
      body.textContent = '';
      const factors = [
        ['参保意愿 ξ', '+10%', participation(n, n0, xi * 1.1, i, C)],
        ['信息传导 i', '+10%', participation(n, n0, xi, i * 1.1, C)],
        ['政府代缴 C', '+10%', participation(n, n0, xi, i, C * 1.1)],
        ['替代率 η', '+10%', participation(n, n0, willingness(eta * 1.1, b), i, C)],
        ['无参保能力 n₀', '−10%', participation(n, n0 * 0.9, xi, i, C)],
      ];
      factors.forEach(([name, change, next]) => {
        const delta = next - base;
        const elasticity = base > 0 ? ((next - base) / base) / 0.1 : 0;
        const row = el('tr');
        row.appendChild(el('td', '', name));
        row.appendChild(el('td', '', `${change}　${delta >= 0 ? '+' : ''}${delta.toFixed(2)} pp`));
        row.appendChild(el('td', '', elasticity.toFixed(2)));
        body.appendChild(row);
      });
    }

    function update() {
      const n = read('n');
      const n0 = Math.min(read('n0'), n);
      const eta = read('eta');
      const b = read('b');
      const i = read('i');
      const C = read('C');

      const xi = willingness(eta, b);
      const k = participation(n, n0, xi, i, C);
      const mobilized = (n - n0) * xi * (i / 100);
      const insured = mobilized + C;

      setText('n', n);
      setText('n0', n0);
      setText('eta', eta);
      setText('b', b);
      setText('i', i);
      setText('C', Number.isInteger(C) ? C : C.toFixed(1));

      const kNode = root.querySelector('[data-calc="k"]');
      if (kNode) {
        kNode.textContent = '';
        kNode.appendChild(document.createTextNode(k.toFixed(1)));
        kNode.appendChild(el('em', '', '%'));
      }
      const verdict = root.querySelector('[data-calc="verdict"]');
      if (verdict) {
        verdict.textContent =
          k < 20
            ? '低于 20% 的问题值'
            : k < 30
              ? '已越过问题值，仍未达到 30% 示例目标'
              : '达到 30% 示例目标';
      }
      const fields = {
        xi: `${Math.round(xi * 100)}%`,
        mobilized: `${mobilized.toFixed(2)} 万人`,
        insured: `${insured.toFixed(2)} 万人`,
        gap: `${Math.round((1 - xi) * 100)}%`,
      };
      Object.entries(fields).forEach(([key, value]) => {
        const node = root.querySelector(`[data-calc="${key}"]`);
        if (node) node.textContent = value;
      });

      renderSensitivity(n, n0, eta, b, i, C, xi, k);
    }

    $$('input[type="range"]', root).forEach((input) => input.addEventListener('input', update));
    update();
  }

  /* ----------------------------------------------------------------------
     大模型配置
     ---------------------------------------------------------------------- */
  function dialogElements() {
    const dialog = $('#m05-config-dialog');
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
      const button = el('button', 'm05-preset', preset.label);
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
    $$('.m05-preset', ui.presets).forEach((button) => {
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
    ui.result.className = `m05-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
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
      const data = await fetchJson('/api/m05/config', {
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
      const data = await fetchJson('/api/m05/config/test', {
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
      state.config = await fetchJson('/api/m05/config', { headers: { Accept: 'application/json' } });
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
          toast('四个步骤已完成，可导出计算报告或重置流程');
          return;
        }
        setStage(state.stage + 1);
      });
    }

    $$('[data-sample-material]').forEach((button) => {
      button.addEventListener('click', async () => {
        const target = button.dataset.sampleMaterial;
        if (!target) return;
        try {
          const data = await fetchJson('/api/m05/sample-material');
          const value = data[target] || '';
          if (!value) return;
          state.forms[target] = value;
          const input = $(`[data-input="${target}"]`);
          if (input) input.value = value;
          debounceSave();
          toast('已载入示例内容');
        } catch (error) {
          toast('载入示例内容失败', true);
        }
      });
    });

    const reset = $('[data-reset]');
    if (reset) {
      reset.addEventListener('click', () => {
        if (!window.confirm('重置后四个步骤的结果会被清空，确定继续吗？')) return;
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
    initCalculator();
    renderAll();

    loadConfig().catch(() => {});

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
