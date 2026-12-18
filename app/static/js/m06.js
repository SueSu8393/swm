/* ==========================================================================
   m06.js — 结构化表达工作台
   - 四环节流程状态机（本地持久化）
   - 大模型配置弹窗（OpenAI 兼容）
   - 结果渲染 / JSON 复制 / CSV 与 Markdown 导出
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m06.workbench.v1';
  const STAGE_NAMES = ['requirement', 'template', 'content', 'command'];
  const STAGE_LABELS = ['需求与资源', '模板设计', '内容与赋值', '指令设计'];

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
    const node = $('#m06-toast');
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

  function stamp() {
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`;
  }

  function csvCell(value) {
    const text = value === undefined || value === null ? '' : String(value);
    return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  }

  function exportCsv(name, headers, rows) {
    const lines = [headers.map(csvCell).join(',')];
    rows.forEach((row) => lines.push(headers.map((key) => csvCell(row[key])).join(',')));
    downloadBlob(
      `m06-${name}-${stamp()}.csv`,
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
    const template = state.results[2] && state.results[2].data;
    const content = state.results[3] && state.results[3].data;

    if (stage === 1) {
      return {
        ...base,
        material: forms.material,
        info_type: forms.info_type,
        audience: forms.audience,
      };
    }
    if (stage === 2) {
      return {
        ...base,
        genre: forms.genre,
        symbols: forms.symbols,
        form_role: forms.form_role,
        granularity: forms.granularity,
        format_note: forms.format_note,
        template_hint: forms.template_hint,
        requirement_result: requirement || {},
      };
    }
    if (stage === 3) {
      return {
        ...base,
        document_title: forms.document_title,
        entity_material: forms.entity_material,
        binding_note: forms.binding_note,
        template_result: template || {},
      };
    }
    return {
      ...base,
      command_level: forms.command_level,
      language: forms.language,
      command_goal: forms.command_goal,
      content_result: content || {},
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
      const content = state.results[3] && state.results[3].data;
      const template = state.results[2] && state.results[2].data;
      let value = 0;
      if (content) {
        value = (content.entities || []).length;
      } else if (template) {
        value = (template.outline || []).length;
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
    if (stage === 1) return (data && data.scenario) || '表达需求与资源匹配';
    if (stage === 2) return (data && data.template_name) || '模板设计';
    if (stage === 3) return (data && data.document_title) || '内容与本体赋值';
    return (data && data.command_name) || '指令设计';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const head = el('div', 'm06-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));
    head.appendChild(copy);

    const meta = el('div', 'm06-res__meta');
    if (result) {
      const badge = el('span', 'm06-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m06-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm06-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm06-res__tools');

    const copyButton = el('button', 'm06-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 1) {
      const button = el('button', 'm06-res__tool', '导出资源匹配 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[1];
        if (!result) return;
        const headers = ['资源类型', '预置资源', '是否命中', '说明'];
        const rows = (result.data.resource_match || []).map((item) => ({
          资源类型: item.resource,
          预置资源: item.name,
          是否命中: item.hit ? '命中' : '缺口',
          说明: item.note,
        }));
        exportCsv('resource-match', headers, rows);
      });
      tools.appendChild(button);
    }

    if (stage === 3) {
      const button = el('button', 'm06-res__tool', '导出实体绑定 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[3];
        if (!result) return;
        const headers = ['占位', '赋值', '本体', '来源'];
        const rows = (result.data.entities || []).map((item) => ({
          占位: item.placeholder,
          赋值: item.value,
          本体: item.ontology,
          来源: item.source,
        }));
        exportCsv('entity-binding', headers, rows);
      });
      tools.appendChild(button);
    }

    if (stage === 4) {
      const button = el('button', 'm06-res__tool', '导出表达报告 .md');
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
    const requirement = state.results[1] && state.results[1].data;
    const template = state.results[2] && state.results[2].data;
    const content = state.results[3] && state.results[3].data;
    const command = state.results[4] && state.results[4].data;
    const scenario = (requirement && requirement.scenario) || state.forms.domain || '未指定场景';
    const lines = [
      `# 结构化表达报告 · ${scenario}`,
      '',
      `- 任务范式：${(requirement && requirement.task) || state.forms.task || '—'}`,
      `- 生成时间：${new Date().toLocaleString('zh-CN')}`,
      '- 方法：结构化表达（需求与资源 → 模板设计 → 内容与赋值 → 指令设计）',
      '',
    ];

    if (requirement) {
      lines.push('## 一、表达需求与资源匹配', '');
      lines.push(`- 信息类型：${(requirement.information_types || []).map((item) => item.type).join('、') || '—'}`);
      lines.push(`- 传递对象：${(requirement.audiences || []).map((item) => `${item.target}（${item.role}）`).join('；') || '—'}`, '');
      if ((requirement.information_types || []).length) {
        lines.push(
          reportTable(
            ['信息类型', '要解决的问题', '具体产物'],
            requirement.information_types.map((item) => ({
              信息类型: item.type,
              要解决的问题: item.purpose,
              具体产物: item.example,
            }))
          ),
          ''
        );
      }
      if ((requirement.needs || []).length) {
        lines.push(
          reportTable(
            ['需求维度', '具体要求'],
            requirement.needs.map((item) => ({ 需求维度: item.dimension, 具体要求: item.need }))
          ),
          ''
        );
      }
      if ((requirement.resource_match || []).length) {
        lines.push(
          reportTable(
            ['资源类型', '预置资源', '是否命中', '说明'],
            requirement.resource_match.map((item) => ({
              资源类型: item.resource,
              预置资源: item.name,
              是否命中: item.hit ? '命中' : '缺口',
              说明: item.note,
            }))
          ),
          ''
        );
      }
      lines.push(`- 结论：${requirement.decision || '—'}`, '');
      if (requirement.conclusion) lines.push(`> ${requirement.conclusion}`, '');
    }

    if (template) {
      lines.push('## 二、模板设计', '', `### ${template.template_name || '模板'}`, '');
      lines.push(`- 体裁：${template.genre || '—'}`);
      lines.push(`- 符号：${(template.symbols || []).map((item) => item.kind).join('、') || '—'}`);
      const form = template.form || {};
      lines.push(`- 形态：作用 ${form.role || '—'}；粒度 ${form.granularity || '—'}`);
      if (form.format) lines.push(`- 格式：${form.format}`);
      lines.push('');
      if ((template.outline || []).length) {
        lines.push(
          reportTable(
            ['部位 / 章节', '作用', '需要赋值的内容'],
            template.outline.map((item) => ({
              '部位 / 章节': item.section,
              作用: item.purpose,
              需要赋值的内容: item.binding,
            }))
          ),
          ''
        );
      }
      if (template.conclusion) lines.push(`> ${template.conclusion}`, '');
    }

    if (content) {
      lines.push('## 三、内容与本体赋值', '', `### ${content.document_title || '成品'}`, '');
      if ((content.entities || []).length) {
        lines.push(
          reportTable(
            ['占位', '赋值', '本体', '来源'],
            content.entities.map((item) => ({
              占位: item.placeholder,
              赋值: item.value,
              本体: item.ontology,
              来源: item.source,
            }))
          ),
          ''
        );
      }
      (content.paragraphs || []).forEach((item) => {
        if (item.heading) lines.push(`#### ${item.heading}`, '');
        lines.push(item.text || '', '');
      });
      const footer = content.footer || {};
      if (footer.issuer || footer.date) {
        lines.push(`落款：${footer.issuer || '—'}　${footer.date || '—'}`, '');
      }
      if (content.conclusion) lines.push(`> ${content.conclusion}`, '');
    }

    if (command) {
      lines.push('## 四、指令设计', '', `### ${command.command_name || '指令'}`, '');
      const format = command.format || {};
      lines.push(`- 等级：${command.level || '—'}；语言：${command.language || '—'}；功能：${command.function || '—'}`);
      lines.push(`- 操作码：${format.opcode || '—'}；寻址方式：${format.addressing || '—'}`);
      if ((format.operands || []).length) lines.push(`- 操作数：${format.operands.join('、')}`);
      lines.push('');
      if ((command.io || []).length) {
        lines.push(
          reportTable(
            ['字段', '类型', '方向'],
            command.io.map((item) => ({ 字段: item.name, 类型: item.type, 方向: item.direction }))
          ),
          ''
        );
      }
      if ((command.tests || []).length) {
        lines.push(
          reportTable(
            ['测试场景', '预期结果'],
            command.tests.map((item) => ({ 测试场景: item.case, 预期结果: item.expect }))
          ),
          ''
        );
      }
      if (command.conclusion) lines.push(`> ${command.conclusion}`, '');
    }

    if (lines.length === 6) {
      lines.push('工作台尚未生成任何结果，请先完成四个环节。', '');
    }
    return lines.join('\n');
  }

  function exportReport() {
    downloadBlob(
      `m06-report-${stamp()}.md`,
      new Blob([`\ufeff${buildReport()}`], { type: 'text/markdown;charset=utf-8' })
    );
    toast('已导出表达报告');
  }

  function emptyResult() {
    const wrap = el('div', 'm06-result__empty');
    const icon = el('span', 'm06-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML =
      '<svg viewBox="0 0 48 48"><path d="M10 10h20l8 8v20H10z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M30 10v8h8M16 24h16M16 30h12" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', `等待生成 · ${STAGE_LABELS[state.stage - 1]}`));
    wrap.appendChild(
      el(
        'p',
        '',
        '配置大模型后由模型生成；未配置时自动使用内置案例数据，方便先看完整效果。'
      )
    );
    const actions = el('div', 'm06-result__error-actions');
    const sampleAll = el('button', 'btn btn--primary', '一键载入示例结果');
    sampleAll.type = 'button';
    sampleAll.addEventListener('click', loadAllSamples);
    actions.appendChild(sampleAll);
    wrap.appendChild(actions);
    return wrap;
  }

  function loadingResult() {
    const wrap = el('div', 'm06-result__loading');
    wrap.appendChild(el('span', 'm06-spinner'));
    wrap.appendChild(el('strong', '', state.config && state.config.configured ? '大模型生成中…' : '正在准备样例数据…'));
    wrap.appendChild(el('p', '', '通常需要 5–30 秒；模型输出会做 JSON 结构校验后再展示。'));
    return wrap;
  }

  function errorResult(stage) {
    const message = state.errors[stage] || '未知错误';
    const wrap = el('div', 'm06-result__error');
    const icon = el('span', 'm06-result__icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '!';
    wrap.appendChild(icon);
    wrap.appendChild(el('strong', '', '本环节没有完成'));
    wrap.appendChild(el('p', '', message));
    const actions = el('div', 'm06-result__error-actions');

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
    const wrap = el('div', 'm06-table-wrap');
    const table = el('table', 'm06-table');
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
    const list = el('ul', 'm06-theme__chips');
    items.forEach((item) => list.appendChild(el('li', '', item)));
    return list;
  }

  function note(text) {
    return el('p', 'm06-res__note', text);
  }

  function renderStage1(result) {
    const data = result.data || {};
    const body = el('div', 'm06-res__body');

    const hits = (data.resource_match || []).filter((item) => item.hit);
    const kpis = el('div', 'm06-kpis');
    [
      ['信息类型', (data.information_types || []).length, 'INFORMATION'],
      ['传递对象', (data.audiences || []).length, 'AUDIENCE'],
      ['命中资源', hits.length, 'HIT'],
    ].forEach(([label, value, en]) => {
      const card = el('div', 'm06-kpi');
      card.appendChild(el('span', '', label));
      card.appendChild(el('strong', '', String(value)));
      card.appendChild(el('em', '', en));
      kpis.appendChild(card);
    });
    body.appendChild(kpis);

    const audiences = Array.isArray(data.audiences) ? data.audiences : [];
    if (audiences.length) {
      body.appendChild(el('p', 'eyebrow', 'AUDIENCE · 信息传递对象'));
      const grid = el('div', 'm06-audience');
      audiences.forEach((item) => {
        const card = el('article', 'm06-audience__card');
        const top = el('div', 'm06-audience__top');
        top.appendChild(el('span', `m06-audience__target ${item.target === '机' ? 'is-machine' : ''}`, item.target || '人'));
        top.appendChild(el('strong', '', item.role || ''));
        card.appendChild(top);
        if (item.channel) card.appendChild(el('p', '', `通道 · ${item.channel}`));
        grid.appendChild(card);
      });
      body.appendChild(grid);
    }

    const types = Array.isArray(data.information_types) ? data.information_types : [];
    if (types.length) {
      body.appendChild(el('p', 'eyebrow', 'INFORMATION · 要输出的信息'));
      const grid = el('div', 'm06-info-types');
      types.forEach((item) => {
        const card = el('article', 'm06-info-type');
        card.appendChild(el('b', '', item.type || '信息'));
        card.appendChild(el('p', '', item.purpose || ''));
        if (item.example) card.appendChild(el('em', '', item.example));
        grid.appendChild(card);
      });
      body.appendChild(grid);
    }

    const needs = Array.isArray(data.needs) ? data.needs : [];
    if (needs.length) {
      body.appendChild(el('p', 'eyebrow', 'REQUIREMENT · 表达需求'));
      body.appendChild(
        buildTable(['维度', '具体要求'], needs, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.dimension || ''));
          row.appendChild(el('td', '', item.need || ''));
          return row;
        })
      );
    }

    const matches = Array.isArray(data.resource_match) ? data.resource_match : [];
    if (matches.length) {
      body.appendChild(el('p', 'eyebrow', 'RESOURCE · 预置资源匹配'));
      const list = el('div', 'm06-match');
      matches.forEach((item) => {
        const card = el('article', `m06-match__item ${item.hit ? 'is-hit' : 'is-miss'}`);
        const head = el('div', 'm06-match__head');
        head.appendChild(el('span', 'm06-match__flag', item.hit ? '命中' : '缺口'));
        head.appendChild(el('strong', '', item.name || ''));
        head.appendChild(el('em', '', item.resource || ''));
        card.appendChild(head);
        if (item.note) card.appendChild(el('p', '', item.note));
        list.appendChild(card);
      });
      body.appendChild(list);
    }

    if (data.decision) {
      const box = el('div', 'm06-decision');
      box.appendChild(el('span', '', 'DECISION'));
      box.appendChild(el('strong', '', data.decision));
      body.appendChild(box);
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  function renderStage2(result) {
    const data = result.data || {};
    const body = el('div', 'm06-res__body');

    const tri = el('div', 'm06-form-tri');

    const genreCard = el('article', 'm06-form-card');
    genreCard.appendChild(el('span', 'm06-form-card__no', '01'));
    genreCard.appendChild(el('h5', '', '体裁'));
    genreCard.appendChild(el('strong', 'm06-form-card__value', data.genre || '—'));
    genreCard.appendChild(el('p', '', '体裁分类已在本体库完成，选定即继承固定结构。'));
    tri.appendChild(genreCard);

    const symbolCard = el('article', 'm06-form-card');
    symbolCard.appendChild(el('span', 'm06-form-card__no', '02'));
    symbolCard.appendChild(el('h5', '', '符号'));
    const symbolList = el('ul', 'm06-form-card__chips');
    (data.symbols || []).forEach((item) => symbolList.appendChild(el('li', '', item.kind || '')));
    symbolCard.appendChild(symbolList);
    (data.symbols || []).forEach((item) => {
      if (item.usage) symbolCard.appendChild(el('p', '', `${item.kind}：${item.usage}`));
    });
    tri.appendChild(symbolCard);

    const formCard = el('article', 'm06-form-card');
    formCard.appendChild(el('span', 'm06-form-card__no', '03'));
    formCard.appendChild(el('h5', '', '形态'));
    const form = data.form || {};
    const dl = el('dl', 'm06-form-card__meta');
    [
      ['作用', form.role],
      ['粒度', form.granularity],
      ['格式', form.format],
    ].forEach(([label, value]) => {
      const box = el('div');
      box.appendChild(el('dt', '', label));
      box.appendChild(el('dd', '', value || '—'));
      dl.appendChild(box);
    });
    formCard.appendChild(dl);
    tri.appendChild(formCard);
    body.appendChild(tri);

    const outline = Array.isArray(data.outline) ? data.outline : [];
    if (outline.length) {
      body.appendChild(el('p', 'eyebrow', 'OUTLINE · 模板大纲与赋值位置'));
      body.appendChild(
        buildTable(['部位 / 章节', '作用', '需要赋值的内容'], outline, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.section || ''));
          row.appendChild(el('td', '', item.purpose || ''));
          row.appendChild(el('td', '', item.binding || ''));
          return row;
        })
      );
    }

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  function renderStage3(result) {
    const data = result.data || {};
    const body = el('div', 'm06-res__body');

    const entities = Array.isArray(data.entities) ? data.entities : [];
    if (entities.length) {
      body.appendChild(el('p', 'eyebrow', 'BINDING · 实体 → 本体 → 赋值'));
      body.appendChild(
        buildTable(['占位', '赋值', '本体', '来源'], entities, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.placeholder || ''));
          row.appendChild(el('td', '', item.value || ''));
          row.appendChild(el('td', '', item.ontology || ''));
          row.appendChild(el('td', '', item.source || ''));
          return row;
        })
      );
    }

    const paper = el('article', 'm06-paper');
    const paperHead = el('header', 'm06-paper__head');
    if (data.recipient) paperHead.appendChild(el('p', 'm06-paper__to', data.recipient));
    paperHead.appendChild(el('h4', 'm06-paper__title', data.document_title || '确定性信息成品'));
    if (data.recipient) paperHead.appendChild(el('p', 'm06-paper__cc', `主送：${data.recipient}`));
    paper.appendChild(paperHead);

    (data.paragraphs || []).forEach((item) => {
      const section = el('section', 'm06-paper__section');
      if (item.heading) section.appendChild(el('h5', '', item.heading));
      section.appendChild(el('p', '', item.text || ''));
      paper.appendChild(section);
    });

    const footer = data.footer || {};
    if (footer.issuer || footer.date) {
      const paperFoot = el('footer', 'm06-paper__foot');
      if (footer.issuer) paperFoot.appendChild(el('span', '', footer.issuer));
      if (footer.date) paperFoot.appendChild(el('em', '', footer.date));
      paper.appendChild(paperFoot);
    }
    body.appendChild(paper);

    if (data.conclusion) body.appendChild(note(data.conclusion));
    return body;
  }

  function renderStage4(result) {
    const data = result.data || {};
    const body = el('div', 'm06-res__body');

    const headline = el('div', 'm06-verdict');
    headline.appendChild(el('span', 'm06-verdict__mark', '⌘'));
    const headlineText = el('div');
    headlineText.appendChild(el('strong', '', data.command_name || '指令'));
    headlineText.appendChild(el('span', '', data.function || '面向机器的结构化指令'));
    headline.appendChild(headlineText);
    const level = el('span', 'm06-level-tag', `${data.level || '普通'}级`);
    level.dataset.level = data.level || '普通';
    headline.appendChild(level);
    body.appendChild(headline);

    const format = data.format || {};
    const dl = el('dl', 'm06-spec');
    [
      ['操作码', format.opcode],
      ['寻址方式', format.addressing],
      ['语言类型', data.language],
      ['语言功能', data.function],
    ].forEach(([label, value]) => {
      const box = el('div');
      box.appendChild(el('dt', '', label));
      box.appendChild(el('dd', '', value || '—'));
      dl.appendChild(box);
    });
    body.appendChild(dl);

    if ((format.operands || []).length) {
      body.appendChild(el('p', 'eyebrow', 'OPERANDS · 操作数'));
      body.appendChild(chips(format.operands));
    }

    if (data.code) {
      body.appendChild(el('p', 'eyebrow', 'CODE · 指令代码'));
      const pre = el('pre', 'm06-code');
      const code = el('code');
      code.textContent = data.code;
      pre.appendChild(code);
      body.appendChild(pre);
    }

    const io = Array.isArray(data.io) ? data.io : [];
    if (io.length) {
      body.appendChild(el('p', 'eyebrow', 'INTERFACE · 输入输出'));
      body.appendChild(
        buildTable(['字段', '类型', '方向'], io, (item) => {
          const row = el('tr');
          row.appendChild(el('td', '', item.name || ''));
          row.appendChild(el('td', '', item.type || ''));
          row.appendChild(el('td', '', item.direction || ''));
          return row;
        })
      );
    }

    const tests = Array.isArray(data.tests) ? data.tests : [];
    if (tests.length) {
      body.appendChild(el('p', 'eyebrow', 'TEST · 指令测试'));
      const list = el('div', 'm06-tests');
      tests.forEach((item, index) => {
        const row = el('article', 'm06-test');
        row.appendChild(el('span', '', `CASE ${String(index + 1).padStart(2, '0')}`));
        row.appendChild(el('p', '', item.case || ''));
        row.appendChild(el('em', '', `预期：${item.expect || '—'}`));
        list.appendChild(row);
      });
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

    if (stage === 1) container.appendChild(renderStage1(result));
    else if (stage === 2) container.appendChild(renderStage2(result));
    else if (stage === 3) container.appendChild(renderStage3(result));
    else container.appendChild(renderStage4(result));

    if (result.note) container.appendChild(el('p', 'm06-res__foot', result.note));

    if (stage < 4) {
      const next = el('button', 'btn m06-res__next', `下一步 · ${STAGE_LABELS[stage]}`);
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
        const response = await fetchJson('/api/m06/stage', {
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
    if (stage === 1 && !String(state.forms.material || '').trim()) {
      toast('请先填写任务素材', true);
      return;
    }
    if (stage === 3 && !String(state.forms.entity_material || '').trim()) {
      toast('请先填写实体与素材', true);
      return;
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m06/stage', {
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
    const dialog = $('#m06-config-dialog');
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
      const button = el('button', 'm06-preset', preset.label);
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
    $$('.m06-preset', ui.presets).forEach((button) => {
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
    ui.result.className = `m06-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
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
      const data = await fetchJson('/api/m06/config', {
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
      const data = await fetchJson('/api/m06/config/test', {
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
      state.config = await fetchJson('/api/m06/config', { headers: { Accept: 'application/json' } });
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
          toast('四个环节已完成，可导出表达报告或重置流程');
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
          const data = await fetchJson('/api/m06/sample-material');
          const value = data[target] || '';
          if (!value) return;
          state.forms[target] = value;
          const input = $(`[data-input="${target}"]`);
          if (input) input.value = value;
          debounceSave();
          toast(target === 'material' ? '已载入任务素材示例' : '已载入实体素材示例');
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
