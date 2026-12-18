/* ==========================================================================
   m02.js — 主题化标引工作台
   - 四步流程状态机（本地持久化）
   - 大模型配置弹窗（OpenAI 兼容）
   - 形式 / 内容 / 关系 / 本体四类结果渲染
   - 关系三元组图谱、图层筛选、JSON / CSV 导出
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m02.workbench.v1';
  const STAGE_KEYS = ['formal', 'content', 'relation', 'ontology'];
  const STAGE_TITLES = ['形式主题标注', '内容主题标注', '关系指引', '本体库组装与校验'];
  const STAGE_EN = ['FORMAL ANNOTATION', 'CONTENT ANNOTATION', 'RELATION GUIDANCE', 'ONTOLOGY ASSEMBLY'];

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const state = {
    stage: 1,
    results: {},
    errors: {},
    forms: {},
    config: null,
    busyStage: 0,
    currentStage: 0,
  };

  let saveTimer = 0;
  let toastTimer = 0;

  /* ----------------------------------------------------------------------
     基础工具
     ---------------------------------------------------------------------- */
  const esc = (value) =>
    String(value === undefined || value === null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');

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
    const node = $('#m02-toast');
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

  function downloadJson(name, data) {
    downloadBlob(
      `m02-${name}-${stamp()}.json`,
      new Blob([JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' })
    );
  }

  function csvCell(value) {
    const text = value === undefined || value === null ? '' : String(value);
    return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  }

  function downloadCsv(name, headers, rows) {
    const lines = [headers.map(csvCell).join(',')];
    rows.forEach((row) => lines.push(headers.map((key) => csvCell(row[key])).join(',')));
    downloadBlob(
      `m02-${name}-${stamp()}.csv`,
      new Blob([`\ufeff${lines.join('\r\n')}`], { type: 'text/csv;charset=utf-8' })
    );
  }

  function copyText(text) {
    const done = () => toast('已复制 JSON');
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, () => fallbackCopy(text));
      return;
    }
    fallbackCopy(text);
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
     表单
     ---------------------------------------------------------------------- */
  const DEFAULT_FORMS = {};

  function initForms(saved) {
    const savedForms = (saved && saved.forms) || {};
    $$('[data-input]').forEach((input) => {
      const key = input.dataset.input;
      if (!(key in DEFAULT_FORMS)) DEFAULT_FORMS[key] = input.value;
      const value = Object.prototype.hasOwnProperty.call(savedForms, key) ? savedForms[key] : DEFAULT_FORMS[key];
      input.value = value;
      state.forms[key] = value;
      input.addEventListener('input', () => {
        state.forms[key] = input.value;
        if (key === 'material' && !state.forms.material_2) {
          const second = $('[data-input="material_2"]');
          if (second && !second.value) second.value = input.value;
        }
        debounceSave();
      });
    });

    const second = $('[data-input="material_2"]');
    if (second && !second.value) second.value = state.forms.material || '';
  }

  function payloadFor(stage) {
    const forms = state.forms;
    const base = {
      domain: forms.domain || '',
      task: forms.task || '',
      resource_title: forms.resource_title || '',
      source: forms.source || '',
      material: (stage === 1 ? forms.material : forms.material_2 || forms.material) || '',
    };
    if (stage === 2 && state.results.formal) base.formal = state.results.formal.data;
    if (stage === 3 && state.results.content) base.content = state.results.content.data;
    if (stage === 4) {
      if (state.results.formal) base.formal = state.results.formal.data;
      if (state.results.content) base.content = state.results.content.data;
      if (state.results.relation) base.relation = state.results.relation.data;
    }
    return base;
  }

  /* ----------------------------------------------------------------------
     大模型配置
     ---------------------------------------------------------------------- */
  async function loadConfig() {
    try {
      state.config = await fetchJson('/api/m02/config');
    } catch (error) {
      state.config = null;
    }
    renderModelbar();
    renderConfigDialog();
  }

  function renderModelbar() {
    const cfg = state.config;
    const dots = $$('[data-llm-dot]');
    const names = $$('[data-llm-name]');
    const details = $$('[data-llm-detail]');

    dots.forEach((dot) => {
      dot.classList.toggle('is-online', Boolean(cfg && cfg.configured));
      dot.classList.toggle('is-sample', Boolean(cfg && !cfg.configured));
    });

    if (!cfg) {
      names.forEach((node) => (node.textContent = '大模型状态未知'));
      details.forEach((node) => (node.textContent = '点击「配置」填写 OpenAI 兼容接口'));
      return;
    }

    if (cfg.configured) {
      names.forEach((node) => (node.textContent = `已连接 · ${cfg.label || cfg.provider}`));
      details.forEach((node) => (node.textContent = `${cfg.model} · ${cfg.base_url}`));
    } else {
      names.forEach((node) => (node.textContent = '未配置大模型 · 使用内置样例'));
      details.forEach((node) => (node.textContent = '配置后可用任意 OpenAI 兼容接口生成'));
    }
  }

  function renderConfigDialog() {
    const cfg = state.config;
    if (!cfg) return;
    const dialog = $('#m02-config-dialog');
    if (!dialog) return;

    const presetRoot = $('[data-presets]', dialog);
    if (presetRoot) {
      presetRoot.innerHTML = '';
      (cfg.presets || []).forEach((preset) => {
        const button = el('button', 'm02-preset' + (preset.id === cfg.provider ? ' is-active' : ''), preset.label);
        button.type = 'button';
        button.dataset.preset = preset.id;
        presetRoot.appendChild(button);
      });
    }

    const provider = $('[data-config-field="provider"]', dialog);
    if (provider && !provider.options.length) {
      (cfg.presets || []).forEach((preset) => {
        const option = document.createElement('option');
        option.value = preset.id;
        option.textContent = preset.label;
        provider.appendChild(option);
      });
    }
    if (provider) provider.value = cfg.provider || 'deepseek';

    const set = (name, value) => {
      const field = $(`[data-config-field="${name}"]`, dialog);
      if (field && value !== undefined && value !== null) field.value = value;
    };
    set('model', cfg.model);
    set('base_url', cfg.base_url);
    set('temperature', cfg.temperature);
    set('max_tokens', cfg.max_tokens);
    set('api_key', '');
    set('clear_key', false);

    const tempValue = $('[data-temp-value]', dialog);
    if (tempValue) tempValue.textContent = Number(cfg.temperature || 0.3).toFixed(1);

    const hint = $('[data-key-hint]', dialog);
    if (hint) {
      hint.textContent = cfg.has_key
        ? `已保存 ${cfg.key_hint}（留空表示不修改）`
        : cfg.local
          ? '本地接口可不填 Key'
          : '尚未保存 Key';
    }

    const result = $('[data-config-result]', dialog);
    if (result) {
      result.textContent = '';
      result.className = 'm02-dialog__result';
    }
  }

  function openConfig() {
    const dialog = $('#m02-config-dialog');
    if (!dialog) return;
    renderConfigDialog();
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
  }

  function closeConfig() {
    const dialog = $('#m02-config-dialog');
    if (!dialog) return;
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
  }

  function configPayload() {
    const dialog = $('#m02-config-dialog');
    const get = (name) => {
      const field = $(`[data-config-field="${name}"]`, dialog);
      return field ? field.value : '';
    };
    return {
      provider: get('provider'),
      model: get('model').trim(),
      base_url: get('base_url').trim(),
      api_key: get('api_key').trim(),
      temperature: Number(get('temperature')),
      max_tokens: Number(get('max_tokens')),
      clear_key: Boolean($('[data-config-field="clear_key"]', dialog)?.checked),
    };
  }

  async function saveConfig() {
    const dialog = $('#m02-config-dialog');
    const result = $('[data-config-result]', dialog);
    try {
      state.config = await fetchJson('/api/m02/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(configPayload()),
      });
      renderConfigDialog();
      renderModelbar();
      if (result) {
        result.textContent = '配置已保存，下一次生成即生效。';
        result.className = 'm02-dialog__result is-ok';
      }
      toast('大模型配置已保存');
    } catch (error) {
      if (result) {
        result.textContent = error.message;
        result.className = 'm02-dialog__result is-error';
      }
    }
  }

  async function testConfig() {
    const dialog = $('#m02-config-dialog');
    const result = $('[data-config-result]', dialog);
    if (result) {
      result.textContent = '正在测试连接…';
      result.className = 'm02-dialog__result';
    }
    try {
      const data = await fetchJson('/api/m02/config/test', { method: 'POST' });
      if (result) {
        result.textContent = `连接成功 · ${data.model} · ${data.latency_ms} ms · 返回：${data.message || 'OK'}`;
        result.className = 'm02-dialog__result is-ok';
      }
    } catch (error) {
      if (result) {
        result.textContent = error.message;
        result.className = 'm02-dialog__result is-error';
      }
    }
  }

  /* ----------------------------------------------------------------------
     步骤状态
     ---------------------------------------------------------------------- */
  function chainText(step) {
    if (step === 2) {
      const formal = state.results.formal;
      if (!formal) return '尚未生成形式标注，建议先完成第一步。';
      const data = formal.data;
      const kinds = (data.annotations || []).map((item) => `${item.category} ${item.value}`).join(' · ');
      return `形式标注：${kinds || '—'}；粒度 ${data.granularity?.value || '—'}`;
    }
    if (step === 3) {
      const content = state.results.content;
      if (!content) return '尚未生成内容标注，建议先完成第二步。';
      const data = content.data;
      const elements = (data.elements || []).map((item) => `${item.element} ${item.value}`).join(' · ');
      return `${data.system || '对象系统'}：${elements || '—'}`;
    }
    if (step === 4) {
      const relation = state.results.relation;
      if (!relation) return '尚未生成关系指引，建议先完成第三步。';
      const data = relation.data;
      const words = (data.relations_used || []).join('、');
      return `关系指引：${(data.triples || []).length} 条三元组${words ? `（${words}）` : ''}`;
    }
    return '';
  }

  function goStep(step, { silent = false } = {}) {
    const index = Math.max(1, Math.min(4, Number(step) || 1));
    state.stage = index;

    $$('[data-step-to]').forEach((button) => {
      const active = Number(button.dataset.stepTo) === index;
      button.classList.toggle('is-active', active);
      if (active) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
    });

    $$('[data-form-step]').forEach((panel) => {
      panel.hidden = Number(panel.dataset.formStep) !== index;
    });

    const chain = $(`[data-chain-text="${STAGE_KEYS[index - 1]}"]`);
    if (chain) chain.textContent = chainText(index);

    if (index === 2) {
      const second = $('[data-input="material_2"]');
      const first = $('[data-input="material"]');
      if (second && !second.value && first) second.value = first.value;
    }

    renderResult(index);
    updateSidebar();
    debounceSave();
    if (!silent) {
      const panel = $(`[data-form-step="${index}"]`);
      if (panel) panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }

  function updateSidebar() {
    const badge = $('[data-side-badge]');
    const done = STAGE_KEYS.filter((key) => state.results[key]).length;
    if (badge) {
      badge.textContent = done === 0 ? '待开始' : done >= 4 ? '已完成' : `${done} / 4 步`;
      badge.classList.toggle('pill--amber', done >= 4);
    }

    STAGE_KEYS.forEach((key, index) => {
      const li = $(`[data-side-step="${index + 1}"]`);
      const value = $(`[data-side-value="${index + 1}"]`);
      const result = state.results[key];
      if (li) {
        li.classList.toggle('is-done', Boolean(result));
        li.classList.toggle('is-active', state.stage === index + 1);
      }
      if (value) value.textContent = result ? (result.source === 'sample' ? '样例' : '已生成') : '未生成';

      const button = $(`[data-step-to="${index + 1}"]`);
      const stateNode = $(`[data-step-state="${index + 1}"]`);
      if (button) {
        button.classList.toggle('is-done', Boolean(result));
        button.classList.remove('is-active');
        if (state.stage === index + 1) button.classList.add('is-active');
      }
      if (stateNode) stateNode.textContent = result ? (result.source === 'sample' ? '已生成 · 样例' : '已生成') : '待生成';
    });

    const annotations = state.results.formal?.data?.annotations || [];
    const triples = state.results.relation?.data?.triples || [];
    const instances = state.results.ontology?.data?.instances || [];
    const setCount = (selector, value) => {
      const node = $(selector);
      if (node) node.textContent = String(value);
    };
    setCount('[data-side-annotations]', annotations.length);
    setCount('[data-side-triples]', triples.length);
    setCount('[data-side-instances]', instances.length);
  }

  /* ----------------------------------------------------------------------
     结果渲染
     ---------------------------------------------------------------------- */
  function resultHeader(index, lang, result) {
    const sourceLabel = result.source === 'sample' ? '内置样例' : `模型 · ${esc(result.model || 'LLM')}`;
    return `
      <header class="m02-res__head">
        <div>
          <p class="eyebrow">STEP 0${index} · ${STAGE_EN[index - 1]}</p>
          <h3>${esc(STAGE_TITLES[index - 1])}</h3>
        </div>
        <div class="m02-res__meta">
          <span class="m02-source ${result.source === 'sample' ? 'm02-source--sample' : ''}">${sourceLabel}</span>
          <span class="m02-res__elapsed">${result.elapsed_ms || 0} ms</span>
        </div>
      </header>`;
  }

  function resultFooter(index, name, json) {
    return `
      <footer class="m02-res__foot">
        <p>结果可复制、下载，或回到上一步复核后再继续</p>
        <div class="m02-res__tools">
          <button class="m02-res__tool m02-res__tool--project" type="button" data-res-tool="project">保存到项目</button>
          <button class="m02-res__tool" type="button" data-res-tool="copy">复制 JSON</button>
          <button class="m02-res__tool" type="button" data-res-tool="download">下载 JSON</button>
          ${index === 3 ? '<button class="m02-res__tool" type="button" data-res-tool="csv">导出三元组 CSV</button>' : ''}
          ${index === 1 ? '<button class="m02-res__tool" type="button" data-res-tool="csv">导出标注 CSV</button>' : ''}
        </div>
      </footer>`;
  }

  function formalHtml(result) {
    const data = result.data || {};
    const groups = { 符号: [], 体裁: [], 形态: [] };
    (data.annotations || []).forEach((item) => {
      if (!groups[item.category]) groups[item.category] = [];
      groups[item.category].push(item);
    });
    const confidence = Math.round((Number(data.confidence) || 0) * 100);

    const groupHtml = Object.entries(groups)
      .map(
        ([category, items]) => `
        <section class="m02-annot-group">
          <header><span>${esc(category)}</span><b>${items.length}</b></header>
          <ul>
            ${
              items.length
                ? items
                    .map(
                      (item) => `
                    <li>
                      <strong>${esc(item.value)}</strong>
                      <em>${esc(item.path)}</em>
                      ${item.evidence ? `<p>${esc(item.evidence)}</p>` : ''}
                    </li>`
                    )
                    .join('')
                : '<li><strong>—</strong></li>'
            }
          </ul>
        </section>`
      )
      .join('');

    const resource = data.resource || {};
    return `
      <div class="m02-res">
        ${resultHeader(1, 'zh', result)}
        <div class="m02-res__body">
          <div class="m02-annot-summary">
            <div class="m02-conf">
              <span>标注置信度</span>
              <b>${confidence}%</b>
              <i style="--v:${confidence}%"></i>
            </div>
            <p>${esc(data.summary || `${resource.title || '资源'}已完成形式主题标注。`)}</p>
          </div>
          <div class="m02-annot-groups">${groupHtml}</div>
          <div class="m02-granularity">
            <span>标引粒度</span>
            <strong>${esc(data.granularity?.value || '—')}</strong>
            <p>${esc(data.granularity?.evidence || '未提供粒度依据')}</p>
          </div>
          ${data.notes ? `<p class="m02-res__note">${esc(data.notes)}</p>` : ''}
        </div>
        ${resultFooter(1, 'formal', data)}
      </div>`;
  }

  function contentHtml(result) {
    const data = result.data || {};
    const enMap = {
      主体: 'SUBJECT',
      行为: 'ACTION',
      客体: 'OBJECT',
      时间: 'TIME',
      空间: 'SPACE',
    };
    const cards = (data.elements || [])
      .map(
        (item) => `
        <article class="m02-elementcard m02-elementcard--${esc(item.element)}">
          <header><b>${esc(item.element)}</b><span>${enMap[item.element] || 'ELEMENT'}</span></header>
          <strong>${esc(item.value)}</strong>
          ${item.theme_path ? `<code>${esc(item.theme_path)}</code>` : ''}
          ${item.evidence ? `<p>${esc(item.evidence)}</p>` : ''}
        </article>`
      )
      .join('');
    const terms = (data.domain_terms || []).map((term) => `<li>${esc(term)}</li>`).join('');

    return `
      <div class="m02-res">
        ${resultHeader(2, 'zh', result)}
        <div class="m02-res__body">
          <div class="m02-content-system">
            <span>系统归属</span>
            <strong>${esc(data.system || '对象系统')}</strong>
            <em>${esc(data.domain || '')}${data.task ? ` · ${esc(data.task)}` : ''}</em>
          </div>
          <div class="m02-elementcards">${cards}</div>
          ${terms ? `<div class="m02-terms"><span>领域新增词</span><ul class="m02-chips">${terms}</ul></div>` : ''}
          ${data.notes ? `<p class="m02-res__note">${esc(data.notes)}</p>` : ''}
        </div>
        ${resultFooter(2, 'content', data)}
      </div>`;
  }

  function graphHtml(triples) {
    if (!triples.length) return '';
    const names = [];
    triples.forEach((triple) => {
      if (!names.includes(triple.head)) names.push(triple.head);
      if (!names.includes(triple.tail)) names.push(triple.tail);
    });
    const nodes = names.slice(0, 9);
    const width = 560;
    const height = 360;
    const cx = width / 2;
    const cy = height / 2;
    const radius = Math.min(140, 96 + nodes.length * 5);
    const positions = {};
    nodes.forEach((name, index) => {
      const angle = -Math.PI / 2 + (index * 2 * Math.PI) / nodes.length;
      const asHead = triples.find((t) => t.head === name);
      const asTail = triples.find((t) => t.tail === name);
      positions[name] = {
        x: cx + Math.cos(angle) * radius,
        y: cy + Math.sin(angle) * radius,
        element: asHead ? asHead.head_element : asTail ? asTail.tail_element : '实体',
      };
    });

    const edgeHtml = triples
      .filter((triple) => positions[triple.head] && positions[triple.tail])
      .map((triple) => {
        const from = positions[triple.head];
        const to = positions[triple.tail];
        const dx = to.x - from.x;
        const dy = to.y - from.y;
        const length = Math.hypot(dx, dy) || 1;
        const mx = (from.x + to.x) / 2 - (dy / length) * 11;
        const my = (from.y + to.y) / 2 + (dx / length) * 11;
        return `
          <g>
            <line class="m02-relgraph__edge" x1="${from.x.toFixed(1)}" y1="${from.y.toFixed(1)}" x2="${to.x.toFixed(1)}" y2="${to.y.toFixed(1)}" marker-end="url(#m02-graph-arrow)"/>
            <text class="m02-relgraph__edge-label" x="${mx.toFixed(1)}" y="${(my - 4).toFixed(1)}" text-anchor="middle">${esc(triple.relation)}</text>
          </g>`;
      })
      .join('');

    const nodeHtml = nodes
      .map((name) => {
        const point = positions[name];
        const label = name.length > 9 ? `${name.slice(0, 8)}…` : name;
        return `
          <g class="m02-relgraph__node">
            <title>${esc(name)}</title>
            <rect x="${(point.x - 58).toFixed(1)}" y="${(point.y - 20).toFixed(1)}" width="116" height="40" rx="9"/>
            <text x="${point.x.toFixed(1)}" y="${(point.y - 3).toFixed(1)}">${esc(label)}</text>
            <text class="m02-relgraph__node-tag" x="${point.x.toFixed(1)}" y="${(point.y + 13).toFixed(1)}">${esc(point.element || '实体')}</text>
          </g>`;
      })
      .join('');

    return `
      <div class="m02-relgraph">
        <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="关系三元组网络图">
          <defs>
            <marker id="m02-graph-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M0 0L10 5L0 10z" fill="rgba(45,212,191,.7)"/>
            </marker>
          </defs>
          ${edgeHtml}
          ${nodeHtml}
        </svg>
      </div>`;
  }

  function relationHtml(result) {
    const data = result.data || {};
    const triples = data.triples || [];
    const rows = triples
      .map(
        (triple) => `
        <tr>
          <td>${esc(triple.head)}<br><span class="m02-table__sub">${esc(triple.head_element || '')}</span></td>
          <td>${esc(triple.relation)}<br><span class="m02-table__sub">${esc(triple.relation_group || '')}</span></td>
          <td>${esc(triple.tail)}<br><span class="m02-table__sub">${esc(triple.tail_element || '')}</span></td>
          <td>${esc(triple.evidence || '—')}</td>
        </tr>`
      )
      .join('');
    const words = (data.relations_used || []).map((word) => `<li>${esc(word)}</li>`).join('');

    return `
      <div class="m02-res">
        ${resultHeader(3, 'zh', result)}
        <div class="m02-res__body">
          ${graphHtml(triples)}
          <div class="m02-table-wrap">
            <table class="m02-table m02-table--triples">
              <thead><tr><th scope="col">头实体</th><th scope="col">关系</th><th scope="col">尾实体</th><th scope="col">原文依据</th></tr></thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
          <div class="m02-relwords"><span>使用关系词</span><ul class="m02-chips">${words}</ul></div>
          ${data.notes ? `<p class="m02-res__note">${esc(data.notes)}</p>` : ''}
        </div>
        ${resultFooter(3, 'relation', data)}
      </div>`;
  }

  function ontologyHtml(result) {
    const data = result.data || {};
    const stats = data.stats || {
      general: (data.general_ontology || []).reduce((sum, item) => sum + 1 + (item.children || []).length, 0),
      domain: (data.domain_ontology || []).length,
      instances: (data.instances || []).length,
    };

    const general = (data.general_ontology || [])
      .map(
        (item) => `
        <div class="m02-systemblock">
          <strong>${esc(item.name)}</strong>
          <ul>${(item.children || []).map((child) => `<li>${esc(child)}</li>`).join('')}</ul>
        </div>`
      )
      .join('');

    const domain = (data.domain_ontology || [])
      .map(
        (item) => `
        <div class="m02-domaincard">
          <strong>${esc(item.name)}</strong><em>${esc(item.parent || '')}</em>
          <ul>${(item.attributes || []).map((attr) => `<li>${esc(attr)}</li>`).join('')}</ul>
        </div>`
      )
      .join('');

    const instances = (data.instances || [])
      .map(
        (item) => `
        <div class="m02-instancecard">
          <strong>${esc(item.name)}</strong><em>${esc(item.of || '')}</em>
          <dl>
            ${(item.attributes || [])
              .map((attr) => `<div><dt>${esc(attr.key)}</dt><dd>${esc(attr.value)}</dd></div>`)
              .join('')}
          </dl>
          ${
            (item.relations || []).length
              ? `<p>${item.relations.map((rel) => `${esc(rel.relation)} → ${esc(rel.target)}`).join(' · ')}</p>`
              : ''
          }
        </div>`
      )
      .join('');

    const checks = (data.checks || [])
      .map(
        (check) => `
        <div class="m02-check m02-check--${esc(check.status)}">
          <i></i><strong>${esc(check.item)}</strong><span>${esc(check.detail)}</span>
        </div>`
      )
      .join('');

    const verdict = data.verdict === 'rework' ? 'rework' : 'pass';
    return `
      <div class="m02-res">
        ${resultHeader(4, 'zh', result)}
        <div class="m02-res__body">
          <div class="m02-onto-stats">
            <div><span>通用本体节点</span><strong>${stats.general || 0}</strong></div>
            <div><span>领域本体</span><strong>${stats.domain || 0}</strong></div>
            <div><span>实例</span><strong>${stats.instances || 0}</strong></div>
            <div><span>校验项</span><strong>${(data.checks || []).length}</strong></div>
          </div>
          <div class="m02-onto-cols">
            <section class="m02-onto-col m02-onto-col--general">
              <header>通用本体 <span>L1 · FIXED</span></header>
              ${general || '<p class="m02-res__note">未返回通用本体</p>'}
            </section>
            <section class="m02-onto-col m02-onto-col--domain">
              <header>领域本体 <span>L2 · MAPPED</span></header>
              ${domain || '<p class="m02-res__note">未返回领域本体</p>'}
            </section>
            <section class="m02-onto-col m02-onto-col--instance">
              <header>实例 <span>L3 · ENTITY</span></header>
              ${instances || '<p class="m02-res__note">未返回实例</p>'}
            </section>
          </div>
          <div class="m02-checks">${checks}</div>
          <div class="m02-verdict m02-verdict--${verdict}">
            <span class="m02-verdict__mark">${verdict === 'pass' ? '✓' : '!'}</span>
            <div>
              <strong>${verdict === 'pass' ? '通过校验，可交付逻辑化存储' : '校验未通过，需要回到前面环节重标'}</strong>
              <p>${esc(data.advice || '')}</p>
            </div>
          </div>
        </div>
        ${resultFooter(4, 'ontology', data)}
      </div>`;
  }

  const RENDERERS = [formalHtml, contentHtml, relationHtml, ontologyHtml];

  function renderResult(index) {
    const root = $('[data-result]');
    if (!root) return;
    const key = STAGE_KEYS[index - 1];

    if (state.busyStage === index) {
      root.innerHTML = `
        <div class="m02-result__loading" role="status">
          <span class="m02-spinner" aria-hidden="true"></span>
          <strong>正在执行${esc(STAGE_TITLES[index - 1])}…</strong>
          <p>大模型正在阅读素材并生成结构化结果，通常需要几秒到几十秒。</p>
        </div>`;
      return;
    }

    if (state.errors[key]) {
      root.innerHTML = `
        <div class="m02-result__error" role="alert">
          <span class="m02-result__icon" aria-hidden="true">
            <svg viewBox="0 0 48 48"><path d="M24 8 42 40H6L24 8Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M24 19v9M24 34v1.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>
          </span>
          <strong>生成失败</strong>
          <p>${esc(state.errors[key])}</p>
          <div class="m02-result__error-actions">
            <button class="btn btn--primary" type="button" data-retry="${index}">重试</button>
            <button class="btn btn--ghost" type="button" data-run-sample="${index}">改用内置样例</button>
          </div>
        </div>`;
      return;
    }

    const result = state.results[key];
    if (!result) {
      root.innerHTML = `
        <div class="m02-result__empty">
          <span class="m02-result__icon" aria-hidden="true">
            <svg viewBox="0 0 48 48"><circle cx="18" cy="18" r="7" fill="none" stroke="currentColor" stroke-width="1.4"/><circle cx="32" cy="14" r="4" fill="none" stroke="currentColor" stroke-width="1.4"/><circle cx="30" cy="32" r="5" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M23 20l6-4M22 24l4 5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
          </span>
          <strong>等待生成</strong>
          <p>配置大模型后由模型生成；未配置时自动使用内置样例，方便先看完整效果。</p>
        </div>`;
      return;
    }

    state.currentStage = index;
    root.innerHTML = RENDERERS[index - 1](result);
  }

  /* ----------------------------------------------------------------------
     执行
     ---------------------------------------------------------------------- */
  async function runStage(index, useSample = false) {
    if (state.busyStage) return;
    const key = STAGE_KEYS[index - 1];
    state.busyStage = index;
    delete state.errors[key];
    renderResult(index);
    const button = $(`[data-run="${index}"]`);
    if (button) button.classList.add('is-busy');
    updateSidebar();

    try {
      const response = await fetchJson('/api/m02/stage', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          stage: key,
          payload: payloadFor(index),
          use_sample: Boolean(useSample),
        }),
      });
      state.results[key] = response;
      state.busyStage = 0;
      if (button) button.classList.remove('is-busy');
      renderResult(index);
      updateSidebar();
      debounceSave();
      toast(
        response.source === 'sample'
          ? `${STAGE_TITLES[index - 1]}已生成（内置样例）`
          : `${STAGE_TITLES[index - 1]}已生成 · ${response.model}`
      );
      if (index < 4) {
        const chain = $(`[data-chain-text="${STAGE_KEYS[index]}"]`);
        if (chain) chain.textContent = chainText(index + 1);
      }
    } catch (error) {
      state.busyStage = 0;
      state.errors[key] = error.message || '生成失败';
      if (button) button.classList.remove('is-busy');
      renderResult(index);
      toast(error.message || '生成失败', true);
    }
  }

  async function loadSampleMaterial() {
    try {
      const data = await fetchJson('/api/m02/sample-material');
      const material = $('[data-input="material"]');
      if (material) {
        material.value = data.material;
        state.forms.material = data.material;
        const second = $('[data-input="material_2"]');
        if (second) {
          second.value = data.material;
          state.forms.material_2 = data.material;
        }
        debounceSave();
        toast('已载入冬虫夏草示例素材');
      }
    } catch (error) {
      toast(error.message || '示例素材加载失败', true);
    }
  }

  /* ----------------------------------------------------------------------
     导出
     ---------------------------------------------------------------------- */
  function handleResultTool(tool) {
    const key = STAGE_KEYS[state.currentStage - 1];
    const result = state.results[key];
    if (!result) return;
    const data = result.data;
    if (tool === 'copy') {
      copyText(JSON.stringify(data, null, 2));
      return;
    }
    if (tool === 'download') {
      downloadJson(key, data);
      return;
    }
    if (tool === 'project') {
      if (!window.SwmDkeBridge) {
        toast('初始化就绪桥接服务未加载，请刷新页面后重试', true);
        return;
      }
      window.SwmDkeBridge.save('m02', state.results, key)
        .then((summary) => toast(summary.message))
        .catch((error) => toast(error.message || '保存到项目失败', true));
      return;
    }
    if (tool === 'csv') {
      if (key === 'formal') {
        downloadCsv(
          'formal',
          ['类别', '主题词', '路径', '依据'],
          (data.annotations || []).map((item) => ({
            类别: item.category,
            主题词: item.value,
            路径: item.path,
            依据: item.evidence,
          }))
        );
      } else if (key === 'relation') {
        downloadCsv(
          'relation',
          ['头实体', '头要素', '关系', '关系组', '尾实体', '尾要素', '依据'],
          (data.triples || []).map((triple) => ({
            头实体: triple.head,
            头要素: triple.head_element,
            关系: triple.relation,
            关系组: triple.relation_group,
            尾实体: triple.tail,
            尾要素: triple.tail_element,
            依据: triple.evidence,
          }))
        );
      }
    }
  }

  /* ----------------------------------------------------------------------
     初始化
     ---------------------------------------------------------------------- */
  function bindTabs() {
    const tabs = $$('[data-tab]');
    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        tabs.forEach((item) => {
          const active = item === tab;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-selected', active ? 'true' : 'false');
          const panel = document.getElementById(item.dataset.tab);
          if (panel) {
            panel.classList.toggle('is-active', active);
            panel.hidden = !active;
          }
        });
      });
    });
  }

  function bindLayers() {
    const stage = $('[data-onto-stage]');
    if (!stage) return;
    $$('[data-layer]').forEach((button) => {
      button.addEventListener('click', () => {
        $$('[data-layer]').forEach((item) => item.classList.toggle('is-active', item === button));
        stage.classList.remove('is-general', 'is-domain', 'is-instance');
        if (button.dataset.layer !== 'all') stage.classList.add(`is-${button.dataset.layer}`);
      });
    });
  }

  function bindDialog() {
    $$('[data-open-config]').forEach((button) => button.addEventListener('click', openConfig));
    $$('[data-close-config]').forEach((button) => button.addEventListener('click', closeConfig));
    const dialog = $('#m02-config-dialog');
    if (dialog) {
      dialog.addEventListener('click', (event) => {
        if (event.target === dialog) closeConfig();
      });
    }

    const save = $('[data-save-config]');
    if (save) save.addEventListener('click', saveConfig);
    const test = $('[data-test-config]');
    if (test) test.addEventListener('click', testConfig);

    const presetRoot = $('[data-presets]');
    if (presetRoot) {
      presetRoot.addEventListener('click', (event) => {
        const button = event.target.closest('[data-preset]');
        if (!button) return;
        const id = button.dataset.preset;
        const preset = (state.config?.presets || []).find((item) => item.id === id);
        const select = $('[data-config-field="provider"]');
        if (select) select.value = id;
        if (preset && preset.base_url) {
          const baseUrl = $('[data-config-field="base_url"]');
          if (baseUrl) baseUrl.value = preset.base_url;
        }
        if (preset && preset.model) {
          const model = $('[data-config-field="model"]');
          if (model) model.value = preset.model;
        }
        $$('.m02-preset', presetRoot).forEach((item) => item.classList.toggle('is-active', item === button));
      });
    }

    const temp = $('[data-config-field="temperature"]');
    if (temp) {
      temp.addEventListener('input', () => {
        const value = $('[data-temp-value]');
        if (value) value.textContent = Number(temp.value).toFixed(1);
      });
    }

    const provider = $('[data-config-field="provider"]');
    if (provider) {
      provider.addEventListener('change', () => {
        const preset = (state.config?.presets || []).find((item) => item.id === provider.value);
        if (!preset) return;
        const baseUrl = $('[data-config-field="base_url"]');
        const model = $('[data-config-field="model"]');
        if (baseUrl && preset.base_url) baseUrl.value = preset.base_url;
        if (model && preset.model) model.value = preset.model;
        $$('.m02-preset').forEach((item) => item.classList.toggle('is-active', item.dataset.preset === provider.value));
      });
    }
  }

  function bindWorkbench() {
    $$('[data-step-to]').forEach((button) => {
      button.addEventListener('click', () => {
        if (state.busyStage) return;
        goStep(button.dataset.stepTo);
      });
    });

    const prev = $('[data-prev]');
    if (prev) prev.addEventListener('click', () => goStep(state.stage - 1));
    const next = $('[data-next]');
    if (next) next.addEventListener('click', () => goStep(state.stage + 1));

    $$('[data-run]').forEach((button) => {
      button.addEventListener('click', () => runStage(Number(button.dataset.run)));
    });
    $$('[data-run-sample]').forEach((button) => {
      button.addEventListener('click', () => runStage(Number(button.dataset.runSample), true));
    });
    $$('[data-sample-material]').forEach((button) => button.addEventListener('click', loadSampleMaterial));

    const result = $('[data-result]');
    if (result) {
      result.addEventListener('click', (event) => {
        const tool = event.target.closest('[data-res-tool]');
        if (tool) {
          handleResultTool(tool.dataset.resTool);
          return;
        }
        const retry = event.target.closest('[data-retry]');
        if (retry) runStage(Number(retry.dataset.retry));
      });
    }

    const reset = $('[data-reset]');
    if (reset) {
      reset.addEventListener('click', () => {
        try {
          window.localStorage.removeItem(STORAGE_KEY);
        } catch (error) {
          /* 忽略 */
        }
        state.results = {};
        state.errors = {};
        state.stage = 1;
        goStep(1, { silent: true });
        toast('工作台已重置');
      });
    }
  }

  async function init() {
    bindTabs();
    bindLayers();
    bindDialog();
    const saved = loadSaved();
    initForms(saved);

    if (saved && saved.results) state.results = saved.results;
    if (saved && saved.stage) state.stage = Number(saved.stage) || 1;

    bindWorkbench();

    await loadConfig();
    goStep(state.stage, { silent: true });
    updateSidebar();

    if (Object.keys(state.results).length) {
      const chainKeys = ['content', 'relation', 'ontology'];
      chainKeys.forEach((key) => {
        const index = STAGE_KEYS.indexOf(key) + 1;
        const node = $(`[data-chain-text="${key}"]`);
        if (node) node.textContent = chainText(index);
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
