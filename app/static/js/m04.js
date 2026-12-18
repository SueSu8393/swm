/* ==========================================================================
   m04.js — 形式化搜集工作台
   - 四环节流程状态机（本地持久化）
   - 大模型配置弹窗（OpenAI 兼容）
   - 结果渲染 / JSON 复制 / CSV 导出
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m04.workbench.v1';
  const STAGE_NAMES = ['statistics', 'instance', 'classify', 'model'];
  const STAGE_LABELS = ['实例筛选与统计', '实例分析', '类分析', '构建业务模型'];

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
    const node = $('#m04-toast');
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
      `m04-${name}-${stamp}.csv`,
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
    const statistics = state.results[1] && state.results[1].data;
    const instance = state.results[2] && state.results[2].data;
    const classify = state.results[3] && state.results[3].data;

    if (stage === 1) {
      return { ...base, event_material: forms.event_material, dimension: forms.dimension };
    }
    if (stage === 2) {
      return {
        ...base,
        instance: forms.instance,
        instance_material: forms.instance_material,
        analysis_mode: forms.analysis_mode,
        statistics: statistics || {},
      };
    }
    if (stage === 3) {
      return {
        ...base,
        classify_dimension: forms.classify_dimension,
        classify_basis: forms.classify_basis,
        instance_result: instance || {},
      };
    }
    return {
      ...base,
      model_focus: forms.model_focus,
      role: forms.role,
      model_goal: forms.model_goal,
      classify_result: classify || {},
      instance_result: instance || {},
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
      const statistics = state.results[1] && state.results[1].data;
      const classes = state.results[3] && state.results[3].data;
      let value = 0;
      if (statistics) {
        const total = Number(statistics.total);
        value = Number.isFinite(total) && total > 0
          ? total
          : (statistics.distribution || []).reduce((sum, item) => sum + (Number(item.count) || 0), 0);
      } else if (classes) {
        value = (classes.classes || []).length;
      }
      count.textContent = String(value);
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
    if (stage === 1) return data && data.domain ? `${data.domain} · 实例筛选与统计` : '实例筛选与统计';
    if (stage === 2) return (data && data.instance) || '实例分析';
    if (stage === 3) return data && data.dimension ? `类分析 · 按${data.dimension}归类` : '类分析';
    return (data && data.model_name) || '业务模型';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const head = el('div', 'm04-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));
    head.appendChild(copy);

    const meta = el('div', 'm04-res__meta');
    if (result) {
      const badge = el('span', 'm04-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m04-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm04-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm04-res__tools');

    const copyButton = el('button', 'm04-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 1) {
      const button = el('button', 'm04-res__tool', '导出统计 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[1];
        if (!result) return;
        const headers = ['统计维度', '分类', '数量', '占比', '事件类型', '说明'];
        const rows = (result.data.distribution || []).map((item) => ({
          统计维度: item.dimension,
          分类: item.name,
          数量: item.count,
          占比: item.share,
          事件类型: item.type,
          说明: item.note,
        }));
        exportCsv('statistics', headers, rows);
      });
      tools.appendChild(button);
    }

    if (stage === 4) {
      const button = el('button', 'm04-res__tool', '导出分析报告 .md');
      button.type = 'button';
      button.addEventListener('click', exportReport);
      tools.appendChild(button);
    }

    return tools;
  }

  function reportCell(value) {
    return String(value === undefined || value === null ? '' : value)
      .replace(/\|/g, '\\|')
      .replace(/\r?\n/g, ' ');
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
    const statistics = state.results[1] && state.results[1].data;
    const instance = state.results[2] && state.results[2].data;
    const classify = state.results[3] && state.results[3].data;
    const model = state.results[4] && state.results[4].data;
    const domain = (statistics && statistics.domain) || state.forms.domain || '未指定领域';
    const lines = [
      `# 关联化分析报告 · ${domain}`,
      '',
      `- 任务范式：${(statistics && statistics.task) || state.forms.task || '—'}`,
      `- 生成时间：${new Date().toLocaleString('zh-CN')}`,
      '- 方法：关联化分析（实例分析 → 类分析 → 构建业务模型）',
      '',
    ];

    if (statistics) {
      lines.push('## 一、实例筛选与统计', '');
      lines.push(`事件总数：${statistics.total || 0}`, '');
      if ((statistics.distribution || []).length) {
        lines.push(
          reportTable(
            ['统计维度', '分类', '数量', '占比', '事件类型'],
            statistics.distribution.map((item) => ({
              统计维度: item.dimension,
              分类: item.name,
              数量: item.count,
              占比: item.share,
              事件类型: item.type,
            }))
          ),
          ''
        );
      }
      if ((statistics.priorities || []).length) {
        lines.push('### 优先分析实例', '');
        statistics.priorities.forEach((item) => {
          lines.push(`- **${item.event}**（${item.priority || '中'}优先，${item.basis || '相关性分析'}）：${item.reason || ''}`);
        });
        lines.push('');
      }
      if (statistics.conclusion) lines.push(`> ${statistics.conclusion}`, '');
    }

    if (instance) {
      lines.push('## 二、实例分析', '');
      lines.push(`实例：**${instance.instance || '—'}**（${instance.analysis_type || '因果性分析'}）`, '');
      if ((instance.phenomenon || []).length) {
        lines.push('### 问题现象', '');
        instance.phenomenon.forEach((item) => lines.push(`- ${item}`));
        lines.push('');
      }
      if ((instance.root_causes || []).length) {
        lines.push('### 根源', '');
        instance.root_causes.forEach((item) => {
          lines.push(`- ${item.cause}${item.evidence ? `（依据：${item.evidence}）` : ''}`);
        });
        lines.push('');
      }
      if ((instance.syndrome || []).length) {
        lines.push('### 症结', '');
        instance.syndrome.forEach((item) => lines.push(`- ${item}`));
        lines.push('');
      }
      if ((instance.causal_chains || []).length) {
        lines.push('### 因果链', '');
        instance.causal_chains.forEach((item) => lines.push(`- ${item.path}${item.effect ? ` → ${item.effect}` : ''}`));
        lines.push('');
      }
      if (instance.conclusion) lines.push(`> ${instance.conclusion}`, '');
    }

    if (classify) {
      lines.push('## 三、类分析', '');
      lines.push(`归类依据：**${classify.dimension || '—'}**`, '');
      if (classify.basis) lines.push(classify.basis, '');
      (classify.classes || []).forEach((item) => {
        lines.push(`### ${item.name}`, '');
        if ((item.members || []).length) lines.push(`- 实例：${item.members.join('、')}`);
        (item.common || []).forEach((common) => lines.push(`- 共性：${common}`));
        if (item.root) lines.push(`- 共同根源：${item.root}`);
        lines.push('');
      });
      if (classify.conclusion) lines.push(`> ${classify.conclusion}`, '');
    }

    if (model) {
      lines.push('## 四、业务模型', '');
      lines.push(`### ${model.model_name || '业务模型'}`, '');
      if (model.problem) lines.push(`- 问题：${model.problem}`);
      if (model.root_cause) lines.push(`- 根源：${model.root_cause}`, '');
      const scene = model.role_scene || {};
      if (scene.role || scene.behavior) {
        lines.push('### 角色行为场景', '');
        lines.push(`- 角色：${scene.role || '—'}`);
        lines.push(`- 动机：${scene.motivation || '—'}`);
        lines.push(`- 行为模式：${scene.behavior || '—'}`);
        lines.push(`- 可利用漏洞：${scene.loophole || '—'}`, '');
      }
      if ((model.solution || []).length) {
        lines.push('### 解决方案', '');
        lines.push(
          reportTable(
            ['解决措施', '针对根源', '可观测指标'],
            model.solution.map((item) => ({
              解决措施: item.measure,
              针对根源: item.target,
              可观测指标: item.indicator,
            }))
          ),
          ''
        );
      }
      if ((model.monitoring || []).length) {
        lines.push('### 监测指标', '');
        lines.push(
          reportTable(
            ['监测指标', '预警阈值', '数据来源'],
            model.monitoring.map((item) => ({
              监测指标: item.indicator,
              预警阈值: item.threshold,
              数据来源: item.source,
            }))
          ),
          ''
        );
      }
      if ((model.effects || []).length) {
        lines.push('### 预期效果', '');
        model.effects.forEach((item) => lines.push(`- ${item}`));
        lines.push('');
      }
      if (model.conclusion) lines.push(`> ${model.conclusion}`, '');
    }

    if (lines.length === 6) {
      lines.push('工作台尚未生成任何结果，请先完成四个环节。', '');
    }
    return lines.join('\n');
  }

  function exportReport() {
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`;
    downloadBlob(
      `m04-report-${stamp}.md`,
      new Blob([`\ufeff${buildReport()}`], { type: 'text/markdown;charset=utf-8' })
    );
    toast('已导出分析报告');
  }

  function emptyResult() {
    const wrap = el('div', 'm04-result__empty');
    const icon = el('span', 'm04-result__icon');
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
    const actions = el('div', 'm04-result__error-actions');
    const sampleAll = el('button', 'btn btn--primary', '一键载入示例结果');
    sampleAll.type = 'button';
    sampleAll.addEventListener('click', loadAllSamples);
    actions.appendChild(sampleAll);
    wrap.appendChild(actions);
    return wrap;
  }

  function loadingResult() {
    const wrap = el('div', 'm04-result__loading');
    wrap.appendChild(el('span', 'm04-spinner'));
    wrap.appendChild(el('strong', '', state.config && state.config.configured ? '大模型生成中…' : '正在准备样例数据…'));
    wrap.appendChild(el('p', '', '通常需要 5–30 秒；模型输出会做 JSON 结构校验后再展示。'));
    return wrap;
  }

  function errorResult(stage) {
    const message = state.errors[stage] || '未知错误';
    const wrap = el('div', 'm04-result__error');
    const icon = el('span', 'm04-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '!';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', '本环节没有完成'));
    wrap.appendChild(el('p', '', message));
    const actions = el('div', 'm04-result__error-actions');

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
    const wrap = el('div', 'm04-table-wrap');
    const table = el('table', 'm04-table');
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
    const list = el('ul', 'm04-theme__chips');
    items.forEach((item) => list.appendChild(el('li', '', item)));
    return list;
  }

  function note(text) {
    return el('p', 'm04-res__note', text);
  }

  function renderStage1(result) {
    const data = result.data || {};
    const body = el('div', 'm04-res__body');

    const kpis = el('div', 'm04-kpis');
    const uniqueDimensions = new Set(
      (Array.isArray(data.distribution) ? data.distribution : []).map((item) => item.dimension)
    );
    [
      ['事件总数', Number(data.total) || 0, 'EVENTS'],
      ['优先实例', (data.priorities || []).length, 'PRIORITY'],
      ['统计维度', uniqueDimensions.size, 'DIMENSIONS'],
    ].forEach(([label, value, en]) => {
      const card = el('div', 'm04-kpi');
      card.appendChild(el('span', '', label));
      card.appendChild(el('strong', '', String(value)));
      card.appendChild(el('em', '', en));
      kpis.appendChild(card);
    });
    body.appendChild(kpis);

    const distribution = Array.isArray(data.distribution) ? data.distribution : [];
    const maxCount = Math.max(1, ...distribution.map((item) => Number(item.count) || 0));
    const bars = el('div', 'm04-bars');
    distribution.forEach((item) => {
      const row = el('div', 'm04-bar');
      const label = el('div', 'm04-bar__label', item.name || '');
      const meta = [item.dimension, item.type].filter(Boolean).join(' · ');
      if (meta) label.appendChild(el('small', '', meta));
      row.appendChild(label);

      const track = el('div', 'm04-bar__track');
      const fill = el(
        'div',
        item.type === '安全类非死亡' ? 'm04-bar__fill m04-bar__fill--warn' : 'm04-bar__fill'
      );
      const ratio = Math.max(4, Math.round(((Number(item.count) || 0) / maxCount) * 100));
      fill.style.width = `${ratio}%`;
      track.appendChild(fill);
      row.appendChild(track);

      const value = el('div', 'm04-bar__value', String(item.count ?? 0));
      if (item.share) value.appendChild(el('em', '', item.share));
      row.appendChild(value);
      bars.appendChild(row);
    });
    body.appendChild(bars);

    const priorities = Array.isArray(data.priorities) ? data.priorities : [];
    if (priorities.length) {
      body.appendChild(el('p', 'eyebrow', 'PRIORITY · 优先分析实例'));
      const list = el('div', 'm04-priorities');
      priorities.forEach((item) => {
        const card = el('article', 'm04-priority');
        const top = el('div', 'm04-priority__top');
        top.appendChild(el('strong', '', item.event || ''));
        const level = item.priority || '中';
        const badgeClass =
          level === '高'
            ? 'm04-priority__badge m04-priority__badge--high'
            : level === '低'
              ? 'm04-priority__badge m04-priority__badge--low'
              : 'm04-priority__badge';
        top.appendChild(el('span', badgeClass, `${level}优先`));
        card.appendChild(top);
        if (item.reason) card.appendChild(el('p', '', item.reason));
        if (item.basis) card.appendChild(el('span', 'm04-priority__basis', item.basis));
        list.appendChild(card);
      });
      body.appendChild(list);
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  function renderStage2(result) {
    const data = result.data || {};
    const body = el('div', 'm04-res__body');

    const head = el('div', 'm04-priority__top');
    head.appendChild(el('span', 'm04-priority__basis', 'ANALYSIS TYPE · 分析类型'));
    head.appendChild(el('span', 'm04-priority__badge', data.analysis_type || '因果性分析'));
    body.appendChild(head);

    const triad = el('div', 'm04-triad');

    const phenomenon = el('article', 'm04-triad__card');
    const phenomenonHead = el('h5');
    phenomenonHead.appendChild(document.createTextNode('问题现象'));
    phenomenonHead.appendChild(el('span', '', 'PHENOMENON'));
    phenomenon.appendChild(phenomenonHead);
    const phenomenonList = el('ul');
    (data.phenomenon || []).forEach((item) => phenomenonList.appendChild(el('li', '', item)));
    phenomenon.appendChild(phenomenonList);
    triad.appendChild(phenomenon);

    const roots = el('article', 'm04-triad__card');
    const rootsHead = el('h5');
    rootsHead.appendChild(document.createTextNode('问题根源'));
    rootsHead.appendChild(el('span', '', 'ROOT CAUSE'));
    roots.appendChild(rootsHead);
    const rootList = el('ul');
    (data.root_causes || []).forEach((item) => {
      const li = el('li', '', item.cause || '');
      if (item.element) li.appendChild(el('small', '', item.element));
      if (item.evidence) li.appendChild(el('small', '', `依据：${item.evidence}`));
      rootList.appendChild(li);
    });
    roots.appendChild(rootList);
    triad.appendChild(roots);

    const syndrome = el('article', 'm04-triad__card');
    const syndromeHead = el('h5');
    syndromeHead.appendChild(document.createTextNode('问题症结'));
    syndromeHead.appendChild(el('span', '', 'SYNDROME'));
    syndrome.appendChild(syndromeHead);
    const syndromeList = el('ul');
    (data.syndrome || []).forEach((item) => syndromeList.appendChild(el('li', '', item)));
    syndrome.appendChild(syndromeList);
    triad.appendChild(syndrome);

    body.appendChild(triad);

    const chains = Array.isArray(data.causal_chains) ? data.causal_chains : [];
    if (chains.length) {
      body.appendChild(el('p', 'eyebrow', 'CAUSAL CHAIN · 因果关系'));
      chains.forEach((chain) => {
        const card = el('article', 'm04-cause');
        const chainHead = el('div', 'm04-cause__head');
        if (chain.from) chainHead.appendChild(document.createTextNode(chain.from));
        if (chain.from && chain.to) chainHead.appendChild(el('i', '', '→'));
        if (chain.to) chainHead.appendChild(document.createTextNode(chain.to));
        card.appendChild(chainHead);
        const steps = el('div', 'm04-cause__steps');
        String(chain.path || '')
          .split('→')
          .map((part) => part.trim())
          .filter(Boolean)
          .forEach((part, index) => {
            if (index) steps.appendChild(el('i', '', '→'));
            steps.appendChild(el('span', '', part));
          });
        card.appendChild(steps);
        if (chain.effect) card.appendChild(el('p', 'm04-cause__effect', `后果：${chain.effect}`));
        body.appendChild(card);
      });
    }

    const elements = Array.isArray(data.elements) ? data.elements : [];
    if (elements.length) {
      body.appendChild(el('p', 'eyebrow', 'TWO SYSTEMS · 两系统五要素映射'));
      body.appendChild(
        buildTable(['系统', '要素', '实例中的内容'], elements, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.system || ''));
          row.appendChild(el('td', '', item.element || ''));
          row.appendChild(el('td', '', item.value || ''));
          return row;
        })
      );
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  function renderStage3(result) {
    const data = result.data || {};
    const body = el('div', 'm04-res__body');

    if (data.dimension || data.basis) {
      const intro = el('div', 'm04-case__verdict');
      const strong = el('strong', '', `归类依据 · ${data.dimension || '任务范式元素'}`);
      intro.appendChild(strong);
      if (data.basis) {
        intro.appendChild(el('span', '', '　'));
        intro.appendChild(document.createTextNode(data.basis));
      }
      body.appendChild(intro);
    }

    const classes = Array.isArray(data.classes) ? data.classes : [];
    const grid = el('div', 'm04-classes');
    classes.forEach((item) => {
      const card = el('article', 'm04-class-card');
      const head = el('h5');
      head.appendChild(document.createTextNode(item.name || '未命名类'));
      head.appendChild(el('span', '', `${(item.members || []).length} 个实例`));
      card.appendChild(head);
      if ((item.members || []).length) card.appendChild(chips(item.members));
      if ((item.common || []).length) {
        const list = el('ul');
        item.common.forEach((common) => list.appendChild(el('li', '', common)));
        card.appendChild(list);
      }
      if (item.root) card.appendChild(el('p', 'm04-class-card__root', `共同根源：${item.root}`));
      grid.appendChild(card);
    });
    body.appendChild(grid);

    const patterns = Array.isArray(data.patterns) ? data.patterns : [];
    if (patterns.length) {
      body.appendChild(el('p', 'eyebrow', 'PATTERN · 跨类问题模式'));
      patterns.forEach((item) => {
        const card = el('article', 'm04-cause');
        const head = el('div', 'm04-cause__head', '问题模式');
        card.appendChild(head);
        card.appendChild(el('p', 'm04-cause__effect', item.pattern || ''));
        if (item.evidence) card.appendChild(el('p', 'm04-cause__effect', `依据：${item.evidence}`));
        body.appendChild(card);
      });
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  function renderStage4(result) {
    const data = result.data || {};
    const body = el('div', 'm04-res__body');

    const headline = el('div', 'm04-verdict');
    headline.appendChild(el('span', 'm04-verdict__mark', '✓'));
    const headlineText = el('div');
    headlineText.appendChild(el('strong', '', data.model_name || '业务模型'));
    headlineText.appendChild(el('span', '', data.problem || '根据类分析结果建立的业务模型'));
    headline.appendChild(headlineText);
    body.appendChild(headline);

    if (data.root_cause) {
      body.appendChild(note(`聚焦根源：${data.root_cause}`));
    }

    const scene = data.role_scene || {};
    if (scene.role || scene.behavior) {
      body.appendChild(el('p', 'eyebrow', 'ROLE SCENE · 角色行为场景'));
      const dl = el('dl', 'm04-role-scene');
      [
        ['角色', scene.role],
        ['动机', scene.motivation],
        ['行为模式', scene.behavior],
        ['可利用漏洞', scene.loophole],
      ].forEach(([label, value]) => {
        const box = el('div');
        box.appendChild(el('dt', '', label));
        box.appendChild(el('dd', '', value || '—'));
        dl.appendChild(box);
      });
      body.appendChild(dl);
    }

    const solution = Array.isArray(data.solution) ? data.solution : [];
    if (solution.length) {
      body.appendChild(el('p', 'eyebrow', 'SOLUTION · 解决方案'));
      body.appendChild(
        buildTable(['解决措施', '针对根源', '可观测指标'], solution, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.measure || ''));
          row.appendChild(el('td', '', item.target || ''));
          row.appendChild(el('td', '', item.indicator || ''));
          return row;
        })
      );
    }

    const monitoring = Array.isArray(data.monitoring) ? data.monitoring : [];
    if (monitoring.length) {
      body.appendChild(el('p', 'eyebrow', 'MONITORING · 监测指标'));
      body.appendChild(
        buildTable(['监测指标', '预警阈值', '数据来源'], monitoring, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.indicator || ''));
          row.appendChild(el('td', '', item.threshold || ''));
          row.appendChild(el('td', '', item.source || ''));
          return row;
        })
      );
    }

    const effects = Array.isArray(data.effects) ? data.effects : [];
    if (effects.length) {
      body.appendChild(el('p', 'eyebrow', 'EFFECT · 预期效果'));
      body.appendChild(chips(effects));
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

    if (stage === 1) container.appendChild(renderStage1(result));
    else if (stage === 2) container.appendChild(renderStage2(result));
    else if (stage === 3) container.appendChild(renderStage3(result));
    else container.appendChild(renderStage4(result));

    if (result.note) container.appendChild(el('p', 'm04-res__foot', result.note));

    if (stage < 4) {
      const next = el('button', 'btn m04-res__next', `下一步 · ${STAGE_LABELS[stage]}`);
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
        const response = await fetchJson('/api/m04/stage', {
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
    if (stage === 2 && !String(state.forms.instance_material || '').trim()) {
      toast('请先填写待分析的实例素材', true);
      return;
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m04/stage', {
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
    const dialog = $('#m04-config-dialog');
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
      const button = el('button', 'm04-preset', preset.label);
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
    $$('.m04-preset', ui.presets).forEach((button) => {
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
    ui.result.className = `m04-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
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
      const data = await fetchJson('/api/m04/config', {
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
      const data = await fetchJson('/api/m04/config/test', {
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
      state.config = await fetchJson('/api/m04/config', { headers: { Accept: 'application/json' } });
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
          toast('四个环节已完成，可导出分析报告或重置流程');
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
          const data = await fetchJson('/api/m04/sample-material');
          const value = data[target] || '';
          if (!value) return;
          state.forms[target] = value;
          const input = $(`[data-input="${target}"]`);
          if (input) input.value = value;
          debounceSave();
          toast(target === 'event_material' ? '已载入事件素材示例' : '已载入实例素材示例');
        } catch (error) {
          toast('载入示例素材失败', true);
        }
      });
    });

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
