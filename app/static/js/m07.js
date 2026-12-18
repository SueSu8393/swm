/* ==========================================================================
   m07.js — 反馈化控制工作台
   - 四步流程状态机（本地持久化）：偏离判断 → 偏离归因 → 方案重制 → 重新监测
   - 大模型配置弹窗（OpenAI 兼容）
   - 结果渲染 / JSON 复制 / CSV 与闭环报告导出
   - 药品合格率偏离算例（纯前端计算，与页面公式一致）
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m07.workbench.v1';
  const STAGE_NAMES = ['deviation', 'attribution', 'plan', 'remonitor'];
  const STAGE_LABELS = ['偏离度判断', '偏离归因', '方案重制与评价', '重新监测'];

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
    const node = $('#m07-toast');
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
    const raw = value === undefined || value === null ? '' : String(value);
    return /[",\n\r]/.test(raw) ? `"${raw.replace(/"/g, '""')}"` : raw;
  }

  function exportCsv(name, headers, rows) {
    const lines = [headers.map(csvCell).join(',')];
    rows.forEach((row) => lines.push(headers.map((key) => csvCell(row[key])).join(',')));
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`;
    downloadBlob(
      `m07-${name}-${stamp}.csv`,
      new Blob([`\ufeff${lines.join('\r\n')}`], { type: 'text/csv;charset=utf-8' })
    );
  }

  function copyText(raw) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(raw).then(
        () => toast('已复制 JSON'),
        () => fallbackCopy(raw)
      );
    }
    return fallbackCopy(raw);
  }

  function fallbackCopy(raw) {
    const area = el('textarea');
    area.value = raw;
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
    const deviation = state.results[1] && state.results[1].data;
    const attribution = state.results[2] && state.results[2].data;
    const plan = state.results[3] && state.results[3].data;

    if (stage === 1) {
      return {
        ...base,
        indicator: forms.indicator,
        target: forms.target,
        material: forms.material,
      };
    }
    if (stage === 2) {
      return {
        ...base,
        focus: forms.focus,
        material: forms.attribution_material,
        deviation_result: deviation || {},
      };
    }
    if (stage === 3) {
      return {
        ...base,
        plan_goal: forms.plan_goal,
        constraints: forms.constraints,
        criteria_focus: forms.criteria_focus,
        plan_material: forms.plan_material,
        attribution_result: attribution || {},
      };
    }
    return {
      ...base,
      monitor_plan: forms.monitor_material,
      interval: forms.interval,
      plan_result: plan || {},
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
      let total = 0;
      const deviation = state.results[1] && state.results[1].data;
      const attribution = state.results[2] && state.results[2].data;
      const plan = state.results[3] && state.results[3].data;
      const remonitor = state.results[4] && state.results[4].data;
      total += asList(deviation && deviation.measurements).length;
      total += asList(attribution && attribution.root_causes).length;
      total += asList(plan && plan.solutions).length;
      total += asList(remonitor && remonitor.comparison).length;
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
    if (stage === 1) {
      const name = data && data.indicator && data.indicator.name;
      return name ? `${name} · 偏离判断` : '偏离度判断';
    }
    if (stage === 2) return '偏离归因 · 监测侧与对策侧';
    if (stage === 3) return (data && data.selected) || '方案重制与评价';
    return (data && data.round) || '重新监测';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const head = el('div', 'm07-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));
    head.appendChild(copy);

    const meta = el('div', 'm07-res__meta');
    if (result) {
      const badge = el('span', 'm07-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m07-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm07-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm07-res__tools');

    const copyButton = el('button', 'm07-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 1) {
      const button = el('button', 'm07-res__tool', '导出偏离度 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[1];
        if (!result) return;
        exportCsv(
          'deviation',
          ['期次', '监测值', '目标值', '偏离度', '趋势'],
          asList(result.data.measurements).map((item) => ({
            期次: item.period,
            监测值: item.value,
            目标值: item.target,
            偏离度: item.deviation,
            趋势: item.trend,
          }))
        );
      });
      tools.appendChild(button);
    }

    if (stage === 3) {
      const button = el('button', 'm07-res__tool', '导出方案评价 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[3];
        if (!result) return;
        exportCsv(
          'plan',
          ['方案', '静态评价', '动态评价', '目标实现', '资源使用', '总分', '是否选中'],
          asList(result.data.matrix).map((item) => ({
            方案: item.solution,
            静态评价: item.static,
            动态评价: item.dynamic,
            目标实现: item.goal,
            资源使用: item.resource,
            总分: item.total,
            是否选中: item.solution === result.data.selected ? '选中' : '',
          }))
        );
      });
      tools.appendChild(button);
    }

    if (stage === 4) {
      const button = el('button', 'm07-res__tool', '导出监测对比 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[4];
        if (!result) return;
        exportCsv(
          'remonitor',
          ['指标', '上轮值', '本轮值', '目标值', '变化量', '状态'],
          asList(result.data.comparison).map((item) => ({
            指标: item.indicator,
            上轮值: item.before,
            本轮值: item.after,
            目标值: item.target,
            变化量: item.change,
            状态: item.status,
          }))
        );
      });
      tools.appendChild(button);

      const reportButton = el('button', 'm07-res__tool', '导出闭环报告 .md');
      reportButton.type = 'button';
      reportButton.addEventListener('click', exportReport);
      tools.appendChild(reportButton);
    }

    return tools;
  }

  function emptyResult() {
    const wrap = el('div', 'm07-result__empty');
    const icon = el('span', 'm07-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML =
      '<svg viewBox="0 0 48 48"><path d="M8 24a16 16 0 1 1 4.7 11.3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><path d="M8 36v-8h8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><circle cx="24" cy="24" r="4" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', `等待生成 · ${STAGE_LABELS[state.stage - 1]}`));
    wrap.appendChild(
      el('p', '', '配置大模型后由模型生成；未配置时自动使用内置样例数据，方便先看完整效果。')
    );
    const actions = el('div', 'm07-result__error-actions');
    const sampleAll = el('button', 'btn btn--primary', '一键载入示例结果');
    sampleAll.type = 'button';
    sampleAll.addEventListener('click', loadAllSamples);
    actions.appendChild(sampleAll);
    wrap.appendChild(actions);
    return wrap;
  }

  function loadingResult() {
    const wrap = el('div', 'm07-result__loading');
    wrap.appendChild(el('span', 'm07-spinner'));
    wrap.appendChild(el('strong', '', state.config && state.config.configured ? '大模型生成中…' : '正在准备样例数据…'));
    wrap.appendChild(el('p', '', '通常需要 5–40 秒；模型输出会做 JSON 结构校验后再展示。'));
    return wrap;
  }

  function errorResult(stage) {
    const message = state.errors[stage] || '未知错误';
    const wrap = el('div', 'm07-result__error');
    const icon = el('span', 'm07-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '!';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', '本环节没有完成'));
    wrap.appendChild(el('p', '', message));
    const actions = el('div', 'm07-result__error-actions');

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
    const wrap = el('div', 'm07-table-wrap');
    const table = el('table', 'm07-table');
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

  function note(content) {
    return el('p', 'm07-res__note', content);
  }

  function eyebrow(content) {
    return el('p', 'eyebrow', content);
  }

  function kvGrid(items) {
    const grid = el('div', 'm07-kv-grid');
    items.forEach(([label, value]) => {
      const box = el('div', 'm07-kv');
      box.appendChild(el('span', '', label));
      box.appendChild(el('b', '', value || '—'));
      grid.appendChild(box);
    });
    return grid;
  }

  function sectionTitle(title, en) {
    const head = el('div', 'm07-res__subhead');
    head.appendChild(el('p', 'eyebrow', en));
    head.appendChild(el('h4', '', title));
    return head;
  }

  function statusTag(value, kind) {
    return el('span', `m07-tag ${kind}`, value);
  }

  /* ----------------------------------------------------------------------
     Stage 1 · 偏离度判断
     ---------------------------------------------------------------------- */
  function renderDeviation(result) {
    const data = result.data || {};
    const body = el('div', 'm07-res__body');
    const indicator = data.indicator || {};
    const summary = data.summary || {};
    const judgement = data.judgement || {};
    const forecast = data.forecast || {};

    const kpis = el('div', 'm07-kpis');
    [
      ['累计或当期值', summary.value || '—', 'VALUE'],
      ['偏离度', summary.deviation || '—', 'DEVIATION'],
      ['偏离趋势', forecast.value || '—', 'FORECAST'],
    ].forEach(([label, value, en]) => {
      const card = el('div', 'm07-kpi');
      card.appendChild(el('span', '', label));
      card.appendChild(el('strong', '', String(value)));
      card.appendChild(el('em', '', en));
      kpis.appendChild(card);
    });
    body.appendChild(kpis);

    const verdictClass = judgement.state === '偏离' ? 'm07-verdict--rework' : '';
    const verdict = el('div', `m07-verdict ${verdictClass}`);
    verdict.appendChild(el('span', 'm07-verdict__mark', judgement.state === '偏离' ? '!' : '✓'));
    const verdictCopy = el('div');
    verdictCopy.appendChild(
      el('strong', '', `判定：${judgement.state || '—'} · ${judgement.direction || ''} · ${judgement.severity || ''}`)
    );
    verdictCopy.appendChild(el('span', '', summary.verdict || ''));
    verdict.appendChild(verdictCopy);
    body.appendChild(verdict);

    body.appendChild(sectionTitle('指标口径', 'INDICATOR'));
    body.appendChild(
      kvGrid([
        ['指标', indicator.name],
        ['符号 / 单位', [indicator.symbol, indicator.unit].filter(Boolean).join(' / ')],
        ['计算口径', indicator.formula],
        ['目标值', indicator.target || summary.target],
        ['问题值 / 基线', indicator.problem],
        ['目标出处', indicator.source],
      ])
    );

    body.appendChild(sectionTitle('历史监测与偏离', 'MEASUREMENTS'));
    body.appendChild(
      buildTable(['期次', '监测值', '目标值', '偏离度', '趋势'], asList(data.measurements), (item) => {
        const row = el('tr');
        row.appendChild(el('td', '', item.period));
        row.appendChild(el('td', '', item.value));
        row.appendChild(el('td', '', item.target));
        const dev = el('td', '', item.deviation);
        dev.style.color = text(item.deviation).startsWith('-') ? 'var(--amber)' : 'var(--green)';
        row.appendChild(dev);
        row.appendChild(el('td', '', item.trend));
        return row;
      })
    );

    if (forecast.value || forecast.note) {
      body.appendChild(sectionTitle('趋势预测', 'FORECAST'));
      body.appendChild(
        kvGrid([
          ['预测期', forecast.period],
          ['预测值', forecast.value],
          ['预测偏离', forecast.deviation],
          ['预测方法', forecast.method],
        ])
      );
      if (forecast.note) body.appendChild(note(forecast.note));
    }

    if (judgement.basis) body.appendChild(note(`判定依据：${judgement.basis}`));
    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  /* ----------------------------------------------------------------------
     Stage 2 · 偏离归因
     ---------------------------------------------------------------------- */
  function renderAttribution(result) {
    const data = result.data || {};
    const body = el('div', 'm07-res__body');
    const monitor = data.monitor || {};
    const policy = data.policy || {};

    const checks = asList(monitor.checks);
    const abnormal = checks.filter((item) => item.judgement === '异常').length;
    const suspicious = checks.filter((item) => item.judgement === '存疑').length;
    const warn = abnormal > 0 || suspicious > 0;
    const verdict = el('div', `m07-verdict ${warn ? 'm07-verdict--rework' : ''}`);
    verdict.appendChild(el('span', 'm07-verdict__mark', warn ? '!' : '✓'));
    const copy = el('div');
    const verdictTitle = abnormal
      ? `监测侧存在 ${abnormal} 项异常`
      : suspicious
        ? `监测侧核查完成 · ${suspicious} 项存疑`
        : '监测侧数据基本可信';
    copy.appendChild(el('strong', '', verdictTitle));
    copy.appendChild(el('span', '', monitor.verdict || ''));
    verdict.appendChild(copy);
    body.appendChild(verdict);

    if (checks.length) {
      body.appendChild(sectionTitle('监测侧核查', 'MONITOR SIDE'));
      body.appendChild(
        buildTable(['核查项', '核查发现', '判定'], checks, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.item));
          row.appendChild(el('td', '', item.found));
          const tag = el('td');
          const kind =
            item.judgement === '通过'
              ? 'm07-tag--cyan'
              : item.judgement === '存疑'
                ? 'm07-tag--gold'
                : '';
          tag.appendChild(statusTag(item.judgement, kind));
          row.appendChild(tag);
          return row;
        })
      );
    }

    if (asList(data.sources).length) {
      body.appendChild(sectionTitle('多源比对', 'MULTI-SOURCE'));
      body.appendChild(
        buildTable(['数据来源', '数值', '是否一致', '说明'], data.sources, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.source));
          row.appendChild(el('td', '', item.value));
          const match = el('td');
          match.appendChild(
            statusTag(item.match ? '一致' : '不一致', item.match ? 'm07-tag--cyan' : 'm07-tag--gold')
          );
          row.appendChild(match);
          row.appendChild(el('td', '', item.note));
          return row;
        })
      );
    }

    body.appendChild(sectionTitle('对策侧评估', 'POLICY SIDE'));
    if (policy.verdict) body.appendChild(note(policy.verdict));
    if (asList(policy.causes).length) {
      body.appendChild(
        buildTable(['原因', '证据', '影响程度'], policy.causes, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.cause));
          row.appendChild(el('td', '', item.evidence));
          const level = el('td');
          level.appendChild(
            statusTag(item.level, item.level === '高' ? 'm07-tag--gold' : '')
          );
          row.appendChild(level);
          return row;
        })
      );
    }

    if (asList(data.root_causes).length) {
      body.appendChild(sectionTitle('根因清单', 'ROOT CAUSES'));
      body.appendChild(
        buildTable(['根因', '侧别', '证据', '责任角色'], data.root_causes, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.cause));
          const side = el('td');
          side.appendChild(
            statusTag(item.side, item.side === '监测侧' ? 'm07-tag--gold' : 'm07-tag--cyan')
          );
          row.appendChild(side);
          row.appendChild(el('td', '', item.evidence));
          row.appendChild(el('td', '', item.responsibility));
          return row;
        })
      );
    }

    if (asList(data.roles).length) {
      body.appendChild(sectionTitle('角色与动作', 'ROLES'));
      body.appendChild(
        kvGrid(data.roles.map((item) => [item.role, item.action]))
      );
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  /* ----------------------------------------------------------------------
     Stage 3 · 方案重制与评价
     ---------------------------------------------------------------------- */
  function renderPlan(result) {
    const data = result.data || {};
    const body = el('div', 'm07-res__body');
    const selected = data.selected || '';
    const decision = data.decision || {};

    if (data.problem) {
      body.appendChild(sectionTitle('要解决的问题', 'PROBLEM'));
      body.appendChild(note(data.problem));
    }

    asList(data.solutions).forEach((solution) => {
      const card = el('article', 'm07-ind-group');
      const head = el('div', 'm07-ind-group__head');
      const copy = el('div');
      copy.appendChild(el('h5', '', solution.name));
      if (solution.owner) copy.appendChild(el('p', '', `执行：${solution.owner}`));
      head.appendChild(copy);
      if (solution.name === selected) {
        head.appendChild(el('span', 'm07-tag m07-tag--gold', '选中方案'));
      }
      card.appendChild(head);
      if (asList(solution.measures).length) {
        const list = el('ul', 'm07-res__list');
        solution.measures.forEach((measure) => list.appendChild(el('li', '', measure)));
        card.appendChild(list);
      }
      const meta = el('div', 'm07-kv-grid');
      [
        ['所需资源', solution.resources],
        ['主要风险', solution.risk],
      ].forEach(([label, value]) => {
        if (!value) return;
        const box = el('div', 'm07-kv');
        box.appendChild(el('span', '', label));
        box.appendChild(el('b', '', value));
        meta.appendChild(box);
      });
      if (meta.children.length) card.appendChild(meta);
      body.appendChild(card);
    });

    if (asList(data.criteria).length) {
      body.appendChild(sectionTitle('评价准则', 'CRITERIA'));
      body.appendChild(
        buildTable(['准则', '维度', '权重', '评价依据'], data.criteria, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.name));
          const dimension = el('td');
          dimension.appendChild(
            statusTag(item.dimension, item.dimension === '动态' ? 'm07-tag--gold' : 'm07-tag--cyan')
          );
          row.appendChild(dimension);
          row.appendChild(el('td', '', item.weight));
          row.appendChild(el('td', '', item.basis));
          return row;
        })
      );
    }

    if (asList(data.matrix).length) {
      body.appendChild(sectionTitle('最优化评价矩阵', 'MATRIX'));
      body.appendChild(
        buildTable(
          ['方案', '静态评价', '动态评价', '目标实现', '资源使用', '总分'],
          data.matrix,
          (item) => {
            const row = el('tr');
            if (item.solution === selected) row.classList.add('is-selected');
            row.appendChild(el('td', '', item.solution));
            row.appendChild(el('td', '', item.static));
            row.appendChild(el('td', '', item.dynamic));
            row.appendChild(el('td', '', item.goal));
            row.appendChild(el('td', '', item.resource));
            const total = el('td', '', item.total);
            total.style.fontWeight = '700';
            total.style.color = 'var(--cyan-soft)';
            row.appendChild(total);
            return row;
          }
        )
      );
    }

    if (selected) {
      const verdict = el('div', 'm07-verdict');
      verdict.appendChild(el('span', 'm07-verdict__mark', '✓'));
      const copy = el('div');
      copy.appendChild(el('strong', '', `选中：${selected}`));
      copy.appendChild(el('span', '', data.reason || ''));
      verdict.appendChild(copy);
      body.appendChild(verdict);
    }

    if (decision.leader || decision.executor || decision.supervision || decision.timeline) {
      body.appendChild(sectionTitle('领导决策与执行', 'DECISION'));
      body.appendChild(
        kvGrid([
          ['决策领导', decision.leader],
          ['执行部门', decision.executor],
          ['监督方式', decision.supervision],
          ['时间安排', decision.timeline],
        ])
      );
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  /* ----------------------------------------------------------------------
     Stage 4 · 重新监测
     ---------------------------------------------------------------------- */
  function renderRemonitor(result) {
    const data = result.data || {};
    const body = el('div', 'm07-res__body');
    const status = data.status || {};
    const keep = status.decision === '保持';

    const verdict = el('div', `m07-verdict ${keep ? '' : 'm07-verdict--rework'}`);
    verdict.appendChild(el('span', 'm07-verdict__mark', keep ? '✓' : '!'));
    const copy = el('div');
    copy.appendChild(el('strong', '', `对策：${status.decision || '—'} · 当前偏离 ${status.deviation || '—'}`));
    copy.appendChild(el('span', '', status.verdict || ''));
    verdict.appendChild(copy);
    body.appendChild(verdict);

    if (asList(data.comparison).length) {
      body.appendChild(sectionTitle('前后对比', 'BEFORE / AFTER'));
      body.appendChild(
        buildTable(
          ['指标', '上轮值', '本轮值', '目标值', '变化量', '状态'],
          data.comparison,
          (item) => {
            const row = el('tr');
            row.appendChild(el('td', '', item.indicator));
            row.appendChild(el('td', '', item.before));
            row.appendChild(el('td', '', item.after));
            row.appendChild(el('td', '', item.target));
            row.appendChild(el('td', '', item.change));
            const stateCell = el('td');
            stateCell.appendChild(
              statusTag(
                item.status,
                item.status === '达标' ? 'm07-tag--cyan' : item.status === '接近' ? 'm07-tag--gold' : ''
              )
            );
            row.appendChild(stateCell);
            return row;
          }
        )
      );
    }

    if (status.basis) body.appendChild(note(`判定依据：${status.basis}`));

    if (asList(data.signals).length) {
      body.appendChild(sectionTitle('新信号与处置', 'SIGNALS'));
      body.appendChild(
        buildTable(['信号', '处置方式'], data.signals, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.signal));
          row.appendChild(el('td', '', item.handling));
          return row;
        })
      );
    }

    const loop = data.loop || {};
    if (loop.keep || loop.correct || loop.next_round) {
      body.appendChild(sectionTitle('闭环结论', 'NEXT LOOP'));
      body.appendChild(
        kvGrid([
          ['接近目标 · 保持', loop.keep],
          ['重新偏离 · 纠正', loop.correct],
          ['下一轮监测', loop.next_round],
        ])
      );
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

    if (stage === 1) container.appendChild(renderDeviation(result));
    else if (stage === 2) container.appendChild(renderAttribution(result));
    else if (stage === 3) container.appendChild(renderPlan(result));
    else container.appendChild(renderRemonitor(result));

    if (result.note) container.appendChild(el('p', 'm07-res__foot', result.note));

    if (stage < 4) {
      const next = el('button', 'btn m07-res__next', `下一步 · ${STAGE_LABELS[stage]}`);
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
    const deviation = state.results[1] && state.results[1].data;
    const attribution = state.results[2] && state.results[2].data;
    const plan = state.results[3] && state.results[3].data;
    const remonitor = state.results[4] && state.results[4].data;
    const domain = (deviation && deviation.scenario) || state.forms.domain || '未指定领域';
    const lines = [
      `# 反馈化控制闭环报告 · ${domain}`,
      '',
      `- 任务范式：${(deviation && deviation.task) || state.forms.task || '—'}`,
      `- 生成时间：${new Date().toLocaleString('zh-CN')}`,
      '- 方法：反馈化控制（偏离判断 → 偏离归因 → 方案重制 → 重新监测）',
      '',
    ];

    if (deviation) {
      const indicator = deviation.indicator || {};
      const summary = deviation.summary || {};
      const judgement = deviation.judgement || {};
      const forecast = deviation.forecast || {};
      lines.push('## 一、偏离度判断', '');
      lines.push(`- 主指标：${indicator.name || '—'}（${indicator.formula || '—'}）`);
      lines.push(`- 目标值：${indicator.target || summary.target || '—'}`);
      lines.push(`- 累计 / 当期值：${summary.value || '—'}`);
      lines.push(`- 偏离度：${summary.deviation || '—'}；相对偏离：${summary.relative || '—'}`);
      lines.push(`- 判定：${judgement.state || '—'} · ${judgement.direction || '—'} · ${judgement.severity || '—'}`);
      lines.push(`- 趋势预测：${forecast.period || '—'} ${forecast.value || '—'}（${forecast.deviation || '—'}）`);
      lines.push('');
      if (asList(deviation.measurements).length) {
        lines.push(
          reportTable(
            ['期次', '监测值', '目标值', '偏离度', '趋势'],
            deviation.measurements.map((item) => ({
              期次: item.period,
              监测值: item.value,
              目标值: item.target,
              偏离度: item.deviation,
              趋势: item.trend,
            }))
          ),
          ''
        );
      }
      if (judgement.basis) lines.push(`> 判定依据：${judgement.basis}`, '');
      if (deviation.conclusion) lines.push(`> ${deviation.conclusion}`, '');
    }

    if (attribution) {
      const monitor = attribution.monitor || {};
      const policy = attribution.policy || {};
      lines.push('## 二、偏离归因', '');
      lines.push(`- 监测侧：${monitor.verdict || '—'}`);
      lines.push(`- 对策侧：${policy.verdict || '—'}`);
      lines.push('');
      if (asList(attribution.root_causes).length) {
        lines.push(
          reportTable(
            ['根因', '侧别', '证据', '责任角色'],
            attribution.root_causes.map((item) => ({
              根因: item.cause,
              侧别: item.side,
              证据: item.evidence,
              责任角色: item.responsibility,
            }))
          ),
          ''
        );
      }
      if (attribution.conclusion) lines.push(`> ${attribution.conclusion}`, '');
    }

    if (plan) {
      lines.push('## 三、方案重制与评价', '');
      if (plan.problem) lines.push(`问题：${plan.problem}`, '');
      asList(plan.solutions).forEach((solution) => {
        lines.push(`### ${solution.name}`, '');
        lines.push(`- 执行：${solution.owner || '—'}`);
        asList(solution.measures).forEach((measure) => lines.push(`- 措施：${measure}`));
        lines.push(`- 资源：${solution.resources || '—'}`);
        lines.push(`- 风险：${solution.risk || '—'}`, '');
      });
      if (asList(plan.matrix).length) {
        lines.push(
          reportTable(
            ['方案', '静态评价', '动态评价', '目标实现', '资源使用', '总分'],
            plan.matrix.map((item) => ({
              方案: item.solution,
              静态评价: item.static,
              动态评价: item.dynamic,
              目标实现: item.goal,
              资源使用: item.resource,
              总分: item.total,
            }))
          ),
          ''
        );
      }
      if (plan.selected) lines.push(`**选中方案：${plan.selected}**`, '', `> ${plan.reason || ''}`, '');
      if (plan.conclusion) lines.push(`> ${plan.conclusion}`, '');
    }

    if (remonitor) {
      const status = remonitor.status || {};
      lines.push('## 四、重新监测', '');
      lines.push(`- 轮次：${remonitor.round || '—'}`);
      lines.push(`- 判定：${status.verdict || '—'}`);
      lines.push(`- 当前偏离：${status.deviation || '—'}`);
      lines.push(`- 对策：${status.decision || '—'}`);
      lines.push('');
      if (asList(remonitor.comparison).length) {
        lines.push(
          reportTable(
            ['指标', '上轮值', '本轮值', '目标值', '变化量', '状态'],
            remonitor.comparison.map((item) => ({
              指标: item.indicator,
              上轮值: item.before,
              本轮值: item.after,
              目标值: item.target,
              变化量: item.change,
              状态: item.status,
            }))
          ),
          ''
        );
      }
      if (status.basis) lines.push(`> 判定依据：${status.basis}`, '');
      if (remonitor.conclusion) lines.push(`> ${remonitor.conclusion}`, '');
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
      `m07-report-${stamp}.md`,
      new Blob([`\ufeff${buildReport()}`], { type: 'text/markdown;charset=utf-8' })
    );
    toast('已导出闭环报告');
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
        const response = await fetchJson('/api/m07/stage', {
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
      toast('请先填写监测素材', true);
      return;
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m07/stage', {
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
     药品合格率偏离算例
     ---------------------------------------------------------------------- */
  function initCalculator() {
    const root = $('[data-calculator]');
    if (!root) return;

    const years = [
      ['2016', 'r2016', 300],
      ['2017', 'r2017', 310],
      ['2018', 'r2018', 305],
      ['2019', 'r2019', 301],
      ['2020E（预测）', 'r2020', 300],
    ];

    const read = (key) => Number(root.querySelector(`[data-calc="${key}"]`).value);

    function setText(key, value) {
      const node = root.querySelector(`[data-calc-value="${key}"]`);
      if (node) node.textContent = value;
    }

    function setOut(key, value) {
      const node = root.querySelector(`[data-calc="${key}"]`);
      if (node) node.textContent = value;
    }

    function severityOf(deviation, target) {
      if (deviation >= 0) return '达标';
      if (Math.abs(deviation) / target >= 0.08) return '重度';
      if (Math.abs(deviation) / target >= 0.03) return '中度';
      return '轻度';
    }

    function judge(deviation) {
      if (deviation >= 0) return '达标';
      if (deviation > -2) return '接近';
      return '偏离';
    }

    function update() {
      const target = read('target');
      setText('target', target);

      const rows = years.map(([label, key, volume]) => {
        const rate = read(key);
        setText(key, rate);
        const pass = Math.round((volume * rate) / 100);
        return { label, key, volume, rate, pass };
      });

      const actual = rows.filter((row) => row.key !== 'r2020');
      const totalVolume = actual.reduce((sum, row) => sum + row.volume, 0);
      const totalPass = actual.reduce((sum, row) => sum + row.pass, 0);
      const aggregate = totalVolume > 0 ? (totalPass / totalVolume) * 100 : 0;
      const deviation = aggregate - target;
      const relative = target > 0 ? (deviation / target) * 100 : 0;
      const forecastRow = rows[rows.length - 1];
      const trend = forecastRow.rate - target;
      const severity = severityOf(deviation, target);

      const kpi = root.querySelector('[data-calc="agg"]');
      if (kpi) {
        kpi.textContent = '';
        kpi.appendChild(document.createTextNode(aggregate.toFixed(1)));
        kpi.appendChild(el('em', '', '%'));
      }
      setOut('dev', `${deviation >= 0 ? '+' : ''}${deviation.toFixed(1)} pp`);
      setOut('rel', `${relative >= 0 ? '+' : ''}${relative.toFixed(1)}%`);
      setOut('trend', `${trend >= 0 ? '+' : ''}${trend.toFixed(1)} pp`);
      setOut('severity', severity);
      setOut(
        'verdict',
        deviation >= 0
          ? `达到目标，累计合格率高于目标 ${deviation.toFixed(1)} 个百分点`
          : `低于目标 ${Math.abs(deviation).toFixed(1)} 个百分点，处于${severity}偏离状态`
      );
      setOut(
        'foot',
        `示例口径：目标 ${target}%，2016—2019 年累计抽检 ${totalVolume} 批次、合格 ${totalPass} 批次，` +
          `累计合格率 ${aggregate.toFixed(1)}%（文档取整为 ${Math.round(aggregate)}%），与目标相差 ${deviation.toFixed(1)} 个百分点；` +
          `2020 年预测 ${forecastRow.rate}%，预测偏离 ${trend.toFixed(1)} 个百分点。`
      );

      const bars = root.querySelector('[data-calc="bars"]');
      if (bars) {
        bars.textContent = '';
        rows.forEach((row) => {
          const bar = el('div', 'm07-bar');
          bar.appendChild(el('span', 'm07-bar__label', row.label));
          const track = el('span', 'm07-bar__track');
          const fill = el('span', `m07-bar__fill${row.rate < target ? ' m07-bar__fill--warn' : ''}`);
          fill.style.width = `${Math.max(0, Math.min(100, row.rate))}%`;
          track.appendChild(fill);
          bar.appendChild(track);
          const delta = row.rate - target;
          bar.appendChild(
            el(
              'span',
              'm07-bar__value',
              `${row.rate}% ${delta >= 0 ? '+' : ''}${delta.toFixed(0)}pp`
            )
          );
          bars.appendChild(bar);
        });
      }

      const tbody = root.querySelector('[data-calc="rows"]');
      if (tbody) {
        tbody.textContent = '';
        rows.forEach((row) => {
          const delta = row.rate - target;
          const status = judge(delta);
          const tr = el('tr');
          tr.appendChild(el('td', '', row.label));
          tr.appendChild(el('td', '', row.volume));
          tr.appendChild(el('td', '', `${row.rate}%`));
          tr.appendChild(el('td', '', `${target}%`));
          tr.appendChild(el('td', '', `${delta >= 0 ? '+' : ''}${delta.toFixed(1)} pp`));
          const tag = el('td');
          tag.appendChild(
            statusTag(status, status === '达标' ? 'm07-tag--cyan' : status === '接近' ? 'm07-tag--gold' : '')
          );
          tr.appendChild(tag);
          tbody.appendChild(tr);
        });
      }
    }

    $$('input[type="range"]', root).forEach((input) => input.addEventListener('input', update));
    update();
  }

  /* ----------------------------------------------------------------------
     大模型配置
     ---------------------------------------------------------------------- */
  function dialogElements() {
    const dialog = $('#m07-config-dialog');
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
      const button = el('button', 'm07-preset', preset.label);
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
    $$('.m07-preset', ui.presets).forEach((button) => {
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
    ui.result.className = `m07-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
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
      const data = await fetchJson('/api/m07/config', {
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
      const data = await fetchJson('/api/m07/config/test', {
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
      state.config = await fetchJson('/api/m07/config', { headers: { Accept: 'application/json' } });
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
          toast('四个步骤已完成，可导出闭环报告或重置流程');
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
          const data = await fetchJson('/api/m07/sample-material');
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
