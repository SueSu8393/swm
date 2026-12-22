/* ==========================================================================
   ontology.js — SWM 本体工作台（本体库菜单 / 侧栏实体浏览器 / 可搜索本体网络图 /
   Protégé 式节点、关系、数据属性与公理编辑 / OWL 导入导出）
   ========================================================================== */
(() => {
  'use strict';

  const API = '/api/ontology';

  const TYPES = {
    classes: { label: '概念类', en: 'CLASS', editor: '概念类编辑器' },
    object_properties: { label: '对象属性', en: 'OBJECT PROPERTY', editor: '对象属性编辑器' },
    data_properties: { label: '数据属性', en: 'DATA PROPERTY', editor: '数据属性编辑器' },
    individuals: { label: '个体', en: 'INDIVIDUAL', editor: '个体编辑器' },
  };

  const DATATYPES = [
    'xsd:string', 'xsd:boolean', 'xsd:integer', 'xsd:int', 'xsd:decimal', 'xsd:double',
    'xsd:float', 'xsd:date', 'xsd:dateTime', 'xsd:time', 'xsd:anyURI',
    'xsd:nonNegativeInteger', 'xsd:positiveInteger', 'xsd:long', 'rdf:langString',
  ];

  const ANNOTATION_OPTIONS = [
    ['rdfs:label', '标签'],
    ['rdfs:comment', '注释'],
    ['rdfs:seeAlso', '参见'],
    ['rdfs:isDefinedBy', '定义来源'],
    ['skos:prefLabel', '首选标签'],
    ['skos:altLabel', '别名'],
    ['skos:definition', '定义'],
    ['skos:example', '示例'],
    ['dcterms:source', '来源'],
    ['dcterms:creator', '创建者'],
    ['dcterms:modified', '修改时间'],
    ['owl:versionInfo', '版本信息'],
    ['owl:deprecated', '已废弃'],
  ];

  const CHARACTERISTICS = [
    ['Functional', '函数式'],
    ['InverseFunctional', '反函数式'],
    ['Transitive', '传递'],
    ['Symmetric', '对称'],
    ['Asymmetric', '反对称'],
    ['Reflexive', '自反'],
    ['Irreflexive', '非自反'],
  ];

  const RESTRICTION_KINDS = [
    ['some', 'some 存在'],
    ['only', 'only 全部'],
    ['value', 'value 值'],
    ['min', 'min 最少'],
    ['max', 'max 最多'],
    ['exactly', 'exactly 恰好'],
  ];

  const AXIOM_TYPES = [
    ['SubClassOf', 'SubClassOf · 子类公理'],
    ['EquivalentClasses', 'EquivalentClasses · 等价类'],
    ['DisjointClasses', 'DisjointClasses · 不相交类'],
    ['Domain', 'Domain · 定义域'],
    ['Range', 'Range · 值域'],
    ['SubPropertyOf', 'SubPropertyOf · 子属性'],
    ['InverseOf', 'InverseOf · 逆属性'],
    ['SameIndividual', 'SameIndividual · 同个体'],
    ['DifferentIndividuals', 'DifferentIndividuals · 异个体'],
    ['Custom', 'Custom · 自定义三元组'],
  ];

  const DERIVED_AXIOM_LABELS = {
    SubClassOf: '子类',
    EquivalentClasses: '等价类',
    DisjointClasses: '不相交',
    Restriction: '限制',
    Domain: '定义域',
    Range: '值域',
    SubPropertyOf: '父属性',
    InverseOf: '逆属性',
    Characteristic: '属性特征',
    ClassAssertion: '类型断言',
    Assertion: '属性断言',
  };

  const GRAPH_SEARCH_LIMIT = 12;
  const DERIVED_AXIOM_PAGE = 60;

  const state = {
    list: [],
    currentId: null,
    current: null,
    stats: {},
    axioms: [],
    warnings: [],
    updatedAt: '',
    builtin: false,
    sideTab: 'libraries',
    inspectorTab: 'entity',
    showAllAxioms: false,
    activeType: 'classes',
    selection: null,
    search: '',
    collapsed: new Set(),
    forcedVisible: new Set(),
    dirty: false,
    saving: false,
    graphIndividuals: true,
    graphAllLabels: false,
    graphSearch: { query: '', matches: [], index: 0, open: false },
    loadToken: 0,
    graphNeedsFit: true,
    modalResolve: null,
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  /* ------------------------------------------------------------------------
     基础工具
     ------------------------------------------------------------------------ */
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[char]));
  }

  function uid(prefix = 'id') {
    return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  }

  function debounce(fn, wait) {
    let timer = 0;
    return (...args) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn(...args), wait);
    };
  }

  function icon(path, extra = '') {
    return `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="${path}" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"${extra}/></svg>`;
  }

  async function api(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers || {}),
      },
    });
    if (!response.ok) {
      let message = `请求失败（${response.status}）`;
      try {
        const data = await response.json();
        if (data && data.detail) {
          message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
        }
      } catch (error) { /* 忽略非 JSON 错误体 */ }
      throw new Error(message);
    }
    const text = await response.text();
    return text ? JSON.parse(text) : null;
  }

  function toast(message, kind = 'info', timeout = 3600) {
    const container = $('#onto-toasts');
    if (!container) return;
    const item = document.createElement('div');
    item.className = `onto-toast onto-toast--${kind}`;
    const mark = kind === 'success'
      ? icon('M3 8.5 6.4 12 13 4.5')
      : kind === 'error'
        ? icon('M5 5l6 6M11 5l-6 6')
        : kind === 'warn'
          ? icon('M8 2.6 14 13H2L8 2.6ZM8 6.4v3.2M8 11.4v.2')
          : icon('M8 2.5v7M8 12.4v.2');
    item.innerHTML = `${mark}<span>${esc(message)}</span>`;
    container.appendChild(item);
    while (container.children.length > 4) container.firstElementChild.remove();
    window.setTimeout(() => {
      item.classList.add('is-leaving');
      window.setTimeout(() => item.remove(), 220);
    }, timeout);
  }

  function setLoading(isLoading) {
    const loading = $('#graph-loading');
    if (loading) loading.hidden = !isLoading;
  }

  function currentEntities(type) {
    return (state.current && state.current[type]) || [];
  }

  function allEntities() {
    if (!state.current) return [];
    return ['classes', 'object_properties', 'data_properties', 'individuals']
      .flatMap((type) => (state.current[type] || []).map((entity) => ({ type, entity })));
  }

  function selectedEntity() {
    if (!state.current || !state.selection) return null;
    return currentEntities(state.selection.type).find((item) => item.id === state.selection.id) || null;
  }

  function entityLabel(entity) {
    return (entity && (entity.label || entity.id)) || '';
  }

  function sortEntities(list) {
    return [...list].sort((a, b) => entityLabel(a).localeCompare(entityLabel(b), 'zh-Hans-CN'));
  }

  function highlightText(text, query) {
    const safe = esc(text);
    if (!query) return safe;
    const lowerText = String(text).toLowerCase();
    const lowerQuery = query.toLowerCase();
    const index = lowerText.indexOf(lowerQuery);
    if (index < 0) return safe;
    return `${esc(String(text).slice(0, index))}<mark>${esc(String(text).slice(index, index + query.length))}</mark>${esc(String(text).slice(index + query.length))}`;
  }

  const EMPTY_EDITOR = `<div class="onto-empty">
    <span class="onto-empty__icon" aria-hidden="true">
      <svg viewBox="0 0 48 48"><path d="M9 12h12v10H9zM27 26h12v10H27zM15 22v8h12M21 12v10" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </span>
    <h3>选择一个本体节点</h3>
    <p>点击网络图中的节点，或从左侧「实体浏览器」选择实体；网络图会同步定位并聚焦。关系、数据属性与公理可在上方「构建」栏新建，保存后写回当前本体库。</p>
    <span class="onto-empty__hint">快捷键 <kbd>Ctrl</kbd> + <kbd>S</kbd> 保存</span>
  </div>`;

  /* ------------------------------------------------------------------------
     数据加载与本体库菜单
     ------------------------------------------------------------------------ */
  async function init() {
    bindEvents();
    syncFullscreenButton();
    try {
      const data = await api(`${API}/list`);
      state.list = data.items || [];
      renderLibraryList();
      if (state.list.length) {
        await loadOntology(state.list[0].id);
      } else {
        state.currentId = null;
        state.current = null;
        renderAll();
        showTreeMessage('还没有本体库。请点击左侧「新建本体库」或导入 OWL 文件。');
      }
    } catch (error) {
      setLoading(false);
      showTreeMessage(`本体库列表加载失败：${error.message}`);
      toast(error.message, 'error', 6000);
    }
  }

  async function loadOntology(id) {
    const token = ++state.loadToken;
    setLoading(true);
    try {
      const data = await api(`${API}/${encodeURIComponent(id)}`);
      if (token !== state.loadToken) return false;
      state.currentId = id;
      state.current = data.ontology;
      state.stats = data.stats || {};
      state.axioms = data.axioms || [];
      state.warnings = data.warnings || [];
      state.updatedAt = data.updated_at || '';
      state.builtin = !!data.builtin;
      state.sideTab = 'libraries';
      state.inspectorTab = 'entity';
      state.showAllAxioms = false;
      state.activeType = 'classes';
      const classes = currentEntities('classes');
      const root = classes.find((item) => !(item.parents || []).length) || classes[0];
      state.selection = root ? { type: 'classes', id: root.id } : null;
      state.search = '';
      state.collapsed = new Set();
      state.forcedVisible = new Set();
      state.dirty = false;
      state.graphNeedsFit = true;
      state.graphSearch = { query: '', matches: [], index: 0, open: false };
      const search = $('#entity-search');
      if (search) search.value = '';
      const graphSearch = $('#graph-search');
      if (graphSearch) graphSearch.value = '';
      renderAll();
      setLoading(false);
      window.dispatchEvent(new CustomEvent('swm:ontology-loaded', {
        detail: { id, name: data.ontology && data.ontology.meta ? data.ontology.meta.name : '' },
      }));
      return true;
    } catch (error) {
      if (token !== state.loadToken) return false;
      setLoading(false);
      showTreeMessage(`加载失败：${error.message}`);
      toast(error.message, 'error', 6000);
      return false;
    }
  }

  async function refreshList(showError = true) {
    try {
      const data = await api(`${API}/list`);
      state.list = data.items || [];
      renderLibraryList();
      window.dispatchEvent(new CustomEvent('swm:ontology-list-updated', { detail: { total: state.list.length } }));
      return true;
    } catch (error) {
      if (showError) toast(`本体库列表刷新失败：${error.message}`, 'warn');
      return false;
    }
  }

  function libraryIcon() {
    return '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 2 6.5 3.7v7.6L10 18l-6.5-4.7V5.7L10 2Z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/><path d="M3.7 5.8 10 9.5l6.3-3.7M10 9.5V18" fill="none" stroke="currentColor" stroke-width="1.05" stroke-linejoin="round" opacity=".62"/></svg>';
  }

  function renderLibraryList() {
    const list = $('#ontology-list');
    if (!list) return;
    const count = $('#library-count');
    if (count) count.textContent = String(state.list.length);
    if (!state.list.length) {
      list.innerHTML = '<p class="studio-libs__empty">还没有本体库。<br>点击上方「新建本体库」开始。</p>';
      return;
    }
    list.innerHTML = state.list.map((item) => {
      const stats = item.stats || {};
      const active = item.id === state.currentId;
      const meta = `${stats.classes || 0} 概念类 · ${stats.object_properties || 0} 对象属性`;
      return `<div class="studio-lib-row${active ? ' is-active' : ''}">
        <button class="studio-lib${active ? ' is-active' : ''}" type="button" data-library-id="${esc(item.id)}" aria-current="${active ? 'true' : 'false'}" title="${esc(item.name)}">
          <span class="studio-lib__icon" aria-hidden="true">${libraryIcon()}</span>
          <span class="studio-lib__body">
            <span class="studio-lib__name">${esc(item.name)}</span>
            <span class="studio-lib__meta">${esc(meta)}</span>
          </span>
          <span class="studio-lib__badge">${item.builtin ? '内置' : '自建'}</span>
        </button>
        <button class="studio-lib__delete" type="button" data-delete-library="${esc(item.id)}" title="删除本体库「${esc(item.name)}」" aria-label="删除本体库 ${esc(item.name)}">
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 4.5h10M6.2 4.5V3h3.6v1.5M4.7 4.5l.6 8.2h5.4l.6-8.2M6.8 6.8v3.7M9.2 6.8v3.7" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </button>
      </div>`;
    }).join('');
    renderSideUI();
  }

  function renderSideUI() {
    const libraries = state.sideTab === 'libraries';
    $$('[data-side-tab]').forEach((tab) => {
      const active = tab.dataset.sideTab === state.sideTab;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
    });
    const libraryPane = $('#side-pane-libraries');
    const entityPane = $('#browser-panel');
    if (libraryPane) libraryPane.hidden = !libraries;
    if (entityPane) entityPane.hidden = libraries;
    const type = TYPES[state.activeType] || TYPES.classes;
    const entityCount = allEntities().length;
    const activeCount = currentEntities(state.activeType).length;
    const title = $('#side-title');
    if (title) title.textContent = libraries ? '本体库' : '实体浏览器';
    const kicker = $('#side-kicker');
    if (kicker) kicker.textContent = libraries ? 'ONTOLOGY LIBRARIES' : 'ENTITY BROWSER';
    const sideCount = $('#side-count');
    if (sideCount) sideCount.textContent = String(libraries ? state.list.length : entityCount);
    const total = $('#entity-total-count');
    if (total) total.textContent = String(entityCount);
    const paneTitle = $('#entity-pane-title');
    if (paneTitle) paneTitle.textContent = type.label;
    const paneCount = $('#entity-pane-count');
    if (paneCount) paneCount.textContent = `${activeCount} 项`;
  }

  function setSideTab(next, options = {}) {
    if (!['libraries', 'entities'].includes(next)) return;
    state.sideTab = next;
    renderSideUI();
    if (next === 'entities' && options.focusSearch) {
      window.setTimeout(() => $('#entity-search')?.focus({ preventScroll: true }), 30);
    }
    window.setTimeout(() => state.graph?.resize(), 30);
  }

  async function switchLibrary(nextId) {
    if (!nextId) return false;
    if (nextId === state.currentId) return true;
    if (state.dirty) {
      const ok = await askConfirm({
        title: '切换本体库',
        message: '当前本体库还有未保存的更改，切换后这些修改会丢失。确定继续吗？',
        confirmLabel: '放弃并切换',
        danger: true,
      });
      if (!ok) return false;
    }
    return await loadOntology(nextId);
  }

  function showTreeMessage(message) {
    const tree = $('#entity-tree');
    if (tree) tree.innerHTML = `<p class="onto-tree__empty">${esc(message)}</p>`;
  }

  /* ------------------------------------------------------------------------
     渲染：整体 / 顶栏 / 实体浏览器
     ------------------------------------------------------------------------ */
  function renderAll() {
    renderLibraryList();
    renderTopbar();
    renderTabs();
    renderTree();
    renderEditor();
    renderGraph();
    renderGraphSearch();
    renderSaveState();
  }

  function renderTopbar() {
    const meta = (state.current && state.current.meta) || {};
    const name = $('#current-name');
    if (name) {
      name.textContent = state.current ? (meta.name || '未命名本体库') : '尚未选择本体库';
      name.title = state.current ? `${meta.name || '未命名本体库'}${meta.iri ? ` · ${meta.iri}` : ''}` : '请从左侧本体库中选择，或新建 / 导入本体库';
    }
    const kind = $('#current-kind');
    if (kind) {
      kind.textContent = state.current ? (state.builtin ? '内置本体库' : '自建本体库') : '未挂载';
      kind.classList.toggle('is-builtin', !!state.current && state.builtin);
    }
    const counts = {
      classes: state.current ? currentEntities('classes').length : null,
      object_properties: state.current ? currentEntities('object_properties').length : null,
      data_properties: state.current ? currentEntities('data_properties').length : null,
      individuals: state.current ? currentEntities('individuals').length : null,
      axioms: state.current ? state.axioms.length : null,
    };
    $$('[data-stat]').forEach((node) => {
      const value = counts[node.dataset.stat];
      node.textContent = Number.isFinite(value) ? String(value) : '—';
    });
    const updated = $('#current-updated');
    if (updated) updated.textContent = state.current ? (state.updatedAt ? `更新于 ${state.updatedAt}` : '尚未保存') : '新建或导入一个本体库开始建模';
    const saveButton = $('#btn-save');
    if (saveButton) saveButton.disabled = !state.current;
    const reset = $('#more-reset');
    const remove = $('#more-delete');
    if (reset) reset.hidden = !state.current || !state.builtin;
    if (remove) {
      remove.hidden = !state.current;
      remove.disabled = !state.current;
    }
    const customAxioms = (state.current && Array.isArray(state.current.axioms)) ? state.current.axioms.length : 0;
    const axiomCount = $('#axiom-count');
    if (axiomCount) axiomCount.textContent = String(customAxioms);
    const axiomTabCount = $('#axiom-tab-count');
    if (axiomTabCount) axiomTabCount.textContent = String(customAxioms);
  }

  function renderTabs() {
    $$('.onto-tab').forEach((tab) => {
      const type = tab.dataset.entityType;
      const active = type === state.activeType;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
      const count = tab.querySelector('[data-count]');
      if (count) count.textContent = String(currentEntities(type).length);
    });
    const label = $('#new-entity-caption');
    if (label) label.textContent = TYPES[state.activeType] ? TYPES[state.activeType].label : '实体';
    renderSideUI();
  }

  function renderTree() {
    const tree = $('#entity-tree');
    if (!tree) return;
    if (!state.current) {
      tree.innerHTML = '<p class="onto-tree__empty">还没有可浏览的实体。<br>请先新建或导入本体库。</p>';
      return;
    }
    const query = state.search.trim();
    const type = state.activeType;
    const items = currentEntities(type);
    if (!items.length) {
      tree.innerHTML = `<p class="onto-tree__empty">当前还没有${esc(TYPES[type] ? TYPES[type].label : '实体')}。<br>点击「新建${esc(TYPES[type] ? TYPES[type].label : '实体')}」或导入 OWL。</p>`;
      return;
    }

    if (type !== 'classes' || query) {
      const filtered = query
        ? items.filter((entity) => `${entity.id} ${entity.label || ''}`.toLowerCase().includes(query.toLowerCase()))
        : items;
      if (!filtered.length) {
        tree.innerHTML = `<p class="onto-tree__empty">没有匹配「${esc(query)}」的实体</p>`;
        return;
      }
      tree.innerHTML = sortEntities(filtered).map((entity) => {
        let meta = '';
        if (type === 'object_properties') meta = `${(entity.domain || []).length}→${(entity.range || []).length}`;
        else if (type === 'data_properties') meta = entity.functional ? 'FN' : (entity.range || '');
        else if (type === 'individuals') meta = `${(entity.types || []).length}`;
        return nodeMarkup(type, entity, 0, false, false, meta, query);
      }).join('');
      return;
    }

    const ids = new Set(items.map((item) => item.id));
    const children = new Map();
    const roots = [];
    items.forEach((entity) => {
      const parents = (entity.parents || []).filter((parent) => ids.has(parent));
      if (parents.length) {
        const parent = parents[0];
        if (!children.has(parent)) children.set(parent, []);
        children.get(parent).push(entity);
      } else {
        roots.push(entity);
      }
    });
    children.forEach((list) => list.sort((a, b) => entityLabel(a).localeCompare(entityLabel(b), 'zh-Hans-CN')));
    roots.sort((a, b) => {
      if (a.id === 'SocialWorld') return -1;
      if (b.id === 'SocialWorld') return 1;
      return entityLabel(a).localeCompare(entityLabel(b), 'zh-Hans-CN');
    });

    const visited = new Set();
    const markup = [];
    const walk = (entity, depth) => {
      if (visited.has(entity.id)) return;
      visited.add(entity.id);
      const kids = children.get(entity.id) || [];
      const expanded = !state.collapsed.has(entity.id);
      markup.push(nodeMarkup(type, entity, depth, kids.length > 0, expanded, kids.length ? String(kids.length) : '', query));
      if (expanded) kids.forEach((child) => walk(child, depth + 1));
    };
    roots.forEach((entity) => walk(entity, 0));
    tree.innerHTML = markup.join('');
  }

  function nodeMarkup(type, entity, depth, hasChildren, expanded, meta, query) {
    const selected = state.selection && state.selection.type === type && state.selection.id === entity.id;
    const chevron = hasChildren
      ? '<svg viewBox="0 0 10 10" aria-hidden="true"><path d="m2.5 3.5 2.5 3 2.5-3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>'
      : '';
    return `<div class="onto-node${selected ? ' is-selected' : ''}" role="treeitem" tabindex="0"
        aria-selected="${selected}" data-select-type="${esc(type)}" data-select-id="${esc(entity.id)}"
        data-kind="${esc(type)}" style="--depth:${depth}">
      <button class="onto-node__toggle${hasChildren ? '' : ' is-leaf'}" type="button"
        data-toggle-node="${esc(entity.id)}" aria-expanded="${expanded}" tabindex="-1">${chevron}</button>
      <span class="onto-node__glyph" aria-hidden="true"></span>
      <span class="onto-node__text">
        <strong>${highlightText(entityLabel(entity), query)}</strong>
        <em>${highlightText(entity.id, query)}</em>
      </span>
      ${meta ? `<span class="onto-node__meta">${esc(meta)}</span>` : ''}
    </div>`;
  }

  function switchEntityType(type) {
    state.activeType = type;
    state.inspectorTab = 'entity';
    state.search = '';
    const search = $('#entity-search');
    if (search) search.value = '';
    const first = currentEntities(type)[0];
    state.selection = first ? { type, id: first.id } : null;
    renderTabs();
    renderTree();
    renderEditor();
    renderSaveState();
    if (state.graph) state.graph.setSelected(first ? `${type}:${first.id}` : '');
  }

  function expandEntityAncestors(type, id) {
    if (type !== 'classes') return;
    const classes = currentEntities('classes');
    let entity = classes.find((item) => item.id === id);
    const seen = new Set();
    while (entity && !seen.has(entity.id)) {
      seen.add(entity.id);
      state.collapsed.delete(entity.id);
      const parentId = (entity.parents || []).find((parent) => classes.some((item) => item.id === parent));
      if (!parentId) break;
      state.collapsed.delete(parentId);
      entity = classes.find((item) => item.id === parentId);
    }
  }

  function ensureClassDrawing(id) {
    const classes = currentEntities('classes');
    let entity = classes.find((item) => item.id === id);
    const seen = new Set();
    while (entity && !seen.has(entity.id)) {
      seen.add(entity.id);
      state.forcedVisible.add(entity.id);
      const parentId = (entity.parents || []).find((parent) => classes.some((item) => item.id === parent));
      entity = parentId ? classes.find((item) => item.id === parentId) : null;
    }
  }

  // 确保被点选或搜索命中的实体能真正出现在网络图中：
  // 超出首屏 90 个节点上限的概念类会连同祖先一起补入；个体 / 关系会补齐其所属类。
  function ensureGraphEntityVisible(type, id) {
    const graph = state.graph;
    if (!graph) return false;
    const key = `${type}:${id}`;
    if (type === 'classes' || type === 'individuals') {
      if (graph.nodeMap.has(key)) return false;
      if (type === 'individuals') {
        const entity = currentEntities('individuals').find((item) => item.id === id);
        if (!entity) return false;
        if (!state.graphIndividuals) {
          state.graphIndividuals = true;
          const toggle = $('#graph-individuals');
          if (toggle) toggle.checked = true;
        }
        (entity.types || []).forEach((classId) => ensureClassDrawing(classId));
      } else {
        ensureClassDrawing(id);
      }
      return true;
    }
    if (type === 'object_properties') {
      if (graph.links.some((link) => link.propertyId === id)) return false;
      const property = currentEntities('object_properties').find((item) => item.id === id);
      if (!property || !(property.domain || []).length || !(property.range || []).length) return false;
      [...(property.domain || []), ...(property.range || [])].forEach((classId) => ensureClassDrawing(classId));
      return true;
    }
    return false;
  }

  function focusGraphSelection(type, id) {
    if (!state.graph) return;
    const key = `${type}:${id}`;
    if (type === 'data_properties') {
      // 数据属性是概念类的字面量字段：定位并聚焦其定义域类，右侧仍编辑该属性。
      state.graph.setSelected(key);
      const property = currentEntities('data_properties').find((item) => item.id === id);
      const domainId = (property?.domain || []).find((classId) => currentEntities('classes').some((item) => item.id === classId));
      if (!domainId) {
        state.graph.focusedKey = '';
        state.graph.draw();
        return;
      }
      const domainKey = `classes:${domainId}`;
      if (!state.graph.nodeMap.has(domainKey)) {
        ensureClassDrawing(domainId);
        renderGraph();
        state.graph.setSelected(key);
      }
      if (state.graph.focusKey(domainKey)) {
        state.graph.setSelected(key);
        state.graph.canvas.focus({ preventScroll: true });
      }
      return;
    }
    if (!['classes', 'individuals', 'object_properties'].includes(type)) {
      state.graph.setSelected(key);
      return;
    }
    const changed = ensureGraphEntityVisible(type, id);
    if (changed) renderGraph();
    const focused = state.graph.focusKey(key);
    if (focused) state.graph.canvas.focus({ preventScroll: true });
  }

  function selectEntity(type, id, options = {}) {
    if (!state.current) return;
    state.inspectorTab = 'entity';
    state.selection = { type, id };
    if (TYPES[type]) state.activeType = type;
    if (options.scroll) {
      expandEntityAncestors(type, id);
      if (state.search) {
        state.search = '';
        const entitySearch = $('#entity-search');
        if (entitySearch) entitySearch.value = '';
      }
    }
    renderTabs();
    renderTree();
    renderEditor();
    renderSaveState();
    if (state.graph) {
      if (options.focusGraph === false) {
        state.graph.setSelected(`${type}:${id}`);
      } else {
        focusGraphSelection(type, id);
      }
    }
    if (options.scroll) {
      const node = $(`.onto-node[data-select-id="${CSS.escape(id)}"]`);
      if (node) node.scrollIntoView({ block: 'nearest' });
    }
  }

  /* ------------------------------------------------------------------------
     Protégé 式节点编辑器
     ------------------------------------------------------------------------ */
  function renderInspectorTabs() {
    const active = state.inspectorTab === 'axioms' ? 'axioms' : 'entity';
    $$('[data-inspector-tab]').forEach((tab) => {
      const selected = tab.dataset.inspectorTab === active;
      tab.classList.toggle('is-active', selected);
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
    });
    const body = $('#entity-editor');
    if (body) body.setAttribute('aria-labelledby', active === 'axioms' ? 'inspector-tab-axioms' : 'inspector-tab-entity');
    const count = state.current && Array.isArray(state.current.axioms) ? state.current.axioms.length : 0;
    const badge = $('#axiom-tab-count');
    if (badge) badge.textContent = String(count);
  }

  function axiomStatementText(axiom) {
    const ref = (value) => (value ? `:${value}` : '?');
    if (axiom.type === 'Custom') return `${ref(axiom.subject)} ${axiom.predicate || '?'} ${ref(axiom.object)}`;
    return `${ref(axiom.subject)} ${axiom.type} ${ref(axiom.object)}`;
  }

  function axiomEntitySelect(field, value, index) {
    const groups = [
      ['classes', '概念类'],
      ['object_properties', '关系'],
      ['data_properties', '数据属性'],
      ['individuals', '个体'],
    ];
    let known = false;
    const options = groups.map(([type, label]) => {
      const items = sortEntities(currentEntities(type));
      if (!items.length) return '';
      return `<optgroup label="${esc(label)}">${items.map((item) => {
        const selected = item.id === value;
        if (selected) known = true;
        return `<option value="${esc(item.id)}"${selected ? ' selected' : ''}>${esc(entityLabel(item))} · ${esc(item.id)}</option>`;
      }).join('')}</optgroup>`;
    }).join('');
    const unknown = value && !known
      ? `<option value="${esc(value)}" selected>${esc(value)}（当前值，不在候选列表中）</option>`
      : '';
    return `<select data-axiom-index="${index}" data-axiom-field="${esc(field)}"><option value="">请选择…</option>${unknown}${options}</select>`;
  }

  function axiomCardMarkup(axiom, index) {
    const type = axiom.type || 'Custom';
    const typeOptions = AXIOM_TYPES.some(([key]) => key === type) ? AXIOM_TYPES : [...AXIOM_TYPES, [type, type]];
    const typeField = fieldHTML('公理类型 · Axiom Type', `<select data-axiom-index="${index}" data-axiom-field="type">${typeOptions.map(([key, label]) => `<option value="${esc(key)}"${key === type ? ' selected' : ''}>${esc(label)}</option>`).join('')}</select>`, { wide: true });
    const fields = type === 'Custom'
      ? `${fieldHTML('主语 · Subject', `<input data-axiom-index="${index}" data-axiom-field="subject" value="${esc(axiom.subject || '')}" list="axiom-entity-datalist" placeholder="实体标识或 IRI" spellcheck="false">`)}
        ${fieldHTML('谓词 · Predicate', `<input data-axiom-index="${index}" data-axiom-field="predicate" value="${esc(axiom.predicate || '')}" placeholder="例如 rdfs:seeAlso 或完整 IRI" spellcheck="false">`, { hint: '已知前缀 rdf / rdfs / owl / skos / dcterms / xsd，或完整 http(s) / urn IRI' })}
        ${fieldHTML('宾语 · Object', `<input data-axiom-index="${index}" data-axiom-field="object" value="${esc(axiom.object || '')}" list="axiom-entity-datalist" placeholder="实体标识、IRI 或字面量值" spellcheck="false">`)}`
      : `${fieldHTML('主语 · Subject', axiomEntitySelect('subject', axiom.subject || '', index))}
        ${fieldHTML('宾语 · Object', axiomEntitySelect('object', axiom.object || '', index), { hint: '选择这条公理关联的另一个实体' })}`;
    return `<article class="axiom-card" data-axiom-index="${index}" aria-label="公理 ${esc(axiom.id || index + 1)}">
      <header class="axiom-card__head">
        <div class="axiom-card__identity"><span class="axiom-card__ordinal">AX-${String(index + 1).padStart(2, '0')}</span><em>${esc(axiom.id || '未命名公理')}</em></div>
        <button class="axiom-card__remove" type="button" data-action="remove-axiom" data-index="${index}" title="删除这条公理" aria-label="删除公理 AX-${String(index + 1).padStart(2, '0')}">
          ${icon('M3 4.5h10M6.2 4.5V3h3.6v1.5M4.7 4.5l.6 8.2h5.4l.6-8.2')} 删除
        </button>
      </header>
      <div class="onto-form__grid">
        ${typeField}
        ${fields}
        ${fieldHTML('说明 · Note', `<input data-axiom-index="${index}" data-axiom-field="note" value="${esc(axiom.note || '')}" placeholder="可选：这条公理的业务含义或约束原因">`, { wide: true })}
      </div>
      <div class="axiom-card__statement"><span>MANCHESTER PREVIEW</span><code data-axiom-preview="${index}">${esc(axiomStatementText(axiom))}</code></div>
    </article>`;
  }

  function renderAxiomEditor() {
    renderInspectorTabs();
    const body = $('#entity-editor');
    const foot = $('#editor-foot');
    const eyebrow = $('#editor-eyebrow');
    const title = $('#editor-title');
    const sub = $('#editor-sub');
    const deleteBtn = $('#btn-delete');
    const nodeSave = $('#btn-save-node');
    if (!body) return;
    if (!state.current) {
      body.innerHTML = EMPTY_EDITOR;
      if (foot) foot.hidden = true;
      return;
    }
    const custom = Array.isArray(state.current.axioms) ? state.current.axioms : [];
    const derived = (state.axioms || []).filter((item) => !item.custom);
    if (eyebrow) eyebrow.textContent = 'AXIOM EDITOR · ASSERTED & INFERRED';
    if (title) title.innerHTML = '公理编辑 <span class="onto-entity-badge onto-entity-badge--axiom">AXIOM</span>';
    if (sub) {
      sub.textContent = `${custom.length} 条直接维护 · ${derived.length} 条由实体字段推导`;
      sub.title = '直接维护的公理可在此新增、修改、删除；推导公理请编辑其来源实体字段';
    }
    if (deleteBtn) {
      deleteBtn.disabled = true;
      deleteBtn.hidden = true;
    }
    if (nodeSave) nodeSave.disabled = false;
    const visibleDerived = state.showAllAxioms ? derived : derived.slice(0, DERIVED_AXIOM_PAGE);
    const derivedRows = visibleDerived.map((axiom) => `<button class="axiom-derived__row" type="button" data-action="edit-axiom-source" data-source-id="${esc(axiom.subject)}" title="定位到来源实体 ${esc(axiom.subject)} 并修改对应字段">
        <span class="axiom-derived__type">${esc(DERIVED_AXIOM_LABELS[axiom.type] || axiom.type)}</span>
        <code>${esc(axiom.statement)}</code>
        <span class="axiom-derived__edit">编辑来源 →</span>
      </button>`).join('');
    const derivedToggle = derived.length > DERIVED_AXIOM_PAGE
      ? `<button class="axiom-derived__more" type="button" data-action="toggle-all-axioms">${state.showAllAxioms ? '收起推导公理' : `显示全部 ${derived.length} 条推导公理`}</button>`
      : '';
    const datalist = `<datalist id="axiom-entity-datalist">${allEntities().map(({ entity, type }) => `<option value="${esc(entity.id)}">${esc(entityLabel(entity))} · ${esc(TYPES[type]?.label || type)}</option>`).join('')}</datalist>`;
    body.innerHTML = `<div class="axiom-panel">
      <section class="onto-form__section axiom-section">
        <header class="onto-form__section-head axiom-section__head">
          <div><h3 class="onto-form__section-title">直接维护的公理 <em>ASSERTED</em></h3><p class="axiom-section__hint">修改后点击「保存修改」写入本体库与 OWL 导出</p></div>
          <button class="onto-addrow" type="button" data-action="add-axiom">${icon('M8 3v10M3 8h10')} 新建公理</button>
        </header>
        ${custom.length
    ? `<div class="axiom-cards">${custom.map((axiom, index) => axiomCardMarkup(axiom, index)).join('')}</div>`
    : `<div class="axiom-empty"><strong>还没有直接维护的公理</strong><span>例如：声明两个概念类互不相交，或为某个关系添加 Domain / InverseOf。</span><button class="onto-addrow" type="button" data-action="add-axiom">${icon('M8 3v10M3 8h10')} 新建第一条公理</button></div>`}
      </section>
      <section class="onto-form__section axiom-section axiom-section--derived">
        <header class="onto-form__section-head axiom-section__head">
          <div><h3 class="onto-form__section-title">推导公理 <em>INFERRED · ${derived.length}</em></h3><p class="axiom-section__hint">由父类、定义域、值域、断言等结构化字段自动产生；点击可定位来源实体，在对应字段中编辑</p></div>
        </header>
        ${derived.length ? `<div class="axiom-derived">${derivedRows}</div>${derivedToggle}` : '<div class="onto-rows__empty">当前没有由实体字段推导的公理</div>'}
      </section>
      ${datalist}
    </div>`;
    if (foot) foot.hidden = false;
  }

  function renderEditor() {
    if (state.inspectorTab === 'axioms') {
      renderAxiomEditor();
      return;
    }
    renderInspectorTabs();
    const body = $('#entity-editor');
    const foot = $('#editor-foot');
    if (!body) return;
    const selection = state.selection;
    const entity = selectedEntity();
    if (!state.current || !selection || !entity) {
      renderEditorHeader(null);
      body.innerHTML = EMPTY_EDITOR;
      if (foot) foot.hidden = true;
      return;
    }
    renderEditorHeader(entity);
    body.innerHTML = `<form class="onto-form" id="entity-form" data-kind="${esc(selection.type)}" autocomplete="off">
      ${entityFormMarkup(selection.type, entity)}
    </form>`;
    if (foot) foot.hidden = false;
    const nodeSave = $('#btn-save-node');
    if (nodeSave) nodeSave.disabled = false;
  }

  function renderEditorHeader(entity) {
    const eyebrow = $('#editor-eyebrow');
    const title = $('#editor-title');
    const sub = $('#editor-sub');
    const deleteBtn = $('#btn-delete');
    const nodeSave = $('#btn-save-node');
    if (!eyebrow || !title || !sub) return;
    if (!entity) {
      eyebrow.textContent = 'NODE EDITOR · PROTÉGÉ STYLE';
      title.textContent = '选择一个节点';
      sub.textContent = '点击网络图中的节点，在这里查看与编辑';
      if (deleteBtn) {
        deleteBtn.disabled = true;
        deleteBtn.hidden = false;
      }
      if (nodeSave) nodeSave.disabled = true;
      return;
    }
    const type = state.selection.type;
    const info = TYPES[type];
    eyebrow.textContent = `NODE EDITOR · ${info ? info.en : 'ENTITY'}`;
    title.innerHTML = `${esc(entity.label || entity.id)} <span class="onto-entity-badge onto-entity-badge--${esc(type)}">${esc(info ? info.en : '')}</span>`;
    const meta = (state.current && state.current.meta) || {};
    const iri = meta.iri ? `${meta.iri.replace(/[#/]$/, '')}#${entity.id}` : `:${entity.id}`;
    sub.textContent = iri;
    sub.title = iri;
    if (deleteBtn) {
      deleteBtn.disabled = false;
      deleteBtn.hidden = false;
    }
    if (nodeSave) nodeSave.disabled = false;
  }

  function fieldHTML(label, control, options = {}) {
    const hint = options.hint ? `<em class="onto-field__hint">${esc(options.hint)}</em>` : '';
    const mono = options.mono ? ` <em>${esc(options.mono)}</em>` : '';
    return `<label class="onto-field${options.wide ? ' onto-field--wide' : ''}"><span>${esc(label)}${mono}</span>${control}${hint}</label>`;
  }

  function textField(field, value, options = {}) {
    return fieldHTML(options.label || field, `<input type="${options.type || 'text'}" data-field="${esc(field)}" value="${esc(value)}"${options.readonly ? ' readonly' : ''} placeholder="${esc(options.placeholder || '')}">`, options);
  }

  function pickerHTML(field, values, options, placeholder = '添加…') {
    const selected = new Set(values || []);
    const optionMap = new Map(options.map((item) => [item.id, item]));
    const chips = (values || []).map((value) => {
      const option = optionMap.get(value);
      const label = option ? option.label : value;
      return `<span class="onto-chip"><span>${esc(label)}</span><em>${esc(value)}</em>
        <button type="button" data-action="remove-picker" data-field="${esc(field)}" data-value="${esc(value)}" aria-label="移除 ${esc(label)}">
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3l-6 6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
        </button></span>`;
    }).join('');
    const remaining = options.filter((item) => !selected.has(item.id));
    const choices = remaining.map((item) => `<option value="${esc(item.id)}">${esc(item.label)}${item.label !== item.id ? ` · ${esc(item.id)}` : ''}</option>`).join('');
    return `<div class="onto-picker">
      <div class="onto-picker__chips">${chips || '<span class="onto-picker__empty">暂未选择</span>'}</div>
      <select data-picker-add="${esc(field)}">
        <option value="">${remaining.length ? `+ ${esc(placeholder)}` : '没有更多可选项'}</option>
        ${choices}
      </select>
    </div>`;
  }

  function annotationRowsHTML(entity) {
    const list = entity.annotations || [];
    const known = new Map(ANNOTATION_OPTIONS);
    if (!list.length) return '<div class="onto-rows__empty">暂无附加注释</div>';
    return list.map((annotation, index) => {
      const options = [...ANNOTATION_OPTIONS];
      if (!known.has(annotation.property)) options.push([annotation.property, annotation.property]);
      return `<div class="onto-row onto-row--annotation">
        <select data-ann-index="${index}" data-ann-field="property">${options.map(([key, text]) => `<option value="${esc(key)}"${key === annotation.property ? ' selected' : ''}>${esc(text)} · ${esc(key)}</option>`).join('')}</select>
        <input data-ann-index="${index}" data-ann-field="value" value="${esc(annotation.value)}" placeholder="注释内容">
        <button class="onto-row__remove" type="button" data-action="remove-annotation" data-index="${index}" aria-label="删除注释">
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3l-6 6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
        </button>
      </div>`;
    }).join('');
  }

  function restrictionRowsHTML(entity) {
    const classOptions = sortEntities(currentEntities('classes')).map((item) => ({ id: item.id, label: entityLabel(item) }));
    const propertyOptions = sortEntities(currentEntities('object_properties')).map((item) => ({ id: item.id, label: entityLabel(item) }));
    const datalist = `<datalist id="onto-filler-list">${classOptions.map((item) => `<option value="${esc(item.id)}">${esc(item.label)}</option>`).join('')}${DATATYPES.map((item) => `<option value="${esc(item)}"></option>`).join('')}</datalist>`;
    if (!entity.restrictions || !entity.restrictions.length) {
      return `<div class="onto-rows__empty">暂无限制（Restriction）</div>${datalist}`;
    }
    return `<div class="onto-rows">${entity.restrictions.map((restriction, index) => {
      const isCardinality = ['min', 'max', 'exactly'].includes(restriction.kind);
      return `<div class="onto-row onto-row--restriction">
        <select data-res-index="${index}" data-res-field="on_property" title="约束属性">
          <option value="">选择对象属性</option>
          ${propertyOptions.map((item) => `<option value="${esc(item.id)}"${item.id === restriction.on_property ? ' selected' : ''}>${esc(item.label)} · ${esc(item.id)}</option>`).join('')}
        </select>
        <select data-res-index="${index}" data-res-field="kind" title="约束类型">${RESTRICTION_KINDS.map(([key, text]) => `<option value="${esc(key)}"${key === restriction.kind ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select>
        <input list="onto-filler-list" data-res-index="${index}" data-res-field="filler" value="${esc(restriction.filler)}" placeholder="填充类 / 字面量" title="填充类或字面量">
        <input type="number" min="0" data-res-index="${index}" data-res-field="cardinality" value="${restriction.cardinality == null ? '' : esc(restriction.cardinality)}" placeholder="基数" title="基数"${isCardinality ? '' : ' disabled'}>
        <button class="onto-row__remove" type="button" data-action="remove-restriction" data-index="${index}" aria-label="删除限制">
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3l-6 6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
        </button>
      </div>`;
    }).join('')}</div>${datalist}`;
  }

  function assertionRowsHTML(entity) {
    const objectProps = currentEntities('object_properties');
    const dataProps = currentEntities('data_properties');
    const entityOptions = allEntities().map((item) => ({ id: item.entity.id, label: entityLabel(item.entity) }));
    const datalist = `<datalist id="onto-assertion-value-list">${entityOptions.map((item) => `<option value="${esc(item.id)}">${esc(item.label)}</option>`).join('')}</datalist>`;
    if (!entity.assertions || !entity.assertions.length) {
      return `<div class="onto-rows__empty">暂无属性断言</div>${datalist}`;
    }
    return `<div class="onto-rows">${entity.assertions.map((assertion, index) => {
      const options = [];
      objectProps.forEach((item) => options.push({ id: item.id, label: entityLabel(item), kind: 'object' }));
      dataProps.forEach((item) => options.push({ id: item.id, label: entityLabel(item), kind: 'data' }));
      if (!options.some((item) => item.id === assertion.property)) options.push({ id: assertion.property, label: assertion.property, kind: 'data' });
      return `<div class="onto-row onto-row--assertion">
        <select data-asi-index="${index}" data-asi-field="property">${options.map((item) => `<option value="${esc(item.id)}"${item.id === assertion.property ? ' selected' : ''}>${esc(item.label)} · ${esc(item.id)}</option>`).join('')}</select>
        <input list="onto-assertion-value-list" data-asi-index="${index}" data-asi-field="value" value="${esc(assertion.value)}" placeholder="${assertion.value_type === 'iri' ? '个体标识' : '字面量'}">
        <button class="onto-row__remove" type="button" data-action="remove-assertion" data-index="${index}" aria-label="删除断言">
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3l-6 6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
        </button>
      </div>`;
    }).join('')}</div>${datalist}`;
  }

  function annotationSection(entity) {
    return `<section class="onto-form__section">
      <header class="onto-form__section-head">
        <h3 class="onto-form__section-title">附加注释 <em>ANNOTATIONS</em></h3>
        <button class="onto-addrow" type="button" data-action="add-annotation">${icon('M8 3v10M3 8h10')} 添加注释</button>
      </header>
      <div class="onto-rows">${annotationRowsHTML(entity)}</div>
    </section>`;
  }

  function entityFormMarkup(type, entity) {
    const classOptions = sortEntities(currentEntities('classes')).map((item) => ({ id: item.id, label: entityLabel(item) }));
    const objectOptions = sortEntities(currentEntities('object_properties')).map((item) => ({ id: item.id, label: entityLabel(item) }));
    const dataOptions = sortEntities(currentEntities('data_properties')).map((item) => ({ id: item.id, label: entityLabel(item) }));

    const identity = `<section class="onto-form__section">
      <header class="onto-form__section-head">
        <h3 class="onto-form__section-title">标识与标签 <em>IDENTITY</em></h3>
      </header>
      <div class="onto-form__grid">
        ${textField('id', entity.id, { label: 'IRI 片段（标识）', readonly: true, hint: '创建后不可修改；导出时拼接为命名空间下的完整 IRI' })}
        ${textField('label', entity.label, { label: '标签 · rdfs:label', hint: 'Protégé 中显示在实体名称旁的可读标签' })}
        ${fieldHTML('注释 · rdfs:comment', `<textarea data-field="comment" rows="3" placeholder="用自然语言描述该实体的语义…">${esc(entity.comment)}</textarea>`, { wide: true, hint: 'Protégé 的 Annotations / rdfs:comment' })}
      </div>
    </section>`;

    if (type === 'classes') {
      const selfOptions = classOptions.filter((item) => item.id !== entity.id);
      return `${identity}
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">类描述 <em>DESCRIPTION</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('SubClass Of · 父类', pickerHTML('parents', entity.parents, selfOptions, '添加父类'), { hint: 'rdfs:subClassOf · 可添加多个父类', wide: true })}
            ${fieldHTML('Equivalent To · 等价类', pickerHTML('equivalents', entity.equivalents, selfOptions, '添加等价类'), { hint: 'owl:equivalentClass' })}
            ${fieldHTML('Disjoint With · 不相交类', pickerHTML('disjoints', entity.disjoints, selfOptions, '添加不相交类'), { hint: 'owl:disjointWith' })}
          </div>
        </section>
        <section class="onto-form__section">
          <header class="onto-form__section-head">
            <h3 class="onto-form__section-title">限制 <em>RESTRICTIONS</em></h3>
            <button class="onto-addrow" type="button" data-action="add-restriction">${icon('M8 3v10M3 8h10')} 添加限制</button>
          </header>
          ${restrictionRowsHTML(entity)}
        </section>
        ${annotationSection(entity)}`;
    }

    if (type === 'object_properties') {
      const inverseOptions = ['<option value="">无逆属性</option>'].concat(
        objectOptions.filter((item) => item.id !== entity.id).map((item) => `<option value="${esc(item.id)}"${item.id === entity.inverse ? ' selected' : ''}>${esc(item.label)} · ${esc(item.id)}</option>`)
      ).join('');
      const characteristicChecks = CHARACTERISTICS.map(([key, text]) => `<label class="onto-check"><input type="checkbox" data-characteristic="${esc(key)}"${(entity.characteristics || []).includes(key) ? ' checked' : ''}>${esc(text)}</label>`).join('');
      return `${identity}
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">属性描述 <em>PROPERTY DESCRIPTION</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('Domains · 定义域', pickerHTML('domain', entity.domain, classOptions, '添加定义域类'), { hint: 'rdfs:domain' })}
            ${fieldHTML('Ranges · 值域', pickerHTML('range', entity.range, classOptions, '添加值域类'), { hint: 'rdfs:range' })}
            ${fieldHTML('SuperProperty Of · 父属性', pickerHTML('parents', entity.parents, objectOptions.filter((item) => item.id !== entity.id), '添加父属性'), { hint: 'rdfs:subPropertyOf' })}
            ${fieldHTML('Inverse Of · 逆属性', `<select data-field="inverse">${inverseOptions}</select>`, { hint: 'owl:inverseOf' })}
          </div>
        </section>
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">属性特征 <em>CHARACTERISTICS</em></h3></header>
          <div class="onto-checkgroup">${characteristicChecks}</div>
        </section>
        ${annotationSection(entity)}`;
    }

    if (type === 'data_properties') {
      const ranges = [...DATATYPES];
      if (entity.range && !ranges.includes(entity.range)) ranges.push(entity.range);
      return `${identity}
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">数据属性描述 <em>DATA PROPERTY</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('Domains · 定义域', pickerHTML('domain', entity.domain, classOptions, '添加定义域类'), { hint: 'rdfs:domain' })}
            ${fieldHTML('Ranges · 值域', `<select data-field="range">${ranges.map((item) => `<option value="${esc(item)}"${item === entity.range ? ' selected' : ''}>${esc(item)}</option>`).join('')}</select>`, { hint: 'rdfs:range · 字面量数据类型' })}
            ${fieldHTML('SuperProperty Of · 父属性', pickerHTML('parents', entity.parents, dataOptions.filter((item) => item.id !== entity.id), '添加父属性'), { hint: 'rdfs:subPropertyOf' })}
            <label class="onto-check" style="align-self:end;margin-bottom:2px"><input type="checkbox" data-field="functional"${entity.functional ? ' checked' : ''}> 函数式 Functional</label>
          </div>
        </section>
        ${annotationSection(entity)}`;
    }

    return `${identity}
      <section class="onto-form__section">
        <header class="onto-form__section-head"><h3 class="onto-form__section-title">类型 <em>rdf:type</em></h3></header>
        ${fieldHTML('所属概念类', pickerHTML('types', entity.types, classOptions, '添加类型'), { hint: '个体的 rdf:type 断言', wide: true })}
      </section>
      <section class="onto-form__section">
        <header class="onto-form__section-head">
          <h3 class="onto-form__section-title">属性断言 <em>ASSERTIONS</em></h3>
          <button class="onto-addrow" type="button" data-action="add-assertion">${icon('M8 3v10M3 8h10')} 添加断言</button>
        </header>
        ${assertionRowsHTML(entity)}
      </section>
      ${annotationSection(entity)}`;
  }

  /* ------------------------------------------------------------------------
     语义网络 ForceGraph
     ------------------------------------------------------------------------ */
  class ForceGraph {
    constructor(canvas, stage, options = {}) {
      this.canvas = canvas;
      this.stage = stage;
      this.ctx = canvas.getContext('2d');
      this.onSelect = options.onSelect || (() => {});
      this.nodes = [];
      this.links = [];
      this.nodeMap = new Map();
      this.selectedKey = '';
      this.hoverKey = '';
      this.dragKey = '';
      this.dragOffset = { x: 0, y: 0 };
      this.transform = { x: 0, y: 0, k: 1 };
      this.panning = false;
      this.panStart = null;
      this.pointerMoved = false;
      this.alpha = 0;
      this.width = 0;
      this.height = 0;
      this.allLabels = false;
      this.matchKeys = new Set();
      this.focusedKey = '';
      this.initialized = false;
      this.fitted = false;
      this.stretchFactor = 1;
      this.radial = false;
      this.bind();
      this.resize();
      if ('ResizeObserver' in window) {
        this.observer = new ResizeObserver(() => this.resize());
        this.observer.observe(stage);
      }
      window.addEventListener('resize', () => this.resize());
    }

    bind() {
      this.canvas.addEventListener('pointerdown', (event) => this.onPointerDown(event));
      this.canvas.addEventListener('pointermove', (event) => this.onPointerMove(event));
      this.canvas.addEventListener('pointerup', (event) => this.onPointerUp(event));
      this.canvas.addEventListener('pointercancel', (event) => this.onPointerUp(event));
      this.canvas.addEventListener('pointerleave', () => {
        if (!this.panning && !this.dragKey) {
          this.hoverKey = '';
          this.draw();
        }
      });
      this.canvas.addEventListener('wheel', (event) => this.onWheel(event), { passive: false });
      this.canvas.addEventListener('dblclick', () => this.fit());
    }

    resize() {
      const rect = this.stage.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      this.width = rect.width;
      this.height = rect.height;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.canvas.width = Math.round(rect.width * dpr);
      this.canvas.height = Math.round(rect.height * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.dpr = dpr;
      if (!this.fitted && this.nodes.length) {
        this.fit();
        this.initialized = true;
      } else {
        this.draw();
      }
    }

    setData(data, options = {}) {
      const previous = new Map(this.nodes.map((node) => [node.key, node]));
      const ringRadius = 90 + Math.sqrt(Math.max(1, data.nodes.length)) * 26;
      const nodes = (data.nodes || []).map((raw, index) => {
        const old = previous.get(raw.key);
        const angle = (index / Math.max(1, data.nodes.length)) * Math.PI * 2;
        const ring = ringRadius + (index % 5) * 38;
        return {
          ...raw,
          x: old ? old.x : Math.cos(angle) * ring,
          y: old ? old.y : Math.sin(angle) * ring,
          vx: 0,
          vy: 0,
          degree: 0,
          radius: raw.kind === 'individual' ? 7 : 9,
        };
      });
      this.nodeMap = new Map(nodes.map((node) => [node.key, node]));
      nodes.forEach((node) => {
        this.nodeMap.set(`${node.entityType}:${node.id}`, node);
      });
      this.links = (data.links || []).map((raw) => ({
        ...raw,
        source: this.nodeMap.get(raw.sourceKey),
        target: this.nodeMap.get(raw.targetKey),
      })).filter((link) => link.source && link.target);
      this.links.forEach((link) => {
        link.source.degree += 1;
        link.target.degree += 1;
      });
      nodes.forEach((node) => {
        node.radius = node.kind === 'individual' ? 7 : 9 + Math.min(7, Math.sqrt(node.degree) * 2.2);
      });
      const hadNodes = previous.size > 0;
      const gainedNodes = nodes.some((node) => !previous.has(node.key));
      const shouldSettle = !hadNodes || options.fit || gainedNodes || nodes.length !== previous.size;
      this.nodes = nodes;
      this.radial = !!(data && data.radial);
      const propertyKey = this.selectedKey.startsWith('object_properties:')
        && this.links.some((link) => link.propertyId && `object_properties:${link.propertyId}` === this.selectedKey);
      this.selectedKey = this.selectedKey && (this.nodeMap.has(this.selectedKey) || propertyKey) ? this.selectedKey : '';
      this.hoverKey = '';
      if (this.radial) {
        const sameNodes = previous.size === nodes.length && nodes.every((node) => previous.has(node.key));
        if (!sameNodes || options.fit || !this.initialized) {
          this.layoutRadial();
          this.applyAspectStretch();
          this.fit();
        } else {
          this.draw();
        }
        this.alpha = 0;
        this.initialized = true;
        return;
      }
      if (shouldSettle) {
        if (this.stretchFactor !== 1) {
          this.nodes.forEach((node) => { node.x /= this.stretchFactor; });
          this.stretchFactor = 1;
        }
        const iterations = this.nodes.length > 220
          ? 55
          : this.nodes.length > 140
            ? 80
            : this.nodes.length > 80
              ? 110
              : this.nodes.length > 40
                ? 180
                : 240;
        for (let i = 0; i < iterations; i += 1) this.tick(true);
        this.applyAspectStretch();
      }
      this.alpha = 0;
      if (options.fit || !this.initialized || shouldSettle) {
        this.initialized = true;
        this.fit();
      } else {
        this.draw();
      }
    }

    setSelected(key) {
      this.selectedKey = key || '';
      this.draw();
    }

    setAllLabels(value) {
      this.allLabels = !!value;
      this.draw();
    }

    setMatches(keys) {
      this.matchKeys = new Set(keys || []);
      this.draw();
    }

    // 将视口中心移到节点（或某个关系的两端连线中心），并保证节点处于可读的缩放比例。
    focusKey(key) {
      if (!this.width || !this.height) return false;
      let x = 0;
      let y = 0;
      const targetNode = this.nodeMap.get(key);
      if (targetNode) {
        x = targetNode.x;
        y = targetNode.y;
      } else if (key.startsWith('object_properties:')) {
        const propertyId = key.slice('object_properties:'.length);
        const related = this.links.filter((link) => link.propertyId === propertyId);
        if (!related.length) return false;
        const endpoints = [...new Set(related.flatMap((link) => [link.source, link.target]))];
        x = endpoints.reduce((sum, node) => sum + node.x, 0) / endpoints.length;
        y = endpoints.reduce((sum, node) => sum + node.y, 0) / endpoints.length;
      } else {
        return false;
      }
      const nextScale = Math.min(1.45, Math.max(targetNode ? 0.95 : 0.82, Math.min(this.transform.k, 1.45)));
      this.transform.k = nextScale;
      this.transform.x = this.width / 2 - x * nextScale;
      this.transform.y = this.height / 2 - y * nextScale;
      this.focusedKey = key;
      this.draw();
      return true;
    }

    tick(settle) {
      const nodes = this.nodes;
      if (!nodes.length) return;
      const alpha = settle ? 1 : this.alpha;
      const charge = 9200 * Math.min(1, Math.sqrt(90 / Math.max(1, nodes.length)));
      for (let i = 0; i < nodes.length; i += 1) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j += 1) {
          const b = nodes[j];
          let dx = b.x - a.x;
          let dy = b.y - a.y;
          let distance = Math.hypot(dx, dy);
          if (distance < 0.01) {
            dx = (Math.random() - 0.5) * 2;
            dy = (Math.random() - 0.5) * 2;
            distance = Math.hypot(dx, dy) || 1;
          }
          const force = (charge / (distance * distance)) * alpha;
          const fx = (dx / distance) * force;
          const fy = (dy / distance) * force;
          a.vx -= fx;
          a.vy -= fy;
          b.vx += fx;
          b.vy += fy;
          const minDistance = a.radius + b.radius + 34;
          if (distance < minDistance) {
            const push = ((minDistance - distance) / distance) * 0.24 * alpha;
            a.vx -= dx * push;
            a.vy -= dy * push;
            b.vx += dx * push;
            b.vy += dy * push;
          }
        }
      }
      this.links.forEach((link) => {
        const a = link.source;
        const b = link.target;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const distance = Math.hypot(dx, dy) || 1;
        const desired = link.kind === 'subclass' ? 128 : link.kind === 'type' ? 104 : 168;
        const force = ((distance - desired) / distance) * 0.035 * alpha;
        const fx = dx * force;
        const fy = dy * force;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      });
      nodes.forEach((node) => {
        if (node.key === this.dragKey) {
          node.vx = 0;
          node.vy = 0;
          return;
        }
        node.vx -= node.x * 0.0022 * alpha;
        node.vy -= node.y * 0.0022 * alpha;
        node.vx *= 0.86;
        node.vy *= 0.86;
        node.x += node.vx;
        node.y += node.vy;
      });
      if (!settle) this.alpha *= 0.984;
    }

    worldToScreen(point) {
      return {
        x: point.x * this.transform.k + this.transform.x,
        y: point.y * this.transform.k + this.transform.y,
      };
    }

    screenToWorld(point) {
      return {
        x: (point.x - this.transform.x) / this.transform.k,
        y: (point.y - this.transform.y) / this.transform.k,
      };
    }

    pointerPosition(event) {
      const rect = this.canvas.getBoundingClientRect();
      return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    }

    hitTest(point) {
      const world = this.screenToWorld(point);
      for (let i = this.nodes.length - 1; i >= 0; i -= 1) {
        const node = this.nodes[i];
        const padding = 4 / this.transform.k;
        if (Math.hypot(node.x - world.x, node.y - world.y) <= node.radius + padding) return node;
      }
      return null;
    }

    onPointerDown(event) {
      const point = this.pointerPosition(event);
      const node = this.hitTest(point);
      this.pointerMoved = false;
      this.pointerDownAt = point;
      this.canvas.setPointerCapture(event.pointerId);
      if (node) {
        const world = this.screenToWorld(point);
        this.dragKey = node.key;
        this.dragOffset = { x: node.x - world.x, y: node.y - world.y };
        this.canvas.classList.add('is-dragging');
      } else {
        this.panning = true;
        this.panStart = { x: event.clientX, y: event.clientY, tx: this.transform.x, ty: this.transform.y };
        this.canvas.classList.add('is-dragging');
      }
    }

    onPointerMove(event) {
      const point = this.pointerPosition(event);
      if (this.dragKey) {
        const node = this.nodeMap.get(this.dragKey);
        if (node) {
          const world = this.screenToWorld(point);
          node.x = world.x + this.dragOffset.x;
          node.y = world.y + this.dragOffset.y;
          node.vx = 0;
          node.vy = 0;
          if (this.pointerDownAt && Math.hypot(point.x - this.pointerDownAt.x, point.y - this.pointerDownAt.y) > 3) {
            this.pointerMoved = true;
          }
          this.draw();
        }
        return;
      }
      if (this.panning && this.panStart) {
        this.transform.x = this.panStart.tx + (event.clientX - this.panStart.x);
        this.transform.y = this.panStart.ty + (event.clientY - this.panStart.y);
        if (this.pointerDownAt && Math.hypot(point.x - this.pointerDownAt.x, point.y - this.pointerDownAt.y) > 3) {
          this.pointerMoved = true;
        }
        this.draw();
        return;
      }
      const node = this.hitTest(point);
      const key = node ? node.key : '';
      if (key !== this.hoverKey) {
        this.hoverKey = key;
        this.canvas.style.cursor = node ? 'pointer' : 'grab';
        this.draw();
      }
    }

    onPointerUp(event) {
      const point = this.pointerPosition(event);
      const wasDragging = !!this.dragKey;
      const draggedKey = this.dragKey;
      this.dragKey = '';
      this.panning = false;
      this.panStart = null;
      this.canvas.classList.remove('is-dragging');
      this.canvas.style.cursor = 'grab';
      if (!this.pointerMoved) {
        const node = this.hitTest(point) || (wasDragging ? this.nodeMap.get(draggedKey) : null);
        if (node) this.onSelect(node);
      }
      this.pointerMoved = false;
      this.draw();
    }

    onWheel(event) {
      event.preventDefault();
      const point = this.pointerPosition(event);
      const world = this.screenToWorld(point);
      const factor = Math.exp(-event.deltaY * 0.0012);
      const next = Math.min(3, Math.max(0.25, this.transform.k * factor));
      if (next === this.transform.k) return;
      this.transform.k = next;
      this.transform.x = point.x - world.x * next;
      this.transform.y = point.y - world.y * next;
      this.draw();
    }

    fit() {
      if (!this.nodes.length || !this.width || !this.height) return;
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      this.nodes.forEach((node) => {
        minX = Math.min(minX, node.x - node.radius);
        minY = Math.min(minY, node.y - node.radius);
        maxX = Math.max(maxX, node.x + node.radius);
        maxY = Math.max(maxY, node.y + node.radius);
      });
      const padding = 64;
      const width = Math.max(1, maxX - minX);
      const height = Math.max(1, maxY - minY);
      const scale = Math.min((this.width - padding * 2) / width, (this.height - padding * 2) / height, 2.4);
      const k = Math.max(0.15, Math.min(scale, 2.4));
      this.transform.k = k;
      this.transform.x = this.width / 2 - ((minX + maxX) / 2) * k;
      this.transform.y = this.height / 2 - ((minY + maxY) / 2) * k;
      this.fitted = true;
      this.draw();
    }

    relayout() {
      this.stretchFactor = 1;
      if (this.radial) {
        this.layoutRadial();
        this.applyAspectStretch();
        this.alpha = 0;
        this.fit();
        return;
      }
      this.nodes.forEach((node, index) => {
        const angle = (index / Math.max(1, this.nodes.length)) * Math.PI * 2;
        const ring = 80 + (index % 6) * 42;
        node.x = Math.cos(angle) * ring + (Math.random() - 0.5) * 22;
        node.y = Math.sin(angle) * ring + (Math.random() - 0.5) * 22;
        node.vx = 0;
        node.vy = 0;
      });
      const iterations = this.nodes.length > 80 ? 130 : this.nodes.length > 40 ? 200 : 260;
      for (let i = 0; i < iterations; i += 1) this.tick(true);
      this.applyAspectStretch();
      this.alpha = 0;
      this.fit();
    }

    layoutRadial() {
      const classes = this.nodes.filter((node) => node.kind !== 'individual');
      const individuals = this.nodes.filter((node) => node.kind === 'individual');

      const byDepth = new Map();
      classes.forEach((node) => {
        const depth = Number.isFinite(node.depth) ? node.depth : 0;
        if (!byDepth.has(depth)) byDepth.set(depth, []);
        byDepth.get(depth).push(node);
      });
      const depths = [...byDepth.keys()].sort((a, b) => a - b);
      const step = 128;
      depths.forEach((depth) => {
        const list = byDepth.get(depth);
        list.sort((a, b) => (a.branch - b.branch) || a.label.localeCompare(b.label, 'zh-Hans-CN'));
        const radius = 118 + depth * step;
        const offset = -Math.PI / 2 + depth * 0.42;
        list.forEach((node, index) => {
          const angle = (index / Math.max(1, list.length)) * Math.PI * 2 + offset;
          node.x = Math.cos(angle) * radius;
          node.y = Math.sin(angle) * radius;
          node.vx = 0;
          node.vy = 0;
        });
      });

      individuals.forEach((node) => {
        const typeNode = node.typeKey ? this.nodeMap.get(node.typeKey) : null;
        const baseX = typeNode ? typeNode.x : 0;
        const baseY = typeNode ? typeNode.y : 0;
        const angle = Math.atan2(baseY, baseX) + (Math.random() - 0.5) * 0.3;
        const radius = (Math.hypot(baseX, baseY) || 1) + 34 + Math.random() * 18;
        node.x = Math.cos(angle) * radius;
        node.y = Math.sin(angle) * radius;
        node.vx = 0;
        node.vy = 0;
      });
    }

    applyAspectStretch() {
      if (!this.nodes.length || !this.height) return;
      const aspect = this.width / Math.max(1, this.height);
      if (aspect < 1.75) return;
      const stretch = Math.min(1.45, 1 + (aspect - 1.75) * 0.32);
      this.stretchFactor = stretch;
      this.nodes.forEach((node) => {
        node.x *= stretch;
      });
    }

    draw() {
      const ctx = this.ctx;
      if (!ctx) return;
      ctx.clearRect(0, 0, this.width, this.height);
      ctx.save();
      ctx.translate(this.transform.x, this.transform.y);
      ctx.scale(this.transform.k, this.transform.k);
      const scale = this.transform.k;
      const activeKey = this.hoverKey || this.selectedKey;
      const activeNode = (activeKey ? this.nodeMap.get(activeKey) : null)
        || (this.selectedKey.startsWith('data_properties:') && this.focusedKey ? this.nodeMap.get(this.focusedKey) : null);
      const activeLinks = new Set();
      if (activeNode) {
        this.links.forEach((link) => {
          if (link.source === activeNode || link.target === activeNode) activeLinks.add(link);
        });
      }
      const selectedPropertyId = this.selectedKey.startsWith('object_properties:')
        ? this.selectedKey.slice('object_properties:'.length)
        : '';
      const searching = this.matchKeys.size > 0;
      let selfLoopCount = 0;

      this.links.forEach((link) => {
        const highlighted = activeLinks.has(link) || (!!selectedPropertyId && link.propertyId === selectedPropertyId);
        const color = link.kind === 'subclass'
          ? `rgba(96, 165, 250, ${highlighted ? 0.9 : 0.24})`
          : link.kind === 'type'
            ? `rgba(251, 191, 36, ${highlighted ? 0.85 : 0.2})`
            : `rgba(45, 212, 191, ${highlighted ? 0.95 : 0.3})`;
        const width = (highlighted ? 1.8 : 0.9) / Math.max(0.55, scale);
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.setLineDash(link.kind === 'subclass' ? [3 / scale, 4 / scale] : []);
        let endX = 0;
        let endY = 0;
        let arrowAngle = 0;
        let labelX = 0;
        let labelY = 0;
        if (link.source === link.target) {
          // 自反关系（如「包含」的定义域与值域相同）画成节点上方的环，避免退化为零长度线段。
          const node = link.source;
          const side = selfLoopCount;
          selfLoopCount += 1;
          const spread = side === 0 ? -0.62 : (side % 2 === 1 ? 0.62 : (side % 4 === 2 ? -1.65 : 1.65));
          const theta = -Math.PI / 2 + spread;
          const startTheta = theta - 0.42;
          const finishTheta = theta + 0.42;
          const loopRadius = node.radius + 4;
          const startX = node.x + Math.cos(startTheta) * loopRadius;
          const startY = node.y + Math.sin(startTheta) * loopRadius;
          endX = node.x + Math.cos(finishTheta) * (loopRadius + 1);
          endY = node.y + Math.sin(finishTheta) * (loopRadius + 1);
          const tip = loopRadius + 38 + Math.min(2, Math.floor(side / 2)) * 9;
          const controlX = node.x + Math.cos(theta) * tip;
          const controlY = node.y + Math.sin(theta) * tip;
          ctx.beginPath();
          ctx.moveTo(startX, startY);
          ctx.quadraticCurveTo(controlX, controlY, endX, endY);
          ctx.stroke();
          arrowAngle = Math.atan2(endY - controlY, endX - controlX);
          labelX = node.x + Math.cos(theta) * (tip - 4);
          labelY = node.y + Math.sin(theta) * (tip - 4);
        } else {
          const dx = link.target.x - link.source.x;
          const dy = link.target.y - link.source.y;
          const distance = Math.hypot(dx, dy) || 1;
          const ux = dx / distance;
          const uy = dy / distance;
          const startX = link.source.x + ux * (link.source.radius + 2);
          const startY = link.source.y + uy * (link.source.radius + 2);
          endX = link.target.x - ux * (link.target.radius + 4);
          endY = link.target.y - uy * (link.target.radius + 4);
          arrowAngle = Math.atan2(dy, dx);
          labelX = (link.source.x + link.target.x) / 2;
          labelY = (link.source.y + link.target.y) / 2;
          ctx.beginPath();
          ctx.moveTo(startX, startY);
          ctx.lineTo(endX, endY);
          ctx.stroke();
        }
        ctx.setLineDash([]);
        if (link.kind !== 'subclass') {
          const size = (highlighted ? 5 : 3.4) / Math.max(0.65, scale);
          ctx.beginPath();
          ctx.moveTo(endX, endY);
          ctx.lineTo(endX - Math.cos(arrowAngle - 0.42) * size, endY - Math.sin(arrowAngle - 0.42) * size);
          ctx.lineTo(endX - Math.cos(arrowAngle + 0.42) * size, endY - Math.sin(arrowAngle + 0.42) * size);
          ctx.closePath();
          ctx.fillStyle = color;
          ctx.fill();
        }
        if (link.label && (this.allLabels || highlighted)) {
          const midX = labelX;
          const midY = labelY;
          const fontSize = 9.5 / Math.max(0.55, scale);
          ctx.font = `500 ${fontSize}px "Microsoft YaHei UI", sans-serif`;
          const paddingX = 5 / scale;
          const textWidth = ctx.measureText(link.label).width;
          const boxWidth = textWidth + paddingX * 2;
          const boxHeight = fontSize + 5 / scale;
          ctx.fillStyle = 'rgba(3, 11, 22, 0.86)';
          ctx.strokeStyle = highlighted ? 'rgba(103, 232, 249, 0.4)' : 'rgba(125, 196, 235, 0.12)';
          ctx.lineWidth = 0.7 / scale;
          roundRect(ctx, midX - boxWidth / 2, midY - boxHeight / 2, boxWidth, boxHeight, 4 / scale);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = highlighted ? '#c7f7ff' : 'rgba(185, 205, 227, 0.68)';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(link.label, midX, midY + 0.5 / scale);
        }
      });

      const ordered = [...this.nodes].sort((a, b) => {
        const aActive = activeKey && a.key === activeKey ? 1 : 0;
        const bActive = activeKey && b.key === activeKey ? 1 : 0;
        return aActive - bActive;
      });
      ordered.forEach((node) => {
        const highlighted = activeKey && node.key === activeKey;
        const isSelected = node.key === this.selectedKey;
        const isMatch = searching && this.matchKeys.has(node.key);
        const isClass = node.kind === 'class';
        const fill = isClass ? '#0e7490' : '#b45309';
        const glow = isClass ? 'rgba(34, 211, 238, 0.85)' : 'rgba(251, 191, 36, 0.8)';
        ctx.save();
        if (searching && !isMatch && !highlighted && !isSelected) ctx.globalAlpha = 0.3;
        ctx.shadowColor = highlighted || isSelected ? glow : 'rgba(0, 0, 0, 0.45)';
        ctx.shadowBlur = (highlighted || isSelected ? 22 : 10) / Math.max(0.6, scale);
        ctx.beginPath();
        ctx.arc(node.x, node.y, node.radius, 0, Math.PI * 2);
        ctx.fillStyle = fill;
        ctx.fill();
        ctx.shadowBlur = 0;
        ctx.lineWidth = (isSelected ? 2.4 : 1.2) / Math.max(0.6, scale);
        ctx.strokeStyle = isSelected
          ? '#f4fdff'
          : isMatch
            ? '#fde68a'
            : isClass
              ? 'rgba(103, 232, 249, 0.85)'
              : 'rgba(253, 230, 138, 0.9)';
        ctx.stroke();
        if (isMatch && !isSelected) {
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.radius + 4.5 / Math.max(0.6, scale), 0, Math.PI * 2);
          ctx.strokeStyle = 'rgba(253, 230, 138, 0.88)';
          ctx.lineWidth = 1.4 / Math.max(0.6, scale);
          ctx.stroke();
        }
        if (isSelected) {
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.radius + 5 / Math.max(0.6, scale), 0, Math.PI * 2);
          ctx.strokeStyle = 'rgba(103, 232, 249, 0.55)';
          ctx.lineWidth = 1 / Math.max(0.6, scale);
          ctx.setLineDash([2 / scale, 3 / scale]);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        ctx.restore();
      });

      if (scale > 0.18) {
        const placed = [];
        const labels = ordered
          .map((node) => {
            const highlighted = activeKey && node.key === activeKey;
            const isSelected = node.key === this.selectedKey;
            const isMatch = searching && this.matchKeys.has(node.key);
            const fontSize = (highlighted || isSelected || isMatch ? 12 : 10.5) / Math.max(0.34, scale);
            return { node, highlighted, isSelected, isMatch, fontSize, priority: isSelected ? 4 : highlighted ? 3 : isMatch ? 2.5 : 1 + node.degree / 100 };
          })
          .sort((a, b) => b.priority - a.priority);
        labels.forEach(({ node, highlighted, isSelected, isMatch, fontSize }) => {
          const label = node.label || node.id;
          const font = `${highlighted || isSelected || isMatch ? 600 : 500} ${fontSize}px "Microsoft YaHei UI", "PingFang SC", sans-serif`;
          ctx.font = font;
          const textWidth = ctx.measureText(label).width;
          const labelY = node.y + node.radius + 5 / Math.max(0.34, scale);
          const padX = 2.5 / Math.max(0.34, scale);
          const rect = {
            x: node.x - textWidth / 2 - padX,
            y: labelY - 1.5 / Math.max(0.34, scale),
            w: textWidth + padX * 2,
            h: fontSize + 2 / Math.max(0.34, scale),
          };
          if (!isSelected && !highlighted) {
            const overlaps = placed.some((other) => (
              rect.x < other.x + other.w
              && rect.x + rect.w > other.x
              && rect.y < other.y + other.h
              && rect.y + rect.h > other.y
            ));
            if (overlaps) return;
          }
          placed.push(rect);
          ctx.save();
          ctx.globalAlpha = searching && !isMatch && !highlighted && !isSelected ? 0.38 : 1;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'top';
          ctx.lineWidth = 3 / Math.max(0.34, scale);
          ctx.strokeStyle = 'rgba(2, 7, 16, 0.9)';
          ctx.strokeText(label, node.x, labelY);
          ctx.fillStyle = highlighted || isSelected ? '#f2fdff' : isMatch ? '#fff7d6' : 'rgba(214, 234, 248, 0.9)';
          ctx.fillText(label, node.x, labelY);
          ctx.restore();
        });
      }

      ctx.restore();
    }
  }

  function roundRect(ctx, x, y, width, height, radius) {
    const r = Math.min(radius, width / 2, height / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + width, y, x + width, y + height, r);
    ctx.arcTo(x + width, y + height, x, y + height, r);
    ctx.arcTo(x, y + height, x, y, r);
    ctx.arcTo(x, y, x + width, y, r);
    ctx.closePath();
  }

  /* ------------------------------------------------------------------------
     语义网络数据：按层级广度优先取前 GRAPH_NODE_LIMIT 个概念类；
     新建或智能体刚插入的节点会被强制纳入，保证实时出现在图上。
     ------------------------------------------------------------------------ */
  const GRAPH_NODE_LIMIT = 90;
  const GRAPH_RADIAL_THRESHOLD = 150;

  function buildGraphData() {
    if (!state.current) return { nodes: [], links: [], truncated: false, classTotal: 0, radial: false };
    const classes = currentEntities('classes');
    const individuals = state.graphIndividuals ? currentEntities('individuals') : [];
    const classIds = new Set(classes.map((item) => item.id));

    const childrenMap = new Map();
    const roots = [];
    classes.forEach((entity) => {
      const parents = (entity.parents || []).filter((parent) => classIds.has(parent));
      if (parents.length) {
        parents.forEach((parent) => {
          if (!childrenMap.has(parent)) childrenMap.set(parent, []);
          childrenMap.get(parent).push(entity);
        });
      } else {
        roots.push(entity);
      }
    });
    roots.sort((a, b) => entityLabel(a).localeCompare(entityLabel(b), 'zh-Hans-CN'));
    childrenMap.forEach((list) => list.sort((a, b) => entityLabel(a).localeCompare(entityLabel(b), 'zh-Hans-CN')));

    const picked = [];
    const pickedIds = new Set();
    const meta = new Map();
    const queue = roots.map((entity, index) => ({ entity, depth: 0, branch: index }));
    while (queue.length && picked.length < GRAPH_NODE_LIMIT) {
      const item = queue.shift();
      if (pickedIds.has(item.entity.id)) continue;
      pickedIds.add(item.entity.id);
      picked.push(item.entity);
      meta.set(item.entity.id, { depth: item.depth, branch: item.branch });
      (childrenMap.get(item.entity.id) || []).forEach((child) => {
        if (!pickedIds.has(child.id)) {
          queue.push({ entity: child, depth: item.depth + 1, branch: item.branch });
        }
      });
    }
    const truncated = picked.length < classes.length;

    // 新建 / 智能体插入的概念类即使超出 BFS 截取上限，也必须在网络图中实时可见。
    const forcedIds = [...(state.forcedVisible || [])].filter((id) => classIds.has(id) && !pickedIds.has(id));
    let pending = forcedIds.slice();
    for (let pass = 0; pass < 6 && pending.length; pass += 1) {
      const remaining = [];
      pending.forEach((id) => {
        const entity = classes.find((item) => item.id === id);
        if (!entity) return;
        let position = null;
        (entity.parents || []).forEach((parent) => {
          if (!position && meta.has(parent)) position = { depth: meta.get(parent).depth + 1, branch: meta.get(parent).branch };
        });
        if (!position && pass < 5) {
          remaining.push(id);
          return;
        }
        if (!position) position = { depth: 0, branch: picked.length % 7 };
        picked.push(entity);
        pickedIds.add(id);
        meta.set(id, position);
      });
      pending = remaining;
    }

    const nodes = picked.map((entity) => {
      const position = meta.get(entity.id) || { depth: 0, branch: 0 };
      return {
        key: `classes:${entity.id}`,
        id: entity.id,
        kind: 'class',
        entityType: 'classes',
        label: entityLabel(entity),
        depth: position.depth,
        branch: position.branch,
      };
    });
    const pickedIndividuals = individuals.filter((entity) =>
      (entity.types || []).some((type) => pickedIds.has(type))
    );
    pickedIndividuals.forEach((entity) => {
      const typeId = (entity.types || []).find((type) => pickedIds.has(type)) || '';
      const typeMeta = meta.get(typeId) || { depth: 0, branch: 0 };
      nodes.push({
        key: `individuals:${entity.id}`,
        id: entity.id,
        kind: 'individual',
        entityType: 'individuals',
        label: entityLabel(entity),
        depth: typeMeta.depth + 1,
        branch: typeMeta.branch,
        typeKey: `classes:${typeId}`,
      });
    });

    const links = [];
    picked.forEach((entity) => {
      (entity.parents || []).forEach((parent) => {
        if (pickedIds.has(parent)) {
          links.push({ sourceKey: `classes:${entity.id}`, targetKey: `classes:${parent}`, kind: 'subclass', label: '' });
        }
      });
    });

    currentEntities('object_properties').forEach((property) => {
      const domains = (property.domain || []).filter((item) => pickedIds.has(item));
      const ranges = (property.range || []).filter((item) => pickedIds.has(item));
      domains.forEach((domain) => {
        ranges.forEach((range) => {
          links.push({
            sourceKey: `classes:${domain}`,
            targetKey: `classes:${range}`,
            kind: 'object',
            propertyId: property.id,
            label: entityLabel(property),
          });
        });
      });
    });

    pickedIndividuals.forEach((entity) => {
      (entity.types || []).forEach((type) => {
        if (pickedIds.has(type)) {
          links.push({ sourceKey: `individuals:${entity.id}`, targetKey: `classes:${type}`, kind: 'type', label: '' });
        }
      });
    });

    return {
      nodes,
      links,
      truncated,
      classTotal: classes.length,
      radial: nodes.length > GRAPH_RADIAL_THRESHOLD,
    };
  }

  function graphSummaryText(data) {
    if (!state.current) return '尚未选择本体库';
    const classCount = data.nodes.filter((node) => node.kind === 'class').length;
    const individualCount = data.nodes.filter((node) => node.kind === 'individual').length;
    const detail = data.truncated ? `（按层级展示 ${classCount} / ${data.classTotal} 个）` : '';
    return `${classCount} 个概念类 · ${individualCount} 个个体 · ${data.links.length} 条语义连接${detail}`;
  }

  function graphSearchMatches(query) {
    const needle = String(query || '').trim().toLowerCase();
    if (!needle) return [];
    const tokens = needle.split(/\s+/).filter(Boolean);
    const candidates = [
      ...currentEntities('classes').map((entity) => ({ type: 'classes', kind: '概念类', entity })),
      ...currentEntities('individuals').map((entity) => ({ type: 'individuals', kind: '个体', entity })),
    ];
    const matches = [];
    candidates.forEach(({ type, kind, entity }) => {
      const label = entityLabel(entity);
      const lowerLabel = label.toLowerCase();
      const lowerId = String(entity.id).toLowerCase();
      const aliasProperties = new Set(['skos:altLabel', 'skos:prefLabel', 'rdfs:label']);
      const aliases = (entity.annotations || [])
        .filter((item) => aliasProperties.has(item.property))
        .map((item) => String(item.value || '').toLowerCase())
        .join(' ');
      const haystack = `${lowerLabel} ${lowerId} ${aliases}`;
      if (!tokens.every((token) => haystack.includes(token))) return;
      let score = 5;
      if (lowerLabel === needle) score = 0;
      else if (lowerLabel.startsWith(needle)) score = 1;
      else if (lowerLabel.includes(needle)) score = 2;
      else if (lowerId.startsWith(needle)) score = 3;
      else if (lowerId.includes(needle)) score = 4;
      matches.push({ type, kind, id: entity.id, label, score });
    });
    matches.sort((a, b) => a.score - b.score
      || a.label.length - b.label.length
      || a.label.localeCompare(b.label, 'zh-Hans-CN'));
    return matches.map(({ score, ...match }) => match);
  }

  function graphSearchKeys() {
    return state.graphSearch.matches.map((match) => `${match.type}:${match.id}`);
  }

  function updateGraphSearch(value, options = {}) {
    const query = String(value == null ? '' : value);
    const matches = graphSearchMatches(query);
    state.graphSearch = {
      query,
      matches,
      index: 0,
      open: !!query.trim() && options.open !== false,
    };
    if (state.graph) state.graph.setMatches(matches.map((match) => `${match.type}:${match.id}`));
    renderGraphSearch();
  }

  function handleGraphSearchKeydown(event) {
    const search = state.graphSearch;
    const shownCount = Math.min((search.matches || []).length, GRAPH_SEARCH_LIMIT);
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!shownCount) return true;
      if (!search.open) {
        search.open = true;
      } else {
        const delta = event.key === 'ArrowDown' ? 1 : -1;
        search.index = (search.index + delta + shownCount) % shownCount;
      }
      renderGraphSearch();
      return true;
    }
    if (event.key === 'Enter') {
      event.preventDefault();
      if (shownCount) chooseGraphSearchResult(Math.min(search.index, shownCount - 1));
      return true;
    }
    if (event.key === 'Escape') {
      if (search.open) {
        event.preventDefault();
        event.stopPropagation();
        search.open = false;
        renderGraphSearch();
      }
      return true;
    }
    if (event.key === 'Tab') {
      search.open = false;
      renderGraphSearch();
    }
    return false;
  }

  function renderGraphSearch() {
    const input = $('#graph-search');
    const results = $('#graph-search-results');
    if (!input || !results) return;
    const query = state.graphSearch.query.trim();
    const open = !!query && !!state.graphSearch.open;
    const matches = state.graphSearch.matches || [];
    if (matches.length) state.graphSearch.index = Math.max(0, Math.min(matches.length - 1, state.graphSearch.index || 0));
    results.hidden = !open;
    input.setAttribute('aria-expanded', String(open));
    if (!open) {
      input.removeAttribute('aria-activedescendant');
      results.innerHTML = '';
      return;
    }
    if (!matches.length) {
      input.removeAttribute('aria-activedescendant');
      results.innerHTML = `<p class="graph-results__empty">没有匹配「${esc(query)}」的节点<em>可按名称、标识或别名搜索概念类与个体</em></p>`;
      return;
    }
    const shown = matches.slice(0, GRAPH_SEARCH_LIMIT);
    const active = Math.min(state.graphSearch.index, shown.length - 1);
    state.graphSearch.index = active;
    input.setAttribute('aria-activedescendant', `graph-result-${active}`);
    results.innerHTML = `<div class="graph-results__list">${shown.map((match, index) => `<button class="graph-result${index === active ? ' is-active' : ''}" type="button" role="option" id="graph-result-${index}" aria-selected="${index === active}" data-graph-result-index="${index}" tabindex="-1">
        <span class="graph-result__glyph graph-result__glyph--${match.type === 'classes' ? 'class' : 'individual'}" aria-hidden="true"></span>
        <span class="graph-result__text"><strong>${highlightText(match.label, query)}</strong><em>${highlightText(match.id, query)}</em></span>
        <span class="graph-result__kind">${esc(match.kind)}</span>
      </button>`).join('')}</div>
      <div class="graph-results__foot"><span>匹配 <b>${matches.length}</b> 个节点${matches.length > shown.length ? ` · 显示前 ${shown.length} 个` : ''}</span><span><kbd>↑</kbd><kbd>↓</kbd> 选择 · <kbd>Enter</kbd> 定位</span></div>`;
  }

  function chooseGraphSearchResult(index) {
    const match = (state.graphSearch.matches || [])[index];
    if (!match) return;
    state.graphSearch.index = index;
    state.graphSearch.open = false;
    renderGraphSearch();
    selectEntity(match.type, match.id, { scroll: true, focusGraph: true });
  }

  function renderGraph() {
    const stage = $('#graph-stage');
    const canvas = $('#onto-graph');
    if (!stage || !canvas) return;
    if (!state.graph) {
      state.graph = new ForceGraph(canvas, stage, {
        onSelect: (node) => selectEntity(node.entityType, node.id, { scroll: true }),
      });
    }
    const data = buildGraphData();
    state.graph.setAllLabels(state.graphAllLabels);
    state.graph.setData(data, { fit: state.graphNeedsFit });
    state.graph.setMatches(graphSearchKeys());
    state.graphNeedsFit = false;
    const empty = $('#graph-empty');
    if (empty) empty.hidden = data.nodes.length > 0;
    const emptyTitle = $('#graph-empty-title');
    const emptyHint = $('#graph-empty-hint');
    if (emptyTitle) emptyTitle.textContent = state.current ? '当前本体库还没有可绘制的概念类' : '还没有挂载本体库';
    if (emptyHint) emptyHint.textContent = state.current ? '点击「新建概念类」开始建模，或导入 OWL / RDF' : '请在左侧新建或导入本体库，然后开始构建本体';
    const summary = $('#graph-summary');
    if (summary) summary.textContent = graphSummaryText(data);
    if (state.selection) {
      state.graph.setSelected(`${state.selection.type}:${state.selection.id}`);
    } else {
      state.graph.setSelected('');
    }
  }

  /* ------------------------------------------------------------------------
     编辑状态与保存
     ------------------------------------------------------------------------ */
  function markDirty(options = {}) {
    state.dirty = true;
    renderSaveState();
    if (options.graph !== false) scheduleGraphRefresh();
  }

  const scheduleGraphRefresh = debounce(() => {
    if (!state.current) return;
    renderTopbar();
    renderTabs();
    renderTree();
    if (state.graph) {
      const data = buildGraphData();
      state.graph.setData(data, { fit: false });
      const summary = $('#graph-summary');
      if (summary) summary.textContent = graphSummaryText(data);
      if (state.selection) state.graph.setSelected(`${state.selection.type}:${state.selection.id}`);
    }
  }, 300);

  function renderSaveState(forced) {
    const node = $('#save-state');
    if (node) {
      const next = forced || (state.saving ? 'saving' : state.dirty ? 'dirty' : 'saved');
      node.dataset.state = next;
      const text = node.querySelector('span');
      if (text) text.textContent = next === 'saving' ? '保存中…' : next === 'dirty' ? '有未保存更改' : next === 'error' ? '保存失败' : '已保存';
    }
    const dirty = !!state.dirty && !state.saving;
    $('#btn-save')?.classList.toggle('is-dirty', dirty);
    $('#btn-save-node')?.classList.toggle('is-dirty', dirty);
  }

  function updateEntityFromInput(target) {
    const entity = selectedEntity();
    if (!entity) return;
    const field = target.dataset.field;
    if (field) {
      if (field === 'functional') entity.functional = target.checked;
      else entity[field] = target.value;
      if (field === 'label') {
        updateEditorTitle();
        markDirty();
      } else {
        markDirty({ graph: false });
      }
      return;
    }
    const annotationIndex = target.dataset.annIndex;
    if (annotationIndex != null) {
      const annotation = entity.annotations[Number(annotationIndex)];
      if (annotation && target.dataset.annField) annotation[target.dataset.annField] = target.value;
      markDirty({ graph: false });
      return;
    }
    const restrictionIndex = target.dataset.resIndex;
    if (restrictionIndex != null) {
      const restriction = entity.restrictions[Number(restrictionIndex)];
      if (restriction && target.dataset.resField) {
        if (target.dataset.resField === 'cardinality') {
          restriction.cardinality = target.value === '' ? null : Number(target.value);
        } else {
          restriction[target.dataset.resField] = target.value;
        }
      }
      markDirty({ graph: false });
      return;
    }
    const assertionIndex = target.dataset.asiIndex;
    if (assertionIndex != null) {
      const assertion = entity.assertions[Number(assertionIndex)];
      if (assertion && target.dataset.asiField) {
        assertion[target.dataset.asiField] = target.value;
        if (target.dataset.asiField === 'property') {
          const property = currentEntities('object_properties').find((item) => item.id === assertion.property);
          assertion.value_type = property ? 'iri' : 'literal';
          renderEditor();
        }
      }
      markDirty({ graph: false });
    }
  }

  function updateEditorTitle() {
    const entity = selectedEntity();
    if (!entity) return;
    const title = $('#editor-title');
    if (!title) return;
    const info = TYPES[state.selection.type];
    title.innerHTML = `${esc(entity.label || entity.id)} <span class="onto-entity-badge onto-entity-badge--${esc(state.selection.type)}">${esc(info ? info.en : '')}</span>`;
  }

  function updateAxiomFromInput(target) {
    if (!state.current) return;
    const index = Number(target.dataset.axiomIndex);
    const axiom = (state.current.axioms || [])[index];
    const field = target.dataset.axiomField;
    if (!axiom || !field) return;
    axiom[field] = target.value;
    if (field === 'type') {
      if (axiom.type === 'Custom') {
        axiom.predicate = axiom.predicate || 'rdfs:seeAlso';
      } else {
        axiom.predicate = '';
      }
      const scroll = $('#entity-editor')?.scrollTop || 0;
      markDirty({ graph: false });
      renderEditor();
      const body = $('#entity-editor');
      if (body) body.scrollTop = scroll;
      return;
    }
    const preview = $(`[data-axiom-preview="${index}"]`);
    if (preview) preview.textContent = axiomStatementText(axiom);
    markDirty({ graph: false });
  }

  async function saveOntology(options = {}) {
    if (!state.current || !state.currentId || state.saving) return false;
    const targetId = state.currentId;
    state.saving = true;
    renderSaveState('saving');
    try {
      const result = await api(`${API}/${encodeURIComponent(targetId)}`, {
        method: 'PUT',
        body: JSON.stringify({ ontology: state.current }),
      });
      if (state.currentId !== targetId) return false;
      state.current = result.ontology;
      state.stats = result.stats;
      state.axioms = result.axioms;
      state.warnings = result.warnings;
      state.updatedAt = result.updated_at;
      state.dirty = false;
      await refreshList(false);
      renderAll();
      if (!options.silent) toast('本体库已保存', 'success');
      return true;
    } catch (error) {
      renderSaveState('error');
      toast(error.message, 'error', 6000);
      return false;
    } finally {
      state.saving = false;
      renderSaveState();
    }
  }

  async function ensureSaved() {
    if (!state.dirty) return true;
    return saveOntology({ silent: true });
  }

  function cleanReferences(type, id) {
    const model = state.current;
    const removeFrom = (list) => {
      if (!Array.isArray(list)) return list;
      return list.filter((item) => item !== id);
    };
    model.classes.forEach((entity) => {
      entity.parents = removeFrom(entity.parents);
      entity.equivalents = removeFrom(entity.equivalents);
      entity.disjoints = removeFrom(entity.disjoints);
      entity.restrictions = (entity.restrictions || []).filter((item) => item.on_property !== id && item.filler !== id);
    });
    model.object_properties.forEach((entity) => {
      entity.parents = removeFrom(entity.parents);
      entity.domain = removeFrom(entity.domain);
      entity.range = removeFrom(entity.range);
      if (entity.inverse === id) entity.inverse = '';
      entity.annotations = entity.annotations || [];
    });
    model.data_properties.forEach((entity) => {
      entity.parents = removeFrom(entity.parents);
      entity.domain = removeFrom(entity.domain);
    });
    model.individuals.forEach((entity) => {
      entity.types = removeFrom(entity.types);
      entity.assertions = (entity.assertions || []).filter((item) => item.property !== id && !(item.value === id && item.value_type === 'iri'));
    });
    model.axioms = (model.axioms || []).filter((item) => item.subject !== id && item.object !== id);
    void type;
  }

  async function deleteSelectedEntity() {
    const entity = selectedEntity();
    if (!entity) return;
    const ok = await askConfirm({
      title: `删除${TYPES[state.selection.type].label}`,
      message: `确定删除 <strong>${esc(entity.label || entity.id)}</strong>（${esc(entity.id)}）吗？引用它的父子关系、限制与断言会一并清理。`,
      confirmLabel: '删除',
      danger: true,
    });
    if (!ok) return;
    const type = state.selection.type;
    state.current[type] = state.current[type].filter((item) => item.id !== entity.id);
    cleanReferences(type, entity.id);
    state.forcedVisible.delete(entity.id);
    state.selection = null;
    state.dirty = true;
    renderAll();
    const saved = await saveOntology({ silent: true });
    if (saved) toast(`${TYPES[type].label}已删除`, 'success');
  }

  /* ------------------------------------------------------------------------
     新建实体 / 新建本体库 / 本体库设置
     ------------------------------------------------------------------------ */
  function blankEntity(type, id, label) {
    if (type === 'classes') {
      const parent = state.selection && state.selection.type === 'classes' ? [state.selection.id] : [];
      return { id, label, comment: '', parents: parent, equivalents: [], disjoints: [], restrictions: [], annotations: [] };
    }
    if (type === 'object_properties') {
      return { id, label, comment: '', parents: [], domain: [], range: [], inverse: '', characteristics: [], annotations: [] };
    }
    if (type === 'data_properties') {
      return { id, label, comment: '', parents: [], domain: [], range: 'xsd:string', functional: false, annotations: [] };
    }
    return { id, label, comment: '', types: [], assertions: [], annotations: [] };
  }

  function openNewEntityModal(typeOverride) {
    if (!state.current) return;
    const type = TYPES[typeOverride] ? typeOverride : state.activeType;
    state.activeType = type;
    renderTabs();
    renderTree();
    const info = TYPES[type];
    const selectedClassId = state.selection && state.selection.type === 'classes' ? state.selection.id : '';
    const classes = sortEntities(currentEntities('classes'));
    const classOptions = (selected, placeholder) => `<option value="">${esc(placeholder)}</option>${classes.map((item) => `<option value="${esc(item.id)}"${item.id === selected ? ' selected' : ''}>${esc(entityLabel(item))} · ${esc(item.id)}</option>`).join('')}`;
    let extraFields = '';
    if (type === 'object_properties') {
      extraFields = `<div class="onto-field onto-field--wide new-entity-flow"><em class="onto-field__hint">对象关系（Object Property）连接两个概念类：定义域是起点，值域是终点，可在右侧继续配置逆关系、父属性与传递 / 对称等特征。</em></div>
        ${fieldHTML('定义域 · Domain（起点）', `<select id="new-entity-domain">${classOptions(selectedClassId, '暂不指定')}</select>`, { hint: 'rdfs:domain：拥有该关系的概念类' })}
        ${fieldHTML('值域 · Range（终点）', `<select id="new-entity-range">${classOptions('', classes.length ? '暂不指定，稍后在右侧设置' : '请先创建概念类')}</select>`, { hint: 'rdfs:range：关系指向的概念类' })}`;
    } else if (type === 'data_properties') {
      const ranges = [...DATATYPES];
      extraFields = `<div class="onto-field onto-field--wide new-entity-flow"><em class="onto-field__hint">数据属性（Datatype Property）把概念类连接到字面量字段，例如「年龄 → xsd:integer」「姓名 → xsd:string」。</em></div>
        ${fieldHTML('定义域 · Domain', `<select id="new-entity-domain">${classOptions(selectedClassId, '暂不指定')}</select>`, { hint: 'rdfs:domain：该字段所属的概念类' })}
        ${fieldHTML('值域 · Range（数据类型）', `<select id="new-entity-range">${ranges.map((item) => `<option value="${esc(item)}"${item === 'xsd:string' ? ' selected' : ''}>${esc(item)}</option>`).join('')}</select>`, { hint: 'rdfs:range：字面量数据类型' })}
        <label class="onto-check onto-field--wide"><input type="checkbox" id="new-entity-functional"> 函数式 Functional（每个个体最多一个值）</label>`;
    } else if (type === 'individuals') {
      extraFields = `<div class="onto-field onto-field--wide new-entity-flow"><em class="onto-field__hint">命名个体（Named Individual）是概念类的具体实例，创建后可在右侧添加多个类型与属性断言。</em></div>
        ${fieldHTML('所属概念类 · rdf:type', `<select id="new-entity-types">${classOptions(selectedClassId, '暂不指定')}</select>`, { hint: '可先选一个主要类型，创建后在右侧继续添加' })}`;
    }
    const parentHint = type === 'classes' && state.selection && state.selection.type === 'classes'
      ? `当前将挂到已选父类 ${esc(state.selection.id)} 下`
      : '';
    openModal({
      eyebrow: `NEW ${info.en}`,
      title: `新建${info.label}`,
      body: `<div class="onto-form-grid">
        ${fieldHTML('标识（IRI 片段）', `<input id="new-entity-id" placeholder="${type === 'classes' ? '例如 ChronicDisease' : '例如 hasChronicDisease'}" autocomplete="off">`, { hint: '字母、下划线或中文开头，可包含数字、下划线、点与连字符' })}
        ${fieldHTML('中文标签', `<input id="new-entity-label" placeholder="${type === 'classes' ? '例如 慢病' : '例如 所患慢病'}" autocomplete="off">`, { hint: 'rdfs:label' })}
        ${fieldHTML('注释', `<textarea id="new-entity-comment" rows="2" placeholder="可选：一句自然语言定义"></textarea>`, { wide: true })}
        ${extraFields}
        ${parentHint ? `<div class="onto-field onto-field--wide"><em class="onto-field__hint">${parentHint}；创建后可在右侧继续编辑 SubClass Of、注释与限制。</em></div>` : ''}
      </div>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn--primary" type="button" data-modal-primary data-action="modal-create-entity">创建${esc(info.label)}</button>`,
    });
  }

  function createEntityFromModal() {
    const type = state.activeType;
    const id = ($('#new-entity-id')?.value || '').trim();
    const label = ($('#new-entity-label')?.value || '').trim();
    const comment = ($('#new-entity-comment')?.value || '').trim();
    if (!/^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff.\-]*$/.test(id) || id.endsWith('.')) {
      toast('标识格式不合法：需以字母、下划线或中文开头，且不能以点结尾', 'warn');
      return;
    }
    if (allEntities().some((item) => item.entity.id === id)) {
      toast(`标识 ${id} 已存在`, 'warn');
      return;
    }
    const entity = blankEntity(type, id, label || id);
    entity.comment = comment;
    if (type === 'object_properties') {
      const domain = $('#new-entity-domain')?.value || '';
      const range = $('#new-entity-range')?.value || '';
      entity.domain = domain ? [domain] : [];
      entity.range = range ? [range] : [];
    } else if (type === 'data_properties') {
      const domain = $('#new-entity-domain')?.value || '';
      entity.domain = domain ? [domain] : [];
      entity.range = $('#new-entity-range')?.value || 'xsd:string';
      entity.functional = !!$('#new-entity-functional')?.checked;
    } else if (type === 'individuals') {
      const owner = $('#new-entity-types')?.value || '';
      entity.types = owner ? [owner] : [];
    }
    state.current[type].push(entity);
    state.dirty = true;
    closeModal();
    state.activeType = type;
    if (type === 'classes') state.forcedVisible.add(id);
    selectEntity(type, id, { scroll: true });
    renderGraph();
    renderTopbar();
    renderSaveState();
    toast(`已创建${TYPES[type].label}「${label || id}」，已选中并实时更新网络图；点击保存写入本体库`, 'success', 4600);
  }

  function openNewOntologyModal() {
    const baseName = state.current && state.current.meta ? state.current.meta.name : '';
    openModal({
      eyebrow: 'NEW ONTOLOGY LIBRARY',
      title: '新建本体库',
      body: `<div class="onto-form-grid">
        ${fieldHTML('本体库名称', '<input id="new-onto-name" value="新建本体库" autocomplete="off">')}
        ${fieldHTML('前缀', '<input id="new-onto-prefix" value="onto" autocomplete="off">', { hint: '用于生成命名空间与标识' })}
        ${fieldHTML('命名空间 IRI', '<input id="new-onto-iri" value="https://ontology.kingsware.cn/onto" autocomplete="off">', { wide: true })}
        ${fieldHTML('描述', '<textarea id="new-onto-description" rows="2" placeholder="可选：本体库的用途与范围"></textarea>', { wide: true })}
        <div class="onto-field onto-field--wide"><span>初始内容</span>
          <div class="onto-radio-cards">
            <label class="onto-radio-card"><input type="radio" name="new-onto-template" value="blank" checked><span><strong>空白本体库</strong><em>从零开始建模</em></span></label>
            <label class="onto-radio-card"><input type="radio" name="new-onto-template" value="copy"><span><strong>复制当前本体库</strong><em>${esc(baseName || '当前本体库')} 的全部实体</em></span></label>
          </div>
        </div>
      </div>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn--primary" type="button" data-modal-primary data-action="modal-create-ontology">创建本体库</button>`,
    });
  }

  async function createOntologyFromModal() {
    const name = ($('#new-onto-name')?.value || '').trim();
    const prefix = ($('#new-onto-prefix')?.value || '').trim();
    const iri = ($('#new-onto-iri')?.value || '').trim();
    const description = ($('#new-onto-description')?.value || '').trim();
    const template = document.querySelector('input[name="new-onto-template"]:checked')?.value || 'blank';
    if (!name) {
      toast('请填写本体库名称', 'warn');
      return;
    }
    const button = $('[data-action="modal-create-ontology"]');
    if (button) button.disabled = true;
    try {
      const result = await api(`${API}/create`, {
        method: 'POST',
        body: JSON.stringify({
          name,
          prefix,
          iri,
          description,
          template,
          source_id: template === 'copy' ? state.currentId : '',
        }),
      });
      closeModal();
      state.dirty = false;
      await refreshList();
      await loadOntology(result.id);
      toast(`本体库「${name}」已创建`, 'success');
    } catch (error) {
      toast(error.message, 'error', 6000);
    } finally {
      if (button) button.disabled = false;
    }
  }

  function openLibrarySettingsModal() {
    if (!state.current) return;
    const meta = state.current.meta || {};
    openModal({
      eyebrow: 'ONTOLOGY LIBRARY SETTINGS',
      title: '本体库设置',
      body: `<div class="onto-form-grid">
        ${fieldHTML('本体库名称', `<input id="lib-meta-name" value="${esc(meta.name || '')}" autocomplete="off">`)}
        ${fieldHTML('前缀', `<input id="lib-meta-prefix" value="${esc(meta.prefix || '')}" autocomplete="off">`)}
        ${fieldHTML('命名空间 IRI', `<input id="lib-meta-iri" value="${esc(meta.iri || '')}" autocomplete="off">`, { wide: true, hint: 'Protégé 的 Ontology IRI；修改后仅影响后续导出中的命名空间' })}
        ${fieldHTML('版本', `<input id="lib-meta-version" value="${esc(meta.version || '')}" autocomplete="off">`)}
        ${fieldHTML('描述', `<textarea id="lib-meta-description" rows="3">${esc(meta.description || '')}</textarea>`, { wide: true })}
      </div>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn--primary" type="button" data-modal-primary data-action="modal-save-library">保存设置</button>`,
    });
  }

  async function saveLibrarySettingsFromModal() {
    if (!state.current) return;
    const name = ($('#lib-meta-name')?.value || '').trim();
    const prefix = ($('#lib-meta-prefix')?.value || '').trim();
    const iri = ($('#lib-meta-iri')?.value || '').trim();
    const version = ($('#lib-meta-version')?.value || '').trim();
    const description = ($('#lib-meta-description')?.value || '').trim();
    if (!name) {
      toast('请填写本体库名称', 'warn');
      return;
    }
    state.current.meta = { ...(state.current.meta || {}), name, prefix, iri, version, description };
    state.dirty = true;
    closeModal();
    renderTopbar();
    renderSaveState();
    await saveOntology();
  }

  async function resetCurrentOntology() {
    if (!state.builtin) return;
    const ok = await askConfirm({
      title: '重置内置本体库',
      message: '将把当前内置本体库恢复为初始的社会世界模型，所有本地修改（包括智能体写入的内容）都会丢失。确定继续吗？',
      confirmLabel: '重置',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`${API}/${encodeURIComponent(state.currentId)}/reset`, { method: 'POST' });
      await loadOntology(state.currentId);
      await refreshList(false);
      toast('内置本体库已重置', 'success');
    } catch (error) {
      toast(error.message, 'error', 6000);
    }
  }

  function clearWorkspace() {
    state.currentId = null;
    state.current = null;
    state.selection = null;
    state.stats = {};
    state.axioms = [];
    state.warnings = [];
    state.updatedAt = '';
    state.builtin = false;
    state.dirty = false;
    state.activeType = 'classes';
    state.inspectorTab = 'entity';
    state.showAllAxioms = false;
    state.search = '';
    state.collapsed = new Set();
    state.forcedVisible = new Set();
    state.graphNeedsFit = true;
    state.graphSearch = { query: '', matches: [], index: 0, open: false };
    const entitySearch = $('#entity-search');
    if (entitySearch) entitySearch.value = '';
    const graphSearch = $('#graph-search');
    if (graphSearch) graphSearch.value = '';
    renderAll();
  }

  async function deleteOntologyById(targetId) {
    const item = state.list.find((entry) => entry.id === targetId);
    const isCurrent = targetId === state.currentId;
    if (!targetId || (!item && !isCurrent)) return;
    const name = (isCurrent && state.current?.meta?.name) || item?.name || targetId;
    const builtin = isCurrent ? state.builtin : !!item?.builtin;
    const ok = await askConfirm({
      title: '删除本体库',
      message: `确定删除本体库 <strong>${esc(name)}</strong> 吗？其中的全部概念类、关系、数据属性、个体与公理将一并删除，该操作不可撤销。${builtin ? '<br><span class="onto-confirm-note">这是内置示例本体库；删除后不会再自动恢复。</span>' : ''}`,
      confirmLabel: '删除本体库',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`${API}/${encodeURIComponent(targetId)}`, { method: 'DELETE' });
      if (isCurrent) {
        state.currentId = null;
        state.dirty = false;
        await refreshList();
        const next = state.list[0];
        if (next) await loadOntology(next.id);
        else clearWorkspace();
      } else {
        await refreshList();
      }
      toast(`本体库「${name}」已删除`, 'success');
    } catch (error) {
      toast(error.message, 'error', 6000);
    }
  }

  async function deleteCurrentOntology() {
    if (!state.currentId || !state.current) return;
    closeMenus();
    await deleteOntologyById(state.currentId);
  }

  /* ------------------------------------------------------------------------
     导入 / 导出 / 源码预览
     ------------------------------------------------------------------------ */
  function openImportModal() {
    openModal({
      eyebrow: 'IMPORT OWL / RDF',
      title: '导入 OWL / RDF',
      wide: true,
      body: `<div class="onto-form-grid">
        <div class="onto-field onto-field--wide"><span>选择文件</span>
          <label class="onto-file-drop" id="import-drop">
            <input type="file" id="import-file" accept=".owl,.rdf,.xml,.owx,.ttl,.json,text/turtle,application/rdf+xml,application/owl+xml,application/json">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M4 20h16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
            <strong>点击选择或拖拽文件到此处</strong>
            <em>支持 Protégé OWL/XML、RDF/XML (.owl/.rdf)、Turtle (.ttl) 与 SWM JSON</em>
            <em id="import-filename">尚未选择文件</em>
          </label>
        </div>
        <div class="onto-field">
          <span>格式</span>
          <select id="import-format">
            <option value="auto">自动识别</option>
            <option value="owlxml">OWL/XML（Protégé）</option>
            <option value="rdfxml">RDF/XML</option>
            <option value="turtle">Turtle</option>
            <option value="json">SWM JSON</option>
          </select>
        </div>
        <div class="onto-field">
          <span>导入目标</span>
          <select id="import-target">
            <option value="new">创建为新本体库</option>
            <option value="overwrite">覆盖当前本体库（${esc(state.current?.meta.name || '')}）</option>
          </select>
        </div>
        <div class="onto-field onto-field--wide">
          <span>或直接粘贴 RDF / OWL 文本</span>
          <textarea id="import-content" rows="8" placeholder="&lt;?xml version=&quot;1.0&quot;?&gt; ... 或 @prefix ..."></textarea>
          <em class="onto-field__hint">导入后会映射为工作台的实体模型：概念类、对象属性、数据属性、个体与公理。</em>
        </div>
      </div>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn--primary" type="button" data-modal-primary data-action="modal-import">开始导入</button>`,
    });
    const fileInput = $('#import-file');
    fileInput?.addEventListener('change', () => readImportFile(fileInput.files[0]));
    const drop = $('#import-drop');
    if (drop) {
      ['dragenter', 'dragover'].forEach((name) => drop.addEventListener(name, (event) => {
        event.preventDefault();
        drop.classList.add('is-dragover');
      }));
      ['dragleave', 'drop'].forEach((name) => drop.addEventListener(name, (event) => {
        event.preventDefault();
        drop.classList.remove('is-dragover');
      }));
      drop.addEventListener('drop', (event) => {
        const file = event.dataTransfer.files[0];
        if (file) readImportFile(file);
      });
    }
  }

  function guessImportFormat(text) {
    const head = String(text || '').replace(/^\uFEFF/, '').trimStart();
    if (head.startsWith('{') || head.startsWith('[')) return 'json';
    if (head.startsWith('<')) {
      const probe = head.replace(/^(?:<\?xml[^>]*\?>\s*)?(?:<!--[\s\S]*?-->\s*)*/i, '');
      const root = probe.match(/^<([A-Za-z_][\w.-]*:)?Ontology\b([^>]*)>/);
      if (root) {
        const prefix = (root[1] || '').replace(':', '');
        const attrs = root[2];
        const owlNs = 'http://www.w3.org/2002/07/owl#'.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const attr = prefix ? 'xmlns:' + prefix : 'xmlns';
        if (new RegExp('(?:^|\\s)' + attr + '\\s*=\\s*["\']' + owlNs + '["\']').test(attrs)) return 'owlxml';
      }
      return 'rdfxml';
    }
    if (/^\s*(?:@prefix|@base|prefix\b|base\b)/im.test(head) || /@prefix/i.test(head.slice(0, 4096))) return 'turtle';
    return 'auto';
  }

  function readImportFile(file) {
    if (!file) return;
    const name = $('#import-filename');
    if (name) name.textContent = `${file.name} · ${(file.size / 1024).toFixed(1)} KB`;
    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result || '');
      const content = $('#import-content');
      if (content) content.value = text;
      const format = $('#import-format');
      if (format) format.value = guessImportFormat(text);
    };
    reader.onerror = () => toast(`读取文件失败：${file.name}`, 'error', 5000);
    reader.readAsText(file, 'utf-8');
  }

  async function importFromModal() {
    const content = ($('#import-content')?.value || '').trim();
    const format = $('#import-format')?.value || 'auto';
    const target = $('#import-target')?.value || 'new';
    if (!content) {
      toast('请选择文件或粘贴 OWL 文本', 'warn');
      return;
    }
    const filenameLabel = $('#import-filename')?.textContent || '';
    const filename = filenameLabel.includes(' · ') ? filenameLabel.split(' · ')[0] : '';
    const button = $('[data-action="modal-import"]');
    if (button) {
      button.disabled = true;
      button.textContent = '解析中…';
    }
    try {
      const result = await api(`${API}/import`, {
        method: 'POST',
        body: JSON.stringify({
          content,
          filename,
          format,
          ontology_id: target === 'overwrite' ? state.currentId : null,
        }),
      });
      closeModal();
      state.dirty = false;
      await refreshList();
      await loadOntology(result.id);
      const warningCount = (result.warnings || []).length;
      toast(`导入完成：${result.stats.classes} 个概念类、${result.stats.object_properties} 个对象属性${warningCount ? `，${warningCount} 条提示` : ''}`, warningCount ? 'warn' : 'success', 5200);
    } catch (error) {
      toast(error.message, 'error', 7000);
    } finally {
      if (button) {
        button.disabled = false;
        button.textContent = '开始导入';
      }
    }
  }

  async function exportCurrent(format) {
    if (!state.currentId) return;
    closeMenus();
    const saved = await ensureSaved();
    if (!saved) return;
    const url = `${API}/${encodeURIComponent(state.currentId)}/export?format=${encodeURIComponent(format)}`;
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.rel = 'noopener';
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    toast(`正在导出 ${format.toUpperCase()} 文件`, 'info', 2200);
  }

  function openPreviewModal() {
    if (!state.currentId) return;
    const exportUrl = `${API}/${encodeURIComponent(state.currentId)}/export?format=rdfxml`;
    openModal({
      eyebrow: 'OWL SOURCE',
      title: 'OWL 源码预览',
      wide: true,
      body: `<div class="onto-preview-toolbar">
        <select id="preview-format">
          <option value="rdfxml">RDF/XML (.owl)</option>
          <option value="turtle">Turtle (.ttl)</option>
          <option value="json">JSON</option>
        </select>
        <a class="onto-preview-link" href="${exportUrl}" target="_blank" rel="noopener">打开当前 OWL 文件 ↗</a>
        <span class="onto-preview-hint">预览的是最近保存的版本，编辑中的修改会先自动保存</span>
      </div>
      <pre class="onto-code onto-code--tall" id="preview-code">正在生成…</pre>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>关闭</button>
        <button class="btn btn--ghost" type="button" data-action="copy-preview">复制</button>
        <button class="btn btn--primary" type="button" data-action="download-preview">下载</button>`,
    });
    const formatSelect = $('#preview-format');
    formatSelect?.addEventListener('change', () => loadPreview(formatSelect.value));
    loadPreview('rdfxml');
  }

  async function loadPreview(format) {
    const code = $('#preview-code');
    if (!code) return;
    code.textContent = '正在生成…';
    try {
      const saved = await ensureSaved();
      if (!saved) throw new Error('保存失败，无法生成源码预览');
      const response = await fetch(`${API}/${encodeURIComponent(state.currentId)}/export?format=${encodeURIComponent(format)}`);
      if (!response.ok) throw new Error(`生成失败（${response.status}）`);
      code.textContent = await response.text();
    } catch (error) {
      code.textContent = `生成失败：${error.message}`;
    }
  }

  async function copyPreview() {
    const code = $('#preview-code');
    if (!code) return;
    try {
      await navigator.clipboard.writeText(code.textContent);
      toast('OWL 源码已复制', 'success');
    } catch (error) {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      toast('已选中源码，请使用 Ctrl+C 复制', 'warn');
    }
  }

  /* ------------------------------------------------------------------------
     模态框与下拉菜单
     ------------------------------------------------------------------------ */
  function openModal({ eyebrow = 'ONTOLOGY', title, body, footer = '', wide = false, narrow = false }) {
    const modal = $('#onto-modal');
    if (!modal) return;
    $('#modal-eyebrow').textContent = eyebrow;
    $('#modal-title').textContent = title;
    $('#modal-body').innerHTML = body;
    $('#modal-footer').innerHTML = footer;
    const panel = $('.onto-modal__panel', modal);
    panel.classList.toggle('onto-modal__panel--wide', !!wide);
    panel.classList.toggle('onto-modal__panel--narrow', !!narrow);
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    const candidates = $$('input:not([type="radio"]):not([type="file"]):not([type="hidden"]), textarea, select, button[data-modal-primary]', modal);
    const focusTarget = candidates.find((el) => el.offsetParent !== null && !el.disabled);
    if (focusTarget) focusTarget.focus({ preventScroll: true });
  }

  function closeModal(result = false) {
    const modal = $('#onto-modal');
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.style.overflow = '';
    if (state.modalResolve) {
      state.modalResolve(result);
      state.modalResolve = null;
    }
  }

  function askConfirm({ title, message, confirmLabel = '确认', danger = false }) {
    return new Promise((resolve) => {
      state.modalResolve = resolve;
      openModal({
        eyebrow: danger ? 'CONFIRM · DANGER' : 'CONFIRM',
        title,
        body: `<p class="onto-confirm-text">${message}</p>`,
        footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
          <button class="btn ${danger ? 'btn--danger' : 'btn--primary'}" type="button" data-modal-primary data-action="confirm-ok">${esc(confirmLabel)}</button>`,
        narrow: true,
      });
    });
  }

  function confirmModal() {
    closeModal(true);
  }

  function closeMenus() {
    const exportMenu = $('#export-menu');
    if (exportMenu) exportMenu.hidden = true;
    const moreMenu = $('#more-menu');
    if (moreMenu) moreMenu.hidden = true;
    $('[data-action="toggle-export"]')?.setAttribute('aria-expanded', 'false');
    $('[data-action="toggle-more"]')?.setAttribute('aria-expanded', 'false');
  }

  function toggleExportMenu() {
    const menu = $('#export-menu');
    const button = $('[data-action="toggle-export"]');
    if (!menu) return;
    const next = menu.hidden;
    closeMenus();
    menu.hidden = !next;
    button?.setAttribute('aria-expanded', String(next));
  }

  function toggleMoreMenu() {
    const menu = $('#more-menu');
    const button = $('[data-action="toggle-more"]');
    if (!menu) return;
    const next = menu.hidden;
    closeMenus();
    menu.hidden = !next;
    button?.setAttribute('aria-expanded', String(next));
  }

  /* ------------------------------------------------------------------------
     事件绑定
     ------------------------------------------------------------------------ */
  function toggleFullscreen() {
    const section = $('#graph-section');
    if (!section) return;
    if (document.fullscreenElement || section.classList.contains('is-fullscreen')) {
      section.classList.remove('is-fullscreen');
      syncFullscreenButton();
      if (document.fullscreenElement) document.exitFullscreen?.();
      window.setTimeout(() => { state.graph?.resize(); state.graph?.fit(); }, 80);
      return;
    }
    section.classList.add('is-fullscreen');
    syncFullscreenButton();
    if (section.requestFullscreen) {
      section.requestFullscreen().catch(() => { /* 退化为页面内全屏样式 */ });
    }
    window.setTimeout(() => { state.graph?.resize(); state.graph?.fit(); }, 80);
  }

  function syncFullscreenButton() {
    const section = $('#graph-section');
    const button = $('[data-graph-action="fullscreen"]');
    if (!section || !button) return;
    const active = section.classList.contains('is-fullscreen');
    const label = active ? '退出全屏' : '全屏查看';
    button.title = label;
    button.setAttribute('aria-label', label);
    button.setAttribute('aria-pressed', String(active));
  }

  function addPickerValue(field, value) {
    if (!value) return;
    const entity = selectedEntity();
    if (!entity) return;
    entity[field] = entity[field] || [];
    if (!entity[field].includes(value)) entity[field].push(value);
    renderEditor();
    markDirty();
  }

  function addAxiom() {
    if (!state.current) return;
    const classes = sortEntities(currentEntities('classes'));
    if (!classes.length) {
      toast('请先新建至少一个概念类，再新增公理', 'warn', 4200);
      return;
    }
    const selected = state.selection && state.selection.type === 'classes'
      ? classes.find((item) => item.id === state.selection.id)
      : null;
    const subject = selected ? selected.id : classes[0].id;
    const other = classes.find((item) => item.id !== subject);
    const axiom = {
      id: uid('axiom'),
      type: other ? 'DisjointClasses' : 'SubClassOf',
      subject,
      object: other ? other.id : subject,
      predicate: '',
      note: '',
    };
    state.current.axioms = Array.isArray(state.current.axioms) ? state.current.axioms : [];
    state.current.axioms.push(axiom);
    state.inspectorTab = 'axioms';
    state.showAllAxioms = false;
    markDirty({ graph: false });
    renderTopbar();
    renderEditor();
    const cards = $$('.axiom-card', $('#entity-editor'));
    const last = cards[cards.length - 1];
    if (last) last.scrollIntoView({ block: 'nearest' });
    toast('已添加一条公理，请确认类型、主语、宾语或补充自定义谓词后保存', 'success', 4200);
  }

  function editAxiomSource(sourceId) {
    const found = allEntities().find((item) => item.entity.id === sourceId);
    if (!found) {
      toast(`未找到公理来源实体：${sourceId}`, 'warn');
      return;
    }
    selectEntity(found.type, sourceId, { scroll: true, focusGraph: true });
    toast('已定位到公理来源实体，请在对应字段中修改后保存', 'info', 3000);
  }

  async function handleAction(action, element, event) {
    switch (action) {
      case 'save':
        await saveOntology();
        break;
      case 'delete-entity':
        await deleteSelectedEntity();
        break;
      case 'new-entity':
        openNewEntityModal();
        break;
      case 'new-class':
        openNewEntityModal('classes');
        break;
      case 'new-object-property':
        openNewEntityModal('object_properties');
        break;
      case 'new-data-property':
        openNewEntityModal('data_properties');
        break;
      case 'new-individual':
        openNewEntityModal('individuals');
        break;
      case 'open-axioms':
        state.inspectorTab = 'axioms';
        renderEditor();
        $('#entity-editor')?.scrollTo({ top: 0 });
        break;
      case 'add-axiom':
        addAxiom();
        break;
      case 'remove-axiom': {
        if (!state.current || !Array.isArray(state.current.axioms)) break;
        const index = Number(element.dataset.index);
        if (!Number.isInteger(index) || !state.current.axioms[index]) break;
        state.current.axioms.splice(index, 1);
        markDirty({ graph: false });
        renderTopbar();
        renderEditor();
        toast('已移除公理，保存后生效', 'info', 2400);
        break;
      }
      case 'toggle-all-axioms':
        state.showAllAxioms = !state.showAllAxioms;
        renderEditor();
        break;
      case 'edit-axiom-source':
        editAxiomSource(element.dataset.sourceId);
        break;
      case 'new-ontology':
        openNewOntologyModal();
        break;
      case 'refresh-list':
        await refreshList(true);
        toast('本体库列表已刷新', 'info', 1800);
        break;
      case 'edit-library':
        closeMenus();
        openLibrarySettingsModal();
        break;
      case 'import':
        openImportModal();
        break;
      case 'preview':
        closeMenus();
        openPreviewModal();
        break;
      case 'toggle-export':
        toggleExportMenu();
        break;
      case 'toggle-more':
        toggleMoreMenu();
        break;
      case 'add-restriction': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.restrictions = entity.restrictions || [];
        entity.restrictions.push({ on_property: '', kind: 'some', filler: '', cardinality: null });
        renderEditor();
        markDirty({ graph: false });
        break;
      }
      case 'remove-restriction': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.restrictions.splice(Number(element.dataset.index), 1);
        renderEditor();
        markDirty({ graph: false });
        break;
      }
      case 'add-annotation': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.annotations = entity.annotations || [];
        entity.annotations.push({ property: 'rdfs:seeAlso', value: '', lang: '' });
        renderEditor();
        markDirty({ graph: false });
        break;
      }
      case 'remove-annotation': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.annotations.splice(Number(element.dataset.index), 1);
        renderEditor();
        markDirty({ graph: false });
        break;
      }
      case 'add-assertion': {
        const entity = selectedEntity();
        if (!entity) break;
        const property = currentEntities('data_properties')[0] || currentEntities('object_properties')[0];
        entity.assertions = entity.assertions || [];
        entity.assertions.push({
          property: property ? property.id : '',
          value: '',
          value_type: property && currentEntities('object_properties').includes(property) ? 'iri' : 'literal',
          datatype: '',
          lang: '',
        });
        renderEditor();
        markDirty({ graph: false });
        break;
      }
      case 'remove-assertion': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.assertions.splice(Number(element.dataset.index), 1);
        renderEditor();
        markDirty({ graph: false });
        break;
      }
      case 'remove-picker': {
        const entity = selectedEntity();
        if (!entity) break;
        const field = element.dataset.field;
        entity[field] = (entity[field] || []).filter((item) => item !== element.dataset.value);
        renderEditor();
        markDirty();
        break;
      }
      case 'reset-ontology':
        closeMenus();
        await resetCurrentOntology();
        break;
      case 'delete-ontology':
        closeMenus();
        await deleteCurrentOntology();
        break;
      case 'modal-create-entity':
        createEntityFromModal();
        break;
      case 'modal-create-ontology':
        await createOntologyFromModal();
        break;
      case 'modal-save-library':
        await saveLibrarySettingsFromModal();
        break;
      case 'modal-import':
        await importFromModal();
        break;
      case 'confirm-ok':
        confirmModal();
        break;
      case 'copy-preview':
        await copyPreview();
        break;
      case 'download-preview':
        exportCurrent($('#preview-format')?.value || 'rdfxml');
        break;
      default:
        break;
    }
  }

  function handleGraphAction(action) {
    if (!state.graph) return;
    if (action === 'relayout') state.graph.relayout();
    else if (action === 'fit') state.graph.fit();
    else if (action === 'fullscreen') toggleFullscreen();
  }

  function bindEvents() {
    document.addEventListener('click', (event) => {
      const actionEl = event.target.closest('[data-action]');
      if (actionEl) {
        handleAction(actionEl.dataset.action, actionEl, event);
        return;
      }
      const exportEl = event.target.closest('[data-export]');
      if (exportEl) {
        exportCurrent(exportEl.dataset.export);
        return;
      }
      if (event.target.closest('[data-close-modal]')) {
        closeModal(false);
        return;
      }
      const deleteLibrary = event.target.closest('[data-delete-library]');
      if (deleteLibrary) {
        deleteOntologyById(deleteLibrary.dataset.deleteLibrary);
        return;
      }
      const library = event.target.closest('[data-library-id]');
      if (library) {
        switchLibrary(library.dataset.libraryId);
        return;
      }
      const sideTab = event.target.closest('[data-side-tab]');
      if (sideTab) {
        setSideTab(sideTab.dataset.sideTab);
        return;
      }
      const inspectorTab = event.target.closest('[data-inspector-tab]');
      if (inspectorTab) {
        state.inspectorTab = inspectorTab.dataset.inspectorTab === 'axioms' ? 'axioms' : 'entity';
        renderEditor();
        $('#entity-editor')?.scrollTo({ top: 0 });
        return;
      }
      const graphResult = event.target.closest('[data-graph-result-index]');
      if (graphResult) {
        chooseGraphSearchResult(Number(graphResult.dataset.graphResultIndex));
        return;
      }
      const entityType = event.target.closest('[data-entity-type]');
      if (entityType) {
        switchEntityType(entityType.dataset.entityType);
        return;
      }
      const toggleNode = event.target.closest('[data-toggle-node]');
      if (toggleNode) {
        event.stopPropagation();
        const id = toggleNode.dataset.toggleNode;
        if (state.collapsed.has(id)) state.collapsed.delete(id);
        else state.collapsed.add(id);
        renderTree();
        return;
      }
      const treeNode = event.target.closest('[data-select-id]');
      if (treeNode) {
        selectEntity(treeNode.dataset.selectType, treeNode.dataset.selectId);
        return;
      }
      const graphAction = event.target.closest('[data-graph-action]');
      if (graphAction) {
        handleGraphAction(graphAction.dataset.graphAction);
      }
    });

    document.addEventListener('pointerdown', (event) => {
      const target = event.target;
      if (!target.closest('#graph-search-wrap') && state.graphSearch.open) {
        state.graphSearch.open = false;
        renderGraphSearch();
      }
      if (target.closest('#export-wrap') || target.closest('#more-wrap')) return;
      closeMenus();
    });

    document.addEventListener('focusin', (event) => {
      if (event.target.id === 'graph-search' && state.graphSearch.query.trim() && !state.graphSearch.open) {
        state.graphSearch.open = true;
        renderGraphSearch();
      }
    });

    document.addEventListener('fullscreenchange', () => {
      const section = $('#graph-section');
      if (!section) return;
      if (!document.fullscreenElement) section.classList.remove('is-fullscreen');
      syncFullscreenButton();
      window.setTimeout(() => { state.graph?.resize(); state.graph?.fit(); }, 80);
    });

    document.addEventListener('keydown', (event) => {
      if (event.target.id === 'graph-search' && handleGraphSearchKeydown(event)) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        saveOntology();
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        const modal = $('#onto-modal');
        if (modal && !modal.hidden) return;
        event.preventDefault();
        const input = $('#graph-search');
        if (input) {
          input.focus({ preventScroll: true });
          input.select();
        }
        return;
      }
      if (event.key === 'Escape') {
        const modal = $('#onto-modal');
        if (modal && !modal.hidden) {
          closeModal(false);
          return;
        }
        if (state.graphSearch.open) {
          state.graphSearch.open = false;
          renderGraphSearch();
          return;
        }
        closeMenus();
        return;
      }
      if (event.key === '/' && !event.ctrlKey && !event.metaKey) {
        const target = event.target;
        const tag = target.tagName;
        if (!['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) && !target.isContentEditable) {
          event.preventDefault();
          setSideTab('entities', { focusSearch: true });
        }
      }
      if (event.key === 'Enter') {
        const modal = $('#onto-modal');
        if (modal && !modal.hidden) {
          const target = event.target;
          if (target.tagName === 'INPUT' && target.type !== 'radio' && target.type !== 'file' && target.type !== 'checkbox') {
            const primary = modal.querySelector('[data-modal-primary]');
            if (primary) {
              event.preventDefault();
              primary.click();
            }
          }
        }
      }
    });

    document.addEventListener('input', (event) => {
      const target = event.target;
      if (target.id === 'entity-search') {
        state.search = target.value;
        renderTree();
        return;
      }
      if (target.id === 'graph-search') {
        updateGraphSearch(target.value, { open: true });
        return;
      }
      if (target.closest('#entity-editor')) {
        if (target.dataset.axiomIndex != null) {
          if (target.tagName !== 'SELECT') updateAxiomFromInput(target);
          return;
        }
        updateEntityFromInput(target);
      }
    });

    document.addEventListener('change', (event) => {
      const target = event.target;
      if (target.id === 'graph-individuals') {
        state.graphIndividuals = target.checked;
        renderGraph();
        return;
      }
      if (target.id === 'graph-all-labels') {
        state.graphAllLabels = target.checked;
        state.graph?.setAllLabels(target.checked);
        return;
      }
      if (target.dataset.pickerAdd) {
        addPickerValue(target.dataset.pickerAdd, target.value);
        return;
      }
      if (target.dataset.characteristic) {
        const entity = selectedEntity();
        if (!entity) return;
        const key = target.dataset.characteristic;
        entity.characteristics = entity.characteristics || [];
        if (target.checked) {
          if (!entity.characteristics.includes(key)) entity.characteristics.push(key);
        } else {
          entity.characteristics = entity.characteristics.filter((item) => item !== key);
        }
        markDirty({ graph: false });
        return;
      }
      if (target.closest('#entity-editor')) {
        if (target.dataset.axiomIndex != null) {
          updateAxiomFromInput(target);
          return;
        }
        updateEntityFromInput(target);
        if (target.dataset.resField === 'kind' || target.dataset.resField === 'on_property') renderEditor();
        return;
      }
    });

    window.addEventListener('beforeunload', (event) => {
      if (!state.dirty) return;
      event.preventDefault();
      event.returnValue = '';
    });

    $('#entity-tree')?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        const node = event.target.closest('[data-select-id]');
        if (node) {
          event.preventDefault();
          selectEntity(node.dataset.selectType, node.dataset.selectId);
        }
      }
    });
  }

  /* ------------------------------------------------------------------------
     启动
     ------------------------------------------------------------------------ */
  // 供同页的 Skill 审阅台使用的窄桥：只暴露打开修订副本与提示，不暴露可写内部状态。
  window.SwmOntology = Object.freeze({
    async openLibrary(id) {
      if (!id) return false;
      await refreshList();
      const ok = await switchLibrary(id);
      return !!ok && state.currentId === id;
    },
    current() {
      return state.current && state.current.meta
        ? { id: state.currentId, name: state.current.meta.name || '', dirty: !!state.dirty }
        : null;
    },
    toast,
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
