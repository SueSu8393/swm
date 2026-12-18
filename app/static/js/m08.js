/* ==========================================================================
   m08.js — 可视化呈现工作台
   - 词云编码演示（字号 / 深浅）
   - 21 种图形缩略图与四类信息切换
   - 16K 大屏布局模拟（观看距离 / 总分结构）
   - 四环节流程状态机（本地持久化）
   - 大模型配置弹窗（OpenAI 兼容）
   - 结果渲染 / JSON 复制 / CSV 与 Markdown 导出
   ========================================================================== */
(() => {
  'use strict';

  const STORAGE_KEY = 'swm.m08.workbench.v1';
  const STAGE_NAMES = ['structure', 'charts', 'layout', 'impression'];
  const STAGE_LABELS = ['信息要素结构化', '图表选型', '视觉编排', '印象留存'];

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
  let cloudMode = 'size';
  let cloudSeed = 0;

  /* ----------------------------------------------------------------------
     工具
     ---------------------------------------------------------------------- */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function svgNode(markup) {
    const wrap = document.createElement('div');
    wrap.innerHTML = markup;
    return wrap.firstElementChild;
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
    const node = $('#m08-toast');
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
      `m08-${name}-${stamp()}.csv`,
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

  function pct(value) {
    const text = String(value || '').replace('%', '').trim();
    const number = Number.parseFloat(text);
    return Number.isFinite(number) && number > 0 ? number : 0;
  }

  /* ----------------------------------------------------------------------
     图形缩略图
     ---------------------------------------------------------------------- */
  const C = {
    cyan: '#22d3ee',
    teal: '#2dd4bf',
    violet: '#a78bfa',
    blue: '#60a5fa',
    amber: '#fbbf24',
    rose: '#fb7185',
    dim: 'rgba(148,190,230,.24)',
    faint: 'rgba(148,190,230,.12)',
  };

  const THUMBS = {
    'uneven-bar': `<svg viewBox="0 0 120 54" aria-hidden="true">
      <rect x="8" y="14" width="22" height="30" rx="1" fill="${C.cyan}" opacity=".55"/>
      <rect x="34" y="22" width="36" height="22" rx="1" fill="${C.violet}" opacity=".5"/>
      <rect x="74" y="8" width="14" height="36" rx="1" fill="${C.amber}" opacity=".5"/>
      <rect x="92" y="18" width="22" height="26" rx="1" fill="${C.blue}" opacity=".45"/>
      <path d="M6 46h108" stroke="${C.dim}" stroke-width="1"/></svg>`,
    table: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <rect x="10" y="8" width="100" height="38" rx="2" fill="none" stroke="${C.dim}"/>
      <path d="M10 18h100M10 28h100M10 38h100M34 8v38M60 8v38M88 8v38" stroke="${C.dim}" stroke-dasharray="2 2"/>
      <rect x="10" y="8" width="100" height="10" fill="${C.cyan}" opacity=".16"/></svg>`,
    bar: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <rect x="24" y="9" width="82" height="7" rx="2" fill="${C.cyan}" opacity=".55"/>
      <rect x="40" y="21" width="60" height="7" rx="2" fill="${C.teal}" opacity=".5"/>
      <rect x="16" y="33" width="48" height="7" rx="2" fill="${C.violet}" opacity=".45"/>
      <path d="M12 6v42" stroke="${C.dim}"/></svg>`,
    column: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <rect x="18" y="26" width="15" height="18" rx="1" fill="${C.cyan}" opacity=".55"/>
      <rect x="39" y="16" width="15" height="28" rx="1" fill="${C.teal}" opacity=".5"/>
      <rect x="60" y="22" width="15" height="22" rx="1" fill="${C.violet}" opacity=".5"/>
      <rect x="81" y="10" width="15" height="34" rx="1" fill="${C.amber}" opacity=".5"/>
      <path d="M12 44h96" stroke="${C.dim}"/></svg>`,
    radar: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <g transform="translate(60 27)">
        <path d="M0-20 17-6 11 17-11 17-17-6Z" fill="none" stroke="${C.dim}"/>
        <path d="M0-11 9-3 6 9-6 9-9-3Z" fill="none" stroke="${C.faint}"/>
        <path d="M0-20 14-2 4 12-13 8-9-10Z" fill="${C.cyan}" opacity=".18" stroke="${C.cyan}" stroke-width="1"/>
        <path d="M0 0v-20M0 0l17-6M0 0l11 17M0 0l-11 17M0 0l-17-6" stroke="${C.dim}" stroke-width=".7"/>
      </g></svg>`,
    line: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <path d="M14 38 34 30 54 33 74 18 94 22 110 12" fill="none" stroke="${C.cyan}" stroke-width="1.6"/>
      <path d="M14 44 34 40 54 34 74 32 94 26 110 24" fill="none" stroke="${C.violet}" stroke-width="1.4" stroke-dasharray="3 2"/></svg>`,
    scatter: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <g fill="${C.cyan}"><circle cx="24" cy="38" r="2"/><circle cx="36" cy="34" r="2.4"/><circle cx="48" cy="30" r="2"/><circle cx="62" cy="26" r="2.6"/><circle cx="76" cy="20" r="2.2"/><circle cx="92" cy="15" r="2.4"/></g>
      <g fill="${C.amber}" opacity=".8"><circle cx="30" cy="26" r="2"/><circle cx="70" cy="34" r="2"/></g>
      <path d="M16 42 106 12" stroke="${C.violet}" stroke-width="1" stroke-dasharray="3 3"/></svg>`,
    bubble: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <circle cx="32" cy="34" r="7" fill="${C.cyan}" opacity=".28" stroke="${C.cyan}"/>
      <circle cx="58" cy="26" r="10" fill="${C.violet}" opacity=".24" stroke="${C.violet}"/>
      <circle cx="86" cy="18" r="6" fill="${C.amber}" opacity=".28" stroke="${C.amber}"/>
      <circle cx="101" cy="33" r="4" fill="${C.teal}" opacity=".3" stroke="${C.teal}"/></svg>`,
    histogram: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <g fill="${C.cyan}" opacity=".5"><rect x="14" y="34" width="10" height="10"/><rect x="24" y="26" width="10" height="18"/><rect x="34" y="16" width="10" height="28"/><rect x="44" y="10" width="10" height="34"/><rect x="54" y="14" width="10" height="30"/><rect x="64" y="20" width="10" height="24"/><rect x="74" y="28" width="10" height="16"/><rect x="84" y="33" width="10" height="11"/><rect x="94" y="37" width="10" height="7"/></g></svg>`,
    normal: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <path d="M14 45C34 45 36 10 60 10s26 35 46 35" fill="${C.violet}" fill-opacity=".16" stroke="${C.violet}" stroke-width="1.4"/>
      <path d="M60 12v33" stroke="${C.cyan}" stroke-dasharray="3 3"/>
      <path d="M46 40h28" stroke="${C.cyan}" opacity=".6"/></svg>`,
    'scatter-dist': `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <g fill="${C.cyan}" opacity=".8"><circle cx="26" cy="18" r="1.8"/><circle cx="32" cy="26" r="2.2"/><circle cx="40" cy="34" r="2.6"/><circle cx="50" cy="38" r="2.2"/><circle cx="60" cy="40" r="1.8"/><circle cx="70" cy="38" r="2.2"/><circle cx="80" cy="33" r="2.6"/><circle cx="90" cy="25" r="2.2"/><circle cx="98" cy="18" r="1.8"/></g>
      <path d="M20 26C40 18 46 26 60 34s26 8 40 0" fill="none" stroke="${C.amber}" stroke-width="1" opacity=".6"/></svg>`,
    surface: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M14 40C34 18 86 18 108 40" fill="none" stroke="${C.violet}" stroke-width="1.2"/>
      <path d="M18 44C38 24 82 24 104 44" fill="none" stroke="${C.cyan}" stroke-width="1.2"/>
      <path d="M22 48C40 32 80 32 100 48" fill="none" stroke="${C.teal}" stroke-width="1.2" opacity=".7"/>
      <path d="M30 20 24 48M60 14v36M90 20 96 48" stroke="${C.dim}" stroke-width=".8"/></svg>`,
    'stacked-pct-col': `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100" stroke="${C.dim}"/>
      ${[18, 42, 66, 90].map((x) => `<g><rect x="${x}" y="10" width="14" height="10" fill="${C.cyan}" opacity=".6"/><rect x="${x}" y="20" width="14" height="12" fill="${C.violet}" opacity=".55"/><rect x="${x}" y="32" width="14" height="12" fill="${C.amber}" opacity=".5"/></g>`).join('')}</svg>`,
    'stacked-col': `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100" stroke="${C.dim}"/>
      <g><rect x="18" y="28" width="14" height="16" fill="${C.cyan}" opacity=".6"/><rect x="18" y="20" width="14" height="8" fill="${C.violet}" opacity=".55"/><rect x="18" y="14" width="14" height="6" fill="${C.amber}" opacity=".5"/></g>
      <g><rect x="42" y="24" width="14" height="20" fill="${C.cyan}" opacity=".6"/><rect x="42" y="14" width="14" height="10" fill="${C.violet}" opacity=".55"/><rect x="42" y="8" width="14" height="6" fill="${C.amber}" opacity=".5"/></g>
      <g><rect x="66" y="30" width="14" height="14" fill="${C.cyan}" opacity=".6"/><rect x="66" y="22" width="14" height="8" fill="${C.violet}" opacity=".55"/><rect x="66" y="16" width="14" height="6" fill="${C.amber}" opacity=".5"/></g>
      <g><rect x="90" y="26" width="14" height="18" fill="${C.cyan}" opacity=".6"/><rect x="90" y="18" width="14" height="8" fill="${C.violet}" opacity=".55"/><rect x="90" y="12" width="14" height="6" fill="${C.amber}" opacity=".5"/></g></svg>`,
    'stacked-pct-area': `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <path d="M12 46 32 30 52 32 72 24 92 26 108 20V46Z" fill="${C.cyan}" opacity=".4"/>
      <path d="M12 30 32 30 52 32 72 24 92 26 108 20V14L92 16 72 14 52 20 32 18 12 20Z" fill="${C.violet}" opacity=".4"/>
      <path d="M12 20 32 18 52 20 72 14 92 16 108 14V12L92 10 72 8 52 14 32 12 12 14Z" fill="${C.amber}" opacity=".35"/></svg>`,
    'stacked-area': `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100M10 8v38" stroke="${C.dim}"/>
      <path d="M12 44 34 36 56 38 78 26 100 30 108 22V46H12Z" fill="${C.cyan}" opacity=".4"/>
      <path d="M12 36 34 30 56 28 78 20 100 22 108 16V22L100 30 78 26 56 38 34 36 12 44Z" fill="${C.violet}" opacity=".4"/>
      <path d="M12 28 34 20 56 22 78 12 100 16 108 10V16L100 22 78 20 56 28 34 30 12 36Z" fill="${C.amber}" opacity=".32"/></svg>`,
    pie: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <g transform="translate(60 27)">
        <circle r="20" fill="${C.cyan}" opacity=".5"/>
        <path d="M0 0 0-20A20 20 0 0 1 19 6Z" fill="${C.violet}" opacity=".6"/>
        <path d="M0 0 19 6A20 20 0 0 1-12 16Z" fill="${C.amber}" opacity=".7"/>
        <circle r="20" fill="none" stroke="${C.dim}"/></g></svg>`,
    waterfall: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100" stroke="${C.dim}"/>
      <rect x="16" y="16" width="12" height="30" fill="${C.cyan}" opacity=".5"/>
      <rect x="32" y="10" width="12" height="22" fill="${C.teal}" opacity=".5"/>
      <rect x="48" y="18" width="12" height="14" fill="${C.violet}" opacity=".5"/>
      <rect x="64" y="12" width="12" height="20" fill="${C.amber}" opacity=".5"/>
      <rect x="80" y="8" width="12" height="14" fill="${C.rose}" opacity=".45"/>
      <rect x="96" y="10" width="12" height="36" fill="${C.cyan}" opacity=".65"/>
      <path d="M22 16h10M38 10h10M54 18h10M70 12h10M86 8h10" stroke="${C.dim}" stroke-dasharray="2 2"/></svg>`,
    composite: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M10 46h100" stroke="${C.dim}"/>
      <g><rect x="16" y="10" width="16" height="36" fill="${C.cyan}" opacity=".55"/><rect x="16" y="10" width="16" height="12" fill="${C.violet}" opacity=".5"/><rect x="16" y="10" width="16" height="5" fill="${C.amber}" opacity=".6"/></g>
      <g><rect x="40" y="16" width="16" height="30" fill="${C.cyan}" opacity=".55"/><rect x="40" y="16" width="16" height="10" fill="${C.violet}" opacity=".5"/><rect x="40" y="16" width="16" height="4" fill="${C.amber}" opacity=".6"/></g>
      <g><rect x="64" y="12" width="16" height="34" fill="${C.cyan}" opacity=".55"/><rect x="64" y="12" width="16" height="14" fill="${C.violet}" opacity=".5"/><rect x="64" y="12" width="16" height="6" fill="${C.amber}" opacity=".6"/></g>
      <g><rect x="88" y="20" width="16" height="26" fill="${C.cyan}" opacity=".55"/><rect x="88" y="20" width="16" height="9" fill="${C.violet}" opacity=".5"/><rect x="88" y="20" width="16" height="4" fill="${C.amber}" opacity=".6"/></g></svg>`,
    treemap: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <rect x="10" y="8" width="60" height="38" rx="1" fill="${C.cyan}" opacity=".28" stroke="${C.cyan}" stroke-opacity=".4"/>
      <rect x="72" y="8" width="38" height="20" rx="1" fill="${C.violet}" opacity=".26" stroke="${C.violet}" stroke-opacity=".4"/>
      <rect x="72" y="30" width="18" height="16" rx="1" fill="${C.amber}" opacity=".24" stroke="${C.amber}" stroke-opacity=".35"/>
      <rect x="92" y="30" width="18" height="16" rx="1" fill="${C.teal}" opacity=".24" stroke="${C.teal}" stroke-opacity=".35"/>
      <path d="M10 30h60M30 8v38" stroke="${C.dim}"/></svg>`,
    map: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M12 16 44 10 78 16 108 10V38L78 44 44 38 12 44Z" fill="rgba(96,165,250,.12)" stroke="${C.blue}" stroke-width="1"/>
      <path d="M44 10v28M78 16v28" stroke="${C.dim}"/>
      <circle cx="58" cy="26" r="3" fill="${C.cyan}"/><circle cx="70" cy="33" r="2.2" fill="${C.amber}"/>
      <circle cx="90" cy="22" r="2.2" fill="${C.teal}"/></svg>`,
    sankey: `<svg viewBox="0 0 120 54" aria-hidden="true">
      <path d="M14 12h12v10H14Z" fill="${C.cyan}" opacity=".7"/>
      <path d="M14 28h12v14H14Z" fill="${C.violet}" opacity=".7"/>
      <path d="M58 8h10v38H58Z" fill="${C.blue}" opacity=".6"/>
      <path d="M96 14h10v10H96Z" fill="${C.amber}" opacity=".7"/>
      <path d="M96 30h10v12H96Z" fill="${C.teal}" opacity=".7"/>
      <path d="M26 17C42 17 44 20 58 18V28C44 30 42 33 26 35Z" fill="${C.cyan}" opacity=".22"/>
      <path d="M68 18C82 18 84 17 96 19V25C84 25 82 27 68 30Z" fill="${C.blue}" opacity=".22"/>
      <path d="M68 36C82 36 84 34 96 36V42C84 42 82 44 68 44Z" fill="${C.blue}" opacity=".18"/></svg>`,
  };

  const NAME_TO_THUMB = {
    矩形树图: 'treemap',
    树图: 'treemap',
    地图: 'map',
    桑基图: 'sankey',
    分组柱形图: 'column',
    柱形图: 'column',
    条形图: 'bar',
    饼图: 'pie',
    雷达图: 'radar',
    曲线图: 'line',
    折线图: 'line',
    散点图: 'scatter',
    气泡图: 'bubble',
    直方图: 'histogram',
    正态分布图: 'normal',
    曲面图: 'surface',
    堆积面积图: 'stacked-area',
    堆积柱形图: 'stacked-col',
    堆积百分比柱形图: 'stacked-pct-col',
    堆积百分比面积图: 'stacked-pct-area',
    瀑布图: 'waterfall',
    复合堆积百分比柱形图: 'composite',
    表格: 'table',
    不等宽柱形图: 'uneven-bar',
  };

  function thumbKeyByName(name) {
    if (!name) return 'column';
    if (NAME_TO_THUMB[name]) return NAME_TO_THUMB[name];
    const hit = Object.keys(NAME_TO_THUMB).find((key) => name.includes(key));
    return hit ? NAME_TO_THUMB[hit] : 'column';
  }

  function thumbMarkup(key) {
    return THUMBS[key] || THUMBS.column;
  }

  /* ----------------------------------------------------------------------
     词云演示
     ---------------------------------------------------------------------- */
  const CLOUD_ROTATIONS = [0, 0, -8, 0, 9, 0, -5, 0, 7, 0, -10, 0, 5, 0];

  function initWordCloud() {
    const cloud = $('[data-wc-cloud]');
    const table = $('.m08-wc__table');
    if (!cloud || !table) return;

    const words = $$('tbody tr', table).map((row) => {
      const cells = $$('td', row);
      return {
        name: cells[0] ? cells[0].textContent.trim() : '',
        freq: Number.parseFloat(cells[1] ? cells[1].textContent : '0') || 0,
        weight: Number.parseFloat(cells[2] ? cells[2].textContent : '0') || 0,
      };
    }).filter((word) => word.name);

    if (!words.length) return;

    const maxFreq = Math.max(...words.map((word) => word.freq));
    const minFreq = Math.min(...words.map((word) => word.freq));
    const maxWeight = Math.max(...words.map((word) => word.weight));
    const minWeight = Math.min(...words.map((word) => word.weight));
    const colors = ['#67e8f9', '#a5f3fc', '#c4b5fd', '#7dd3fc', '#fcd34d', '#5eead4'];

    function render() {
      cloud.textContent = '';
      const ordered = words.slice();
      if (cloudSeed) {
        for (let index = ordered.length - 1; index > 0; index -= 1) {
          const swap = (cloudSeed * 7 + index * 13) % (index + 1);
          [ordered[index], ordered[swap]] = [ordered[swap], ordered[index]];
        }
      }

      ordered.forEach((word, index) => {
        const span = el('span', '', word.name);
        const sizeT = maxFreq === minFreq ? 1 : (word.freq - minFreq) / (maxFreq - minFreq);
        const depthT = maxWeight === minWeight ? 1 : (word.weight - minWeight) / (maxWeight - minWeight);

        if (cloudMode === 'size') {
          span.style.fontSize = `${14 + sizeT * 36}px`;
          span.style.color = colors[index % colors.length];
          span.style.opacity = String(0.5 + sizeT * 0.5);
        } else {
          span.style.fontSize = `${18 + ((index * 5) % 10)}px`;
          span.style.color = `hsl(${190 + depthT * 70} 82% ${46 + depthT * 34}%)`;
          span.style.opacity = String(0.36 + depthT * 0.64);
        }

        const rotation = CLOUD_ROTATIONS[(index + cloudSeed) % CLOUD_ROTATIONS.length];
        span.style.transform = `rotate(${rotation}deg)`;
        span.title = `${word.name} · 词频 ${word.freq} · 权重 ${word.weight.toFixed(3)}`;
        cloud.appendChild(span);
      });
    }

    $$('[data-wc-mode]').forEach((button) => {
      button.addEventListener('click', () => {
        cloudMode = button.dataset.wcMode;
        $$('[data-wc-mode]').forEach((item) => {
          const active = item === button;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-pressed', String(active));
        });
        const note = $('[data-wc-note]');
        if (note) {
          note.textContent =
            cloudMode === 'size'
              ? '字号 = 基础字号 + 词频 / 最大词频 × 字号区间；同一套数据换一种编码，读者的第一眼落点就会改变。'
              : '深浅 = 权重映射到明度与透明度：字号统一后，读者会先扫到最亮、最实的词，但精确比较变弱。';
        }
        render();
      });
    });

    const shuffle = $('[data-wc-shuffle]');
    if (shuffle) {
      shuffle.addEventListener('click', () => {
        cloudSeed = (cloudSeed + 1) % 97;
        render();
      });
    }

    render();
  }

  /* ----------------------------------------------------------------------
     图表分类切换 + 缩略图
     ---------------------------------------------------------------------- */
  function initChartTabs() {
    $$('.m08-thumb[data-thumb]').forEach((node) => {
      node.appendChild(svgNode(thumbMarkup(node.dataset.thumb)));
    });

    const tabs = $$('[data-chart-tab]');
    const panels = $$('[data-chart-panel]');
    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const key = tab.dataset.chartTab;
        tabs.forEach((item) => {
          const active = item === tab;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-selected', String(active));
        });
        panels.forEach((panel) => {
          panel.hidden = panel.dataset.chartPanel !== key;
        });
      });
    });
  }

  /* ----------------------------------------------------------------------
     16K 大屏模拟
     ---------------------------------------------------------------------- */
  function initWall() {
    const grid = $('.m08-wall__grid');
    if (!grid) return;

    const cells = [];
    for (let row = 0; row < 2; row += 1) {
      for (let col = 0; col < 8; col += 1) {
        const cell = el('div', 'm08-wall__cell');
        cell.dataset.col = String(col);
        cell.dataset.row = String(row);
        grid.appendChild(cell);
        cells.push(cell);
      }
    }

    const distance = $('[data-wall-distance]');
    const mode = $('[data-wall-mode]');
    const readout = $('[data-wall-readout]');
    const distanceLabel = $('[data-wall-distance-label]');
    if (!distance || !mode) return;

    function render() {
      const meters = Number(distance.value);
      const effective = Math.max(4, Math.min(8, Math.round(14 - meters)));
      const comfortable = Math.max(2, Math.min(4, Math.round(effective / 2)));
      const focusMode = mode.value === 'focus';

      cells.forEach((cell) => {
        const col = Number(cell.dataset.col);
        const distanceFromCenter = Math.abs(col - 3.5);
        cell.classList.remove('is-focus', 'is-second', 'is-third', 'is-out');

        if (focusMode) {
          if (distanceFromCenter < 1) {
            cell.classList.add('is-focus');
            cell.dataset.label = cell.dataset.row === '0' ? '视觉中心' : '总指标';
          } else if (distanceFromCenter < 2.5) {
            cell.classList.add('is-second');
            cell.dataset.label = '次中心';
          } else {
            cell.classList.add('is-third');
            cell.dataset.label = '次次中心';
          }
        } else {
          if (distanceFromCenter < comfortable / 2) {
            cell.classList.add('is-focus');
            cell.dataset.label = '舒适';
          } else if (distanceFromCenter < effective / 2) {
            cell.classList.add('is-second');
            cell.dataset.label = '有效';
          } else {
            cell.classList.add('is-out');
            cell.dataset.label = '视野外';
          }
        }
      });

      if (distanceLabel) distanceLabel.textContent = `${meters} m`;
      if (readout) {
        readout.textContent = focusMode
          ? `总分结构 · 视觉中心 2 列 · 次中心 4 列`
          : `有效视野约 ${effective} 列 · 舒适视野约 ${comfortable} 列`;
      }
    }

    distance.addEventListener('input', () => {
      if (mode.value === 'focus') mode.value = 'fov';
      render();
    });
    mode.addEventListener('change', render);
    render();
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
    const base = {
      domain: forms.domain,
      task: forms.task,
      audience: forms.audience,
      medium: forms.medium,
    };
    const structure = state.results[1] && state.results[1].data;
    const charts = state.results[2] && state.results[2].data;
    const layout = state.results[3] && state.results[3].data;

    if (stage === 1) {
      return {
        ...base,
        material: forms.material,
        source: forms.source,
      };
    }
    if (stage === 2) {
      return {
        ...base,
        focus: forms.focus,
        chart_material: forms.chart_material,
        structure_result: structure || {},
      };
    }
    if (stage === 3) {
      return {
        ...base,
        scene: forms.scene,
        layout_material: forms.layout_material,
        structure_result: structure || {},
        charts_result: charts || {},
      };
    }
    return {
      ...base,
      mark_hint: forms.mark_hint,
      scope: forms.scope,
      impression_material: forms.impression_material,
      structure_result: structure || {},
      charts_result: charts || {},
      layout_result: layout || {},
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
      const charts = state.results[2] && state.results[2].data;
      count.textContent = String(charts ? (charts.charts || []).length : 0);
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
     结果渲染：通用构件
     ---------------------------------------------------------------------- */
  function resultTitle(stage) {
    const data = state.results[stage] && state.results[stage].data;
    if (!data) return STAGE_LABELS[stage - 1];
    if (stage === 1) return data.topic || '信息要素结构化';
    if (stage === 2) return data.primary || '图表选型';
    if (stage === 3) return (data.capture && data.capture.headline) || '视觉编排';
    return (data.mark && data.mark.name) || '印象留存';
  }

  function buildResHead(stage, eyebrow) {
    const result = state.results[stage];
    const data = result && result.data;
    const head = el('div', 'm08-res__head');
    const copy = el('div');
    copy.appendChild(el('p', 'eyebrow', eyebrow));
    copy.appendChild(el('h3', '', resultTitle(stage)));

    if (stage === 1 && data) {
      const sub = el('p', 'm08-res__sub', data.scenario || '');
      copy.appendChild(sub);
    }
    if (stage === 2 && data && data.focus) {
      copy.appendChild(el('p', 'm08-res__sub', data.focus));
    }
    if (stage === 3 && data && data.layout && data.layout.structure) {
      copy.appendChild(el('p', 'm08-res__sub', data.layout.structure));
    }
    if (stage === 4 && data && data.mark && data.mark.content) {
      copy.appendChild(el('p', 'm08-res__sub', data.mark.content));
    }
    head.appendChild(copy);

    const meta = el('div', 'm08-res__meta');
    if (result) {
      const badge = el('span', 'm08-source', result.source === 'sample' ? '样例数据' : result.model || '大模型');
      if (result.source === 'sample') badge.classList.add('m08-source--sample');
      badge.title = result.note || (result.provider ? `provider: ${result.provider}` : '');
      meta.appendChild(badge);
      if (result.elapsed_ms !== undefined && result.source !== 'sample') {
        meta.appendChild(el('span', 'm08-res__elapsed', `${result.elapsed_ms} ms`));
      }
    }
    head.appendChild(meta);
    return head;
  }

  function buildTools(stage) {
    const tools = el('div', 'm08-res__tools');

    const copyButton = el('button', 'm08-res__tool', '复制 JSON');
    copyButton.type = 'button';
    copyButton.addEventListener('click', () => {
      const result = state.results[stage];
      if (result) copyText(JSON.stringify(result.data, null, 2));
    });
    tools.appendChild(copyButton);

    if (stage === 2) {
      const button = el('button', 'm08-res__tool', '导出选型 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[2];
        if (!result) return;
        const headers = ['优先级', '图形', '信息类别', '变量数', '字段', '选择理由'];
        const rows = (result.data.charts || []).map((item) => ({
          优先级: item.priority,
          图形: item.name,
          信息类别: item.family,
          变量数: item.variables,
          字段: (item.fields || []).join(' / '),
          选择理由: item.why,
        }));
        exportCsv('chart-selection', headers, rows);
      });
      tools.appendChild(button);
    }

    if (stage === 3) {
      const button = el('button', 'm08-res__tool', '导出配色 CSV');
      button.type = 'button';
      button.addEventListener('click', () => {
        const result = state.results[3];
        if (!result) return;
        const headers = ['色彩', 'HEX', '用途', '占比'];
        const rows = (result.data.palette || []).map((item) => ({
          色彩: item.name,
          HEX: item.hex,
          用途: item.usage,
          占比: item.ratio,
        }));
        exportCsv('palette', headers, rows);
      });
      tools.appendChild(button);
    }

    if (stage === 4) {
      const button = el('button', 'm08-res__tool', '导出规范 .md');
      button.type = 'button';
      button.addEventListener('click', exportReport);
      tools.appendChild(button);
    }

    return tools;
  }

  function block(label, child) {
    const wrap = el('div', 'm08-res__block');
    wrap.appendChild(el('p', 'm08-res__label', label));
    if (typeof child === 'string') {
      wrap.appendChild(el('p', 'm08-res__text', child));
    } else if (child) {
      wrap.appendChild(child);
    }
    return wrap;
  }

  function tags(items) {
    const wrap = el('div', 'm08-tags');
    items.forEach((item) => {
      if (!item) return;
      wrap.appendChild(el('span', 'm08-tag', item));
    });
    return wrap;
  }

  function renderStructure(data) {
    const root = el('div', 'm08-res');
    root.appendChild(buildResHead(1, 'STEP 01 · 信息要素'));

    const tools = buildTools(1);
    root.insertBefore(tools, root.children[1] || null);

    if (data.summary) {
      root.appendChild(block('新知识信息摘要', data.summary));
    }

    const elements = el('div', 'm08-elements');
    (data.elements || []).forEach((item) => {
      const row = el('div', 'm08-el');
      const name = el('div', 'm08-el__name');
      name.appendChild(el('span', 'm08-el__kind', item.kind || '要素'));
      name.appendChild(el('strong', '', item.name));
      row.appendChild(name);
      row.appendChild(el('span', 'm08-el__weight', `${item.weight}`));
      const bar = el('div', 'm08-el__bar');
      const fill = el('i');
      fill.style.width = `${Math.max(4, Math.min(100, item.weight))}%`;
      bar.appendChild(fill);
      row.appendChild(bar);
      if (item.note) row.appendChild(el('p', 'm08-el__note', item.note));
      elements.appendChild(row);
    });
    root.appendChild(block('知识要素与权重', elements));

    if ((data.relations || []).length) {
      const relations = el('div', 'm08-relations');
      data.relations.forEach((item) => {
        const row = el('div', 'm08-rel');
        row.appendChild(el('b', '', item.source));
        row.appendChild(el('em', '', item.relation));
        row.appendChild(el('b', '', item.target));
        row.appendChild(el('span', '', `强度 ${item.strength}`));
        relations.appendChild(row);
      });
      root.appendChild(block('要素关系', relations));
    }

    if ((data.info_types || []).length) {
      const info = el('div', 'm08-info-types');
      data.info_types.forEach((item) => {
        const card = el('div', 'm08-info');
        const top = el('div', 'm08-info__top');
        top.appendChild(el('strong', '', item.type));
        top.appendChild(el('span', '', `${item.score}`));
        card.appendChild(top);
        const bar = el('div', 'm08-info__bar');
        const fill = el('i');
        fill.style.width = `${Math.max(4, Math.min(100, item.score))}%`;
        bar.appendChild(fill);
        card.appendChild(bar);
        if (item.reason) card.appendChild(el('p', 'm08-info__reason', item.reason));
        info.appendChild(card);
      });
      root.appendChild(block('四类信息匹配度', info));
    }

    if (data.variables) {
      const parts = [];
      parts.push(`变量数 ${data.variables.count}`);
      (data.variables.dimensions || []).forEach((item) => parts.push(item));
      if (data.variables.series) parts.push(data.variables.series);
      root.appendChild(block('变量与维度', tags(parts)));
    }

    if (data.decision) {
      const callout = el('p', 'm08-res__text');
      callout.appendChild(el('strong', '', '呈现判断：'));
      callout.appendChild(document.createTextNode(data.decision));
      root.appendChild(block('呈现决策', callout));
    }

    return root;
  }

  function renderCharts(data) {
    const root = el('div', 'm08-res');
    root.appendChild(buildResHead(2, 'STEP 02 · 图表选型'));

    const tools = buildTools(2);
    root.insertBefore(tools, root.children[1] || null);

    if (data.primary) {
      const primary = el('div', 'm08-primary');
      primary.appendChild(el('span', '', 'PRIMARY'));
      primary.appendChild(el('strong', '', data.primary));
      root.appendChild(primary);
    }

    const list = el('div', 'm08-chart-list');
    (data.charts || []).forEach((item) => {
      const row = el('div', 'm08-chart-row');
      row.appendChild(el('span', 'm08-chart-row__rank', String(item.priority).padStart(2, '0')));

      const thumb = el('div', 'm08-chart-row__thumb');
      thumb.appendChild(svgNode(thumbMarkup(thumbKeyByName(item.name))));
      row.appendChild(thumb);

      const body = el('div', 'm08-chart-row__body');
      const top = el('div', 'm08-chart-row__top');
      top.appendChild(el('strong', '', item.name));
      top.appendChild(el('em', '', item.family || '构成'));
      top.appendChild(el('span', '', `${item.variables} 变量`));
      body.appendChild(top);
      if (item.why) body.appendChild(el('p', 'm08-chart-row__why', item.why));
      if ((item.fields || []).length) {
        const fields = el('div', 'm08-chart-row__fields');
        item.fields.forEach((field) => fields.appendChild(el('span', '', field)));
        body.appendChild(fields);
      }
      row.appendChild(body);
      list.appendChild(row);
    });
    root.appendChild(block('推荐图形（按优先级）', list));

    if ((data.matrix || []).length) {
      const table = el('table', 'm08-table');
      const thead = el('thead');
      const headRow = el('tr');
      ['信息类别', '变量数', '候选图形'].forEach((text) => headRow.appendChild(el('th', '', text)));
      thead.appendChild(headRow);
      table.appendChild(thead);
      const tbody = el('tbody');
      data.matrix.forEach((item) => {
        const row = el('tr');
        row.appendChild(el('td', '', item.info_type));
        row.appendChild(el('td', '', item.variable_count));
        row.appendChild(el('td', '', item.candidate));
        tbody.appendChild(row);
      });
      table.appendChild(tbody);
      root.appendChild(block('选型对照表', table));
    }

    if ((data.avoid || []).length) {
      const avoid = el('ul', 'm08-avoid');
      data.avoid.forEach((item) => {
        const li = el('li');
        li.appendChild(el('strong', '', item.name));
        li.appendChild(document.createTextNode(` — ${item.reason}`));
        avoid.appendChild(li);
      });
      root.appendChild(block('不采用与原因', avoid));
    }

    if (data.conclusion) root.appendChild(block('选型结论', data.conclusion));
    return root;
  }

  function renderLayout(data) {
    const root = el('div', 'm08-res');
    root.appendChild(buildResHead(3, 'STEP 03 · 视觉编排'));

    const tools = buildTools(3);
    root.insertBefore(tools, root.children[1] || null);

    const capture = data.capture || {};
    const captureItems = [
      ['首屏主张', capture.headline],
      ['主视觉', capture.hero],
      ['对比手法', capture.contrast],
      ['重复与统一', capture.repetition],
      ['工艺与材料', capture.material],
      ['瞩目窗口', capture.seconds],
      ['角色场景', capture.scene],
    ].filter((item) => item[1]);

    if (captureItems.length) {
      const grid = el('div', 'm08-capture');
      captureItems.forEach(([label, value], index) => {
        const item = el('dl', 'm08-capture-item');
        if (index === captureItems.length - 1 && captureItems.length % 2 === 1) {
          item.classList.add('m08-capture-item--wide');
        }
        item.appendChild(el('dt', '', label));
        item.appendChild(el('dd', '', value));
        grid.appendChild(item);
      });
      root.appendChild(block('视觉捕捉', grid));
    }

    if ((data.palette || []).length) {
      const palette = el('div', 'm08-palette');
      data.palette.forEach((item) => {
        const row = el('div', 'm08-swatch');
        const chip = el('i', 'm08-swatch__chip');
        chip.style.background = item.hex;
        row.appendChild(chip);
        row.appendChild(el('span', 'm08-swatch__name', item.name));
        row.appendChild(el('span', 'm08-swatch__usage', item.usage || ''));
        row.appendChild(el('span', 'm08-swatch__ratio', item.ratio || ''));
        palette.appendChild(row);
      });
      root.appendChild(block('色彩方案', palette));
    }

    if (data.layout) {
      const layout = data.layout;
      const wrap = el('div', 'm08-zones');

      if (layout.focal) {
        wrap.appendChild(el('p', 'm08-res__text', `视觉中心：${layout.focal}`));
      }

      const zones = layout.zones || [];
      if (zones.length) {
        const bar = el('div', 'm08-zone-bar');
        const colors = ['#22d3ee', '#60a5fa', '#a78bfa', '#fbbf24', '#2dd4bf', '#fb7185'];
        let total = zones.reduce((sum, item) => sum + pct(item.ratio), 0);
        if (!total) total = zones.length;
        zones.forEach((item, index) => {
          const piece = el('i');
          const ratio = pct(item.ratio) || 1;
          piece.style.width = `${(ratio / total) * 100}%`;
          piece.style.background = colors[index % colors.length];
          if ((ratio / total) * 100 > 9) piece.textContent = item.zone;
          bar.appendChild(piece);
        });
        wrap.appendChild(bar);

        zones.forEach((item) => {
          const row = el('div', 'm08-zone-row');
          row.appendChild(el('b', '', item.zone));
          row.appendChild(el('span', '', `${item.ratio || ''} · ${item.role || ''} · ${item.content || ''}`));
          wrap.appendChild(row);
        });
      }

      if (layout.rows || layout.cols) {
        wrap.appendChild(el('p', 'm08-res__text', `栅格：${layout.rows || ''} × ${layout.cols || ''}`));
      }

      root.appendChild(block('版式结构', wrap));
    }

    if ((data.flow || []).length) {
      const flow = el('div', 'm08-flow');
      data.flow.forEach((item) => {
        const row = el('div', 'm08-flow-item');
        row.appendChild(el('span', 'm08-flow-item__idx', item.order || ''));
        const body = el('div', 'm08-flow-item__body');
        body.appendChild(el('strong', '', [item.path, item.element].filter(Boolean).join(' · ')));
        if (item.logic) body.appendChild(el('em', '', item.logic));
        row.appendChild(body);
        flow.appendChild(row);
      });
      root.appendChild(block('视觉流程', flow));
    }

    if ((data.interaction || []).length) {
      const list = el('div', 'm08-interactions');
      data.interaction.forEach((item) => {
        const row = el('div', 'm08-interaction');
        row.appendChild(el('b', '', item.trigger));
        row.appendChild(el('span', '', `${item.response || ''}${item.purpose ? ` · ${item.purpose}` : ''}`));
        list.appendChild(row);
      });
      root.appendChild(block('交互设计', list));
    }

    if (data.conclusion) root.appendChild(block('编排结论', data.conclusion));
    return root;
  }

  function buildOnepager() {
    const layout = state.results[3] && state.results[3].data;
    const charts = state.results[2] && state.results[2].data;
    const structure = state.results[1] && state.results[1].data;
    const impression = state.results[4] && state.results[4].data;
    const palette = (layout && layout.palette) || [];
    const zones = (layout && layout.layout && layout.layout.zones) || [];

    const wrap = el('div', 'm08-onepager');
    const head = el('div', 'm08-onepager__head');
    head.appendChild(el('p', '', '呈现方案总览 · ONE-PAGER PREVIEW'));
    head.appendChild(el('span', '', (structure && structure.medium) || ''));
    wrap.appendChild(head);

    const body = el('div', 'm08-onepager__body');
    const canvas = el('div', 'm08-onepager__canvas');

    const strip = el('div', 'm08-onepager__strip');
    palette.slice(0, 6).forEach((item) => {
      const chip = el('i');
      chip.style.background = item.hex;
      chip.style.flex = '1';
      strip.appendChild(chip);
    });
    canvas.appendChild(strip);

    const main = el('div', 'm08-onepager__main');
    const halfA = el('div', 'm08-onepager__half');
    halfA.appendChild(el('strong', '', (zones[1] && zones[1].zone) || '主区 A'));
    halfA.appendChild(el('span', '', (zones[1] && zones[1].role) || '发展类内容'));
    const halfB = el('div', 'm08-onepager__half m08-onepager__half--b');
    halfB.appendChild(el('strong', '', (zones[2] && zones[2].zone) || '主区 B'));
    halfB.appendChild(el('span', '', (zones[2] && zones[2].role) || '监管类内容'));
    main.appendChild(halfA);
    main.appendChild(halfB);
    canvas.appendChild(main);

    if (impression && impression.mark) {
      canvas.appendChild(el('span', 'm08-onepager__mark', impression.mark.name));
    }
    body.appendChild(canvas);

    const side = el('div', 'm08-onepager__side');
    const paletteLine = el('div', 'm08-onepager__palette');
    palette.slice(0, 6).forEach((item) => {
      const chip = el('i');
      chip.style.background = item.hex;
      chip.title = `${item.name} ${item.hex}`;
      paletteLine.appendChild(chip);
    });
    side.appendChild(paletteLine);

    const primary = el('p');
    primary.appendChild(el('b', '', '主图形：'));
    primary.appendChild(document.createTextNode((charts && charts.primary) || '—'));
    side.appendChild(primary);

    const headline = el('p');
    headline.appendChild(el('b', '', '首屏：'));
    headline.appendChild(document.createTextNode((layout && layout.capture && layout.capture.headline) || '—'));
    side.appendChild(headline);

    const mark = el('p');
    mark.appendChild(el('b', '', '标识：'));
    mark.appendChild(document.createTextNode((impression && impression.mark && impression.mark.position) || '—'));
    side.appendChild(mark);

    const checklist = (impression && impression.checklist) || [];
    const passed = checklist.filter((item) => item.pass).length;
    const passLine = el('p');
    passLine.appendChild(el('b', '', '验收：'));
    passLine.appendChild(document.createTextNode(`${passed} / ${checklist.length} 项通过`));
    side.appendChild(passLine);

    body.appendChild(side);
    wrap.appendChild(body);
    return wrap;
  }

  function renderImpression(data) {
    const root = el('div', 'm08-res');
    root.appendChild(buildResHead(4, 'STEP 04 · 印象留存'));

    const tools = buildTools(4);
    root.insertBefore(tools, root.children[1] || null);

    if (data.mark) {
      const mark = data.mark;
      const card = el('div', 'm08-markcard');
      const brand = el('div', 'm08-markcard__brand');
      brand.appendChild(el('span', 'm08-mark__seal', '藏'));
      brand.appendChild(el('strong', '', mark.name || '标识'));
      brand.appendChild(el('em', '', 'PRODUCT MARK'));
      card.appendChild(brand);

      const body = el('div', 'm08-markcard__body');
      [
        ['理念', mark.content],
        ['位置', mark.position],
        ['频次', mark.frequency],
        ['处理', mark.style],
      ].forEach(([label, value]) => {
        if (!value) return;
        const line = el('p');
        line.appendChild(el('b', '', `${label}：`));
        line.appendChild(document.createTextNode(value));
        body.appendChild(line);
      });
      card.appendChild(body);
      root.appendChild(block('标识设计', card));
    }

    if ((data.footprint || []).length) {
      const list = el('ul', 'm08-footprint');
      data.footprint.forEach((item) => {
        const row = el('li');
        row.appendChild(el('b', '', item.page));
        row.appendChild(el('span', '', item.placement));
        row.appendChild(el('span', '', item.note));
        list.appendChild(row);
      });
      root.appendChild(block('落位清单', list));
    }

    if ((data.checklist || []).length) {
      const list = el('div', 'm08-checklist');
      data.checklist.forEach((item) => {
        const row = el('div', `m08-check-item ${item.pass ? 'is-pass' : 'is-fail'}`);
        row.appendChild(el('span', 'm08-check-item__mark', item.pass ? '✓' : '!'));
        const body = el('div', 'm08-check-item__body');
        body.appendChild(el('strong', '', item.item));
        body.appendChild(el('span', '', item.standard || ''));
        row.appendChild(body);
        list.appendChild(row);
      });
      root.appendChild(block('验收清单', list));
    }

    if (data.deliverable) {
      const grid = el('dl', 'm08-deliverable');
      [
        ['交付物', data.deliverable.name],
        ['组成', data.deliverable.format],
        ['交付对象', data.deliverable.audience],
      ].forEach(([label, value]) => {
        if (!value) return;
        const item = el('div');
        item.appendChild(el('dt', '', label));
        item.appendChild(el('dd', '', value));
        grid.appendChild(item);
      });
      root.appendChild(block('交付物', grid));
    }

    root.appendChild(buildOnepager());

    if (data.conclusion) root.appendChild(block('结论', data.conclusion));
    return root;
  }

  function renderResult() {
    const node = $('[data-result]');
    if (!node) return;
    const stage = state.stage;
    const result = state.results[stage];
    node.textContent = '';

    if (state.busyStage === stage) {
      node.appendChild(buildPending(stage));
      return;
    }
    if (state.errors[stage]) {
      const error = el('div', 'm08-error');
      error.appendChild(el('strong', '', '生成失败'));
      error.appendChild(el('p', '', state.errors[stage]));
      const hint = el('p', '', '可以重试，或点击「用内置样例」先查看完整结果。');
      error.appendChild(hint);
      node.appendChild(error);
      return;
    }
    if (!result) {
      const empty = el('div', 'm08-result__empty');
      const icon = el('span', 'm08-result__icon');
      icon.innerHTML = '<svg viewBox="0 0 48 48"><path d="M6 24c6-8 12-12 18-12s12 4 18 12c-6 8-12 12-18 12S12 32 6 24Z" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="24" cy="24" r="6" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="24" cy="24" r="2" fill="currentColor"/></svg>';
      empty.appendChild(icon);
      empty.appendChild(el('strong', '', '等待生成'));
      empty.appendChild(el('p', '', '配置大模型后由模型生成；未配置时自动使用内置案例数据，方便先看完整效果。'));
      node.appendChild(empty);
      return;
    }

    const data = result.data;
    if (stage === 1) node.appendChild(renderStructure(data));
    else if (stage === 2) node.appendChild(renderCharts(data));
    else if (stage === 3) node.appendChild(renderLayout(data));
    else node.appendChild(renderImpression(data));
  }

  function buildPending(stage) {
    const wrap = el('div', 'm08-res');
    wrap.appendChild(buildResHead(stage, `STEP 0${stage} · ${STAGE_LABELS[stage - 1]}`));
    const pending = el('div', 'm08-result__empty');
    pending.style.minHeight = '260px';
    const icon = el('span', 'm08-result__icon');
    icon.innerHTML = '<svg viewBox="0 0 48 48"><circle cx="24" cy="24" r="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-dasharray="4 6"><animateTransform attributeName="transform" type="rotate" from="0 24 24" to="360 24 24" dur="4s" repeatCount="indefinite"/></circle><circle cx="24" cy="24" r="4" fill="currentColor"/></svg>';
    pending.appendChild(icon);
    pending.appendChild(el('strong', '', '正在生成…'));
    pending.appendChild(el('p', '', `${STAGE_LABELS[stage - 1]}需要一点时间，完成后会自动展示。`));
    wrap.appendChild(pending);
    return wrap;
  }

  /* ----------------------------------------------------------------------
     导出报告
     ---------------------------------------------------------------------- */
  function mdCell(value) {
    return String(value === undefined || value === null ? '' : value)
      .replace(/\|/g, '\\|')
      .replace(/\r?\n/g, ' ');
  }

  function exportReport() {
    const structure = state.results[1] && state.results[1].data;
    const charts = state.results[2] && state.results[2].data;
    const layout = state.results[3] && state.results[3].data;
    const impression = state.results[4] && state.results[4].data;
    if (!structure && !charts && !layout && !impression) {
      toast('还没有可导出的结果', true);
      return;
    }

    const lines = [];
    lines.push('# 可视化呈现方案');
    lines.push('');
    lines.push(`> 由 SWM 可视化呈现工作台生成 · ${new Date().toLocaleString('zh-CN')}`);
    lines.push(`> 领域：${structure ? structure.scenario : state.forms.domain || ''}`);
    lines.push('');

    if (structure) {
      lines.push('## 一、信息要素结构化');
      lines.push('');
      lines.push(`- 主题：${structure.topic}`);
      lines.push(`- 任务：${structure.task}`);
      lines.push(`- 呈现介质：${structure.medium}`);
      lines.push(`- 呈现对象：${structure.audience}`);
      lines.push('');
      lines.push('| 要素 | 类型 | 权重 | 说明 |');
      lines.push('| --- | --- | --- | --- |');
      (structure.elements || []).forEach((item) => {
        lines.push(`| ${mdCell(item.name)} | ${mdCell(item.kind)} | ${item.weight} | ${mdCell(item.note)} |`);
      });
      lines.push('');
      if ((structure.info_types || []).length) {
        lines.push('四类信息匹配度：' + structure.info_types.map((item) => `${item.type} ${item.score}`).join(' · '));
        lines.push('');
      }
      if (structure.decision) {
        lines.push(`**呈现判断：** ${structure.decision}`);
        lines.push('');
      }
    }

    if (charts) {
      lines.push('## 二、图表选型');
      lines.push('');
      lines.push(`**首选图形：** ${charts.primary}`);
      lines.push('');
      lines.push('| 优先级 | 图形 | 类别 | 变量数 | 字段 | 理由 |');
      lines.push('| --- | --- | --- | --- | --- | --- |');
      (charts.charts || []).forEach((item) => {
        lines.push(
          `| ${item.priority} | ${mdCell(item.name)} | ${mdCell(item.family)} | ${item.variables} | ${mdCell(
            (item.fields || []).join(' / ')
          )} | ${mdCell(item.why)} |`
        );
      });
      lines.push('');
      if ((charts.avoid || []).length) {
        lines.push('**不采用：**');
        charts.avoid.forEach((item) => lines.push(`- ${item.name}：${item.reason}`));
        lines.push('');
      }
      if (charts.conclusion) {
        lines.push(`**结论：** ${charts.conclusion}`);
        lines.push('');
      }
    }

    if (layout) {
      lines.push('## 三、视觉编排');
      lines.push('');
      const capture = layout.capture || {};
      [
        ['首屏主张', capture.headline],
        ['主视觉', capture.hero],
        ['对比手法', capture.contrast],
        ['重复与统一', capture.repetition],
        ['工艺与材料', capture.material],
        ['瞩目窗口', capture.seconds],
        ['角色场景', capture.scene],
      ].forEach(([label, value]) => {
        if (value) lines.push(`- ${label}：${value}`);
      });
      lines.push('');
      lines.push('| 色彩 | HEX | 用途 | 占比 |');
      lines.push('| --- | --- | --- | --- |');
      (layout.palette || []).forEach((item) => {
        lines.push(`| ${mdCell(item.name)} | ${item.hex} | ${mdCell(item.usage)} | ${mdCell(item.ratio)} |`);
      });
      lines.push('');
      if (layout.layout) {
        lines.push(`**版式结构：** ${layout.layout.structure || ''}`);
        (layout.layout.zones || []).forEach((item) => {
          lines.push(`- ${item.zone}（${item.ratio}）：${item.role} — ${item.content}`);
        });
        lines.push('');
      }
      if ((layout.flow || []).length) {
        lines.push('**视觉流程：**');
        layout.flow.forEach((item) => lines.push(`- ${item.order}. ${item.path}：${item.element}（${item.logic}）`));
        lines.push('');
      }
      if ((layout.interaction || []).length) {
        lines.push('**交互设计：**');
        layout.interaction.forEach((item) => lines.push(`- ${item.trigger} → ${item.response}（${item.purpose}）`));
        lines.push('');
      }
      if (layout.conclusion) {
        lines.push(`**结论：** ${layout.conclusion}`);
        lines.push('');
      }
    }

    if (impression) {
      lines.push('## 四、印象留存');
      lines.push('');
      if (impression.mark) {
        lines.push(`- 标识：${impression.mark.name}`);
        lines.push(`- 理念：${impression.mark.content}`);
        lines.push(`- 位置：${impression.mark.position}`);
        lines.push(`- 频次：${impression.mark.frequency}`);
        lines.push('');
      }
      if ((impression.checklist || []).length) {
        lines.push('| 检查项 | 验收标准 | 结果 |');
        lines.push('| --- | --- | --- |');
        impression.checklist.forEach((item) => {
          lines.push(`| ${mdCell(item.item)} | ${mdCell(item.standard)} | ${item.pass ? '通过' : '未通过'} |`);
        });
        lines.push('');
      }
      if (impression.deliverable) {
        lines.push(`**交付物：** ${impression.deliverable.name}（${impression.deliverable.format}）`);
        lines.push('');
      }
      if (impression.conclusion) {
        lines.push(`**结论：** ${impression.conclusion}`);
        lines.push('');
      }
    }

    lines.push('---');
    lines.push('可视化呈现 · 视觉捕捉 → 信息传达 → 印象留存');

    downloadBlob(
      `m08-visual-spec-${stamp()}.md`,
      new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' })
    );
    toast('已导出可视化规范');
  }

  /* ----------------------------------------------------------------------
     执行环节
     ---------------------------------------------------------------------- */
  function prerequisitesMet(stage) {
    for (let index = 1; index < stage; index += 1) {
      if (!state.results[index]) return false;
    }
    return true;
  }

  async function loadSample(target) {
    if (!target) return;
    try {
      const data = await fetchJson('/api/m08/sample-material');
      const value = data[target] || '';
      if (!value) return;
      state.forms[target] = value;
      const input = $(`[data-input="${target}"]`);
      if (input) input.value = value;
      debounceSave();
      toast('已载入示例素材');
    } catch (error) {
      toast('载入示例素材失败', true);
    }
  }

  async function runStage(stage, options = {}) {
    if (state.busyStage) return;
    if (!options.useSample && !prerequisitesMet(stage)) {
      const missing = stage - 1;
      toast(`请先完成 0${missing} · ${STAGE_LABELS[missing - 1]}`, true);
      setStage(missing);
      return;
    }
    if (!options.useSample) {
      if (stage === 1 && !String(state.forms.material || '').trim()) {
        toast('请先填写新知识信息', true);
        return;
      }
      if (stage === 2 && !String(state.forms.chart_material || '').trim()) {
        toast('请先填写数据特征与约束', true);
        return;
      }
      if (stage === 3 && !String(state.forms.scene || '').trim()) {
        toast('请先填写场景与场地条件', true);
        return;
      }
      if (stage === 4 && !String(state.forms.impression_material || '').trim()) {
        toast('请先填写标识理念与验收要求', true);
        return;
      }
    }

    state.busyStage = stage;
    state.errors[stage] = null;
    renderAll();

    const buttons = $$(`[data-run="${stage}"]`);
    buttons.forEach((button) => button.classList.add('is-busy'));

    try {
      const response = await fetchJson('/api/m08/stage', {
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
    const dialog = $('#m08-config-dialog');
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
      const button = el('button', 'm08-preset', preset.label);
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
    $$('.m08-preset', ui.presets).forEach((button) => {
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
    ui.result.className = `m08-dialog__result is-show ${kind === 'ok' ? 'is-ok' : kind === 'error' ? 'is-error' : ''}`;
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
      const data = await fetchJson('/api/m08/config', {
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
      const data = await fetchJson('/api/m08/config/test', {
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
      state.config = await fetchJson('/api/m08/config', { headers: { Accept: 'application/json' } });
      fillProviderOptions();
      renderPresets();
      applyConfigToForm();
    } catch (error) {
      state.config = null;
    }
    renderModelStatus();
  }

  /* ----------------------------------------------------------------------
     交互绑定
     ---------------------------------------------------------------------- */
  function bindWorkbench() {
    $$('[data-step-to]').forEach((button) => {
      button.addEventListener('click', () => setStage(Number(button.dataset.stepTo)));
    });

    $$('[data-run]').forEach((button) => {
      button.addEventListener('click', () => runStage(Number(button.dataset.run)));
    });

    const sampleRun = $('[data-run-sample]');
    if (sampleRun) {
      sampleRun.addEventListener('click', () => runStage(state.stage, { useSample: true }));
    }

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
          toast('四个环节已完成，可导出规范或重置流程');
          return;
        }
        setStage(state.stage + 1);
      });
    }

    $$('[data-sample-material]').forEach((button) => {
      button.addEventListener('click', () => loadSample(button.dataset.sampleMaterial));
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
    initWordCloud();
    initChartTabs();
    initWall();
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
