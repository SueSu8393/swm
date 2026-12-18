/* ==========================================================================
   dke-bridge.js — m01 / m02 工作台 → 初始化就绪项目 的桥接层
   工作台自身仍可独立演示；配置了目标项目后，可将当前结果保存为服务端账本的候选条目。
   ========================================================================== */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const PROJECT_KEY = 'swm.dke.projectId.v1';
  let projects = [];
  let selected = '';

  async function api(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}) },
    });
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const detail = data && data.detail;
      throw new Error(typeof detail === 'string' ? detail : `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  function status(message, isError = false) {
    const node = $('[data-dke-bridge-status]');
    if (!node) return;
    node.textContent = message || '';
    node.classList.toggle('is-error', Boolean(isError));
  }

  function syncLink() {
    const link = $('[data-dke-project-link]');
    if (link) link.href = selected ? `/dke?project=${encodeURIComponent(selected)}` : '/dke';
    try {
      if (selected) window.localStorage.setItem(PROJECT_KEY, selected);
    } catch (error) {
      /* ignore */
    }
  }

  async function initBar() {
    const bar = $('[data-dke-bridgebar]');
    if (!bar) return;
    const select = $('[data-dke-project]', bar);
    try {
      const payload = await api('/api/dke/projects');
      projects = payload.items || [];
      if (!projects.length) {
        if (select) select.innerHTML = '<option value="">尚未创建项目</option>';
        status('请先到初始化就绪页新建项目，再回来保存成果。', true);
        return;
      }
      let remembered = '';
      try {
        remembered = window.localStorage.getItem(PROJECT_KEY) || '';
      } catch (error) {
        remembered = '';
      }
      let requested = '';
      try {
        requested = new URLSearchParams(window.location.search).get('project') || '';
      } catch (error) {
        requested = '';
      }
      selected = [requested, remembered].find((id) => projects.some((p) => p.id === id)) || projects[0].id;
      if (select) {
        select.innerHTML = projects
          .map((p) => `<option value="${escapeAttr(p.id)}">${escapeHtml(p.name)}${p.is_demo ? ' · 示例' : ''}</option>`)
          .join('');
        select.value = selected;
        select.addEventListener('change', () => {
          selected = select.value;
          status('');
          syncLink();
        });
      }
      syncLink();
    } catch (error) {
      status('读取项目列表失败：' + (error.message || '服务不可用'), true);
      if (select) select.innerHTML = '<option value="">项目服务不可用</option>';
    }
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function escapeAttr(value) {
    return escapeHtml(value).replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /**
   * 保存当前工作台结果。
   * @param {'m01'|'m02'} method
   * @param {object} results  m01 以 1..4 为键，m02 以 formal/content/relation/ontology 为键
   * @param {string|number} stage 当前步骤（m02 会保存全部已生成结果）
   * @returns {Promise<{message:string,data:object}>}
   */
  async function save(method, results, stage) {
    if (!selected) {
      await initBar();
    }
    if (!selected) throw new Error('请先在「初始化就绪」页创建目标项目');
    let endpoint = '';
    let body = null;
    if (method === 'm01') {
      const result = results && results[stage];
      if (!result || !result.data) throw new Error(`第 ${stage} 步还没有可保存的结果，请先生成`);
      endpoint = `/api/dke/projects/${encodeURIComponent(selected)}/import/m01`;
      body = { result };
    } else if (method === 'm02') {
      const keys = ['formal', 'content', 'relation', 'ontology'];
      const picked = {};
      keys.forEach((key) => {
        if (results && results[key] && results[key].data) picked[key] = results[key];
      });
      if (!Object.keys(picked).length) throw new Error('还没有可保存的标引结果，请先生成');
      endpoint = `/api/dke/projects/${encodeURIComponent(selected)}/import/m02`;
      body = { results: picked };
    } else {
      throw new Error('未知的工作台方法');
    }
    status('正在写入项目账本…');
    const data = await api(endpoint, { method: 'POST', body: JSON.stringify(body) });
    let message = '';
    if (method === 'm01') {
      if (data.resources_created > 0) {
        message = `已保存到项目：新增 ${data.resources_created} 条资源候选（待核验）${data.resources_skipped ? `，跳过重复 ${data.resources_skipped} 条` : ''}`;
      } else if (data.duplicate_run) {
        message = '这次运行结果已在项目账本中，无需重复保存。';
      } else {
        message = '运行结果已保存到项目留痕；本环节不产生资源条目（第 04 步执行结果才会入资源候选）。';
      }
      if (data.is_sample) message += ' · 内置样例不计入正式就绪';
    } else {
      if (data.knowledge_created > 0) {
        message = `已保存到项目：留存 ${data.runs_saved} 条运行记录，抽取 ${data.knowledge_created} 条主题知识候选（待核验）`;
      } else if (data.duplicate_runs === 4 || data.duplicate_runs === Object.keys(body.results).length) {
        message = '这些标引结果已在项目账本中，无需重复保存。';
      } else {
        message = `已保存 ${data.runs_saved} 条运行记录；当前环节没有可归入七元的知识候选，可在项目工作台手工登记缺失要素。`;
      }
      if (data.is_sample) message += ' · 内置样例不计入正式就绪';
    }
    status(message);
    return { message, data };
  }

  window.SwmDkeBridge = { initBar, save };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => initBar(), { once: true });
  } else {
    initBar();
  }
})();
