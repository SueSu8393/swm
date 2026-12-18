/* ==========================================================================
   ontology.js — SWM 本体工作台
   实体浏览 / Protégé 式编辑 / 公理推导 / OWL 导入导出 / 力导向语义网络
   ========================================================================== */
(() => {
  'use strict';

  const API = '/api/ontology';
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const TYPES = {
    classes: { label: '概念类', en: 'CLASS', editor: '概念类编辑器' },
    object_properties: { label: '关系', en: 'OBJECT PROPERTY', editor: '关系编辑器' },
    data_properties: { label: '函数', en: 'DATA PROPERTY', editor: '函数编辑器' },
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
    ['SubClassOf', 'SubClassOf 子类'],
    ['EquivalentClasses', 'EquivalentClasses 等价'],
    ['DisjointClasses', 'DisjointClasses 不相交'],
    ['Domain', 'Domain 定义域'],
    ['Range', 'Range 值域'],
    ['SubPropertyOf', 'SubPropertyOf 子属性'],
    ['InverseOf', 'InverseOf 逆属性'],
    ['SameIndividual', 'SameIndividual 同一'],
    ['DifferentIndividuals', 'DifferentIndividuals 相异'],
    ['Custom', 'Custom 自定义谓词'],
  ];

  const state = {
    list: [],
    currentId: null,
    current: null,
    stats: {},
    axioms: [],
    warnings: [],
    updatedAt: '',
    builtin: false,
    activeType: 'classes',
    selection: null,
    search: '',
    collapsed: new Set(),
    inspectorTab: 'axioms',
    axiomFilter: '',
    dirty: false,
    saving: false,
    graphIndividuals: true,
    graphAllLabels: false,
    draftAxiom: false,
    editingAxiomId: '',
    loadToken: 0,
    graphNeedsFit: true,
    modalResolve: null,
    confirmResolve: null,
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  /* ------------------------------------------------------------------------
     工具
     ------------------------------------------------------------------------ */
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[char]));
  }

  function uid(prefix = 'id') {
    return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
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
    if (!state.current || !state.selection || state.selection.type === 'axiom') return null;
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

  /* ------------------------------------------------------------------------
     数据加载
     ------------------------------------------------------------------------ */
  async function init() {
    bindEvents();
    try {
      const data = await api(`${API}/list`);
      state.list = data.items || [];
      renderOntologySelect();
      if (state.list.length) {
        await loadOntology(state.list[0].id);
      } else {
        showTreeMessage('还没有本体。请新建或导入 OWL 文件。');
      }
    } catch (error) {
      setLoading(false);
      showTreeMessage(`本体列表加载失败：${error.message}`);
      toast(error.message, 'error', 6000);
    }
  }

  async function loadOntology(id) {
    const token = ++state.loadToken;
    setLoading(true);
    try {
      const data = await api(`${API}/${encodeURIComponent(id)}`);
      if (token !== state.loadToken) return;
      state.currentId = id;
      state.current = data.ontology;
      state.stats = data.stats || {};
      state.axioms = data.axioms || [];
      state.warnings = data.warnings || [];
      state.updatedAt = data.updated_at || '';
      state.builtin = !!data.builtin;
      state.activeType = 'classes';
      state.selection = currentEntities('classes').length
        ? { type: 'classes', id: currentEntities('classes')[0].id }
        : null;
      state.search = '';
      state.collapsed = new Set();
      state.axiomFilter = '';
      state.draftAxiom = false;
      state.dirty = false;
      state.graphNeedsFit = true;
      const search = $('#entity-search');
      if (search) search.value = '';
      renderOntologySelect();
      renderAll();
      setLoading(false);
    } catch (error) {
      if (token !== state.loadToken) return;
      setLoading(false);
      showTreeMessage(`加载失败：${error.message}`);
      toast(error.message, 'error', 6000);
    }
  }

  async function refreshList() {
    try {
      const data = await api(`${API}/list`);
      state.list = data.items || [];
      renderOntologySelect();
    } catch (error) {
      toast(`本体列表刷新失败：${error.message}`, 'warn');
    }
  }

  function renderOntologySelect() {
    const select = $('#ontology-select');
    if (!select) return;
    select.innerHTML = state.list.map((item) => {
      const suffix = item.builtin ? ' · 内置' : '';
      return `<option value="${esc(item.id)}">${esc(item.name)}${suffix}</option>`;
    }).join('');
    if (state.currentId) select.value = state.currentId;
  }

  function showTreeMessage(message) {
    const tree = $('#entity-tree');
    if (tree) tree.innerHTML = `<p class="onto-tree__empty">${esc(message)}</p>`;
  }

  /* ------------------------------------------------------------------------
     渲染：Hero / tabs / tree
     ------------------------------------------------------------------------ */
  function renderAll() {
    renderHero();
    renderTabs();
    renderTree();
    renderEditor();
    renderInspector();
    renderGraph();
    renderSaveState();
  }

  function renderHero() {
    $$('[data-stat]').forEach((node) => {
      const key = node.dataset.stat;
      const value = key === 'axioms' ? state.axioms.length : state.stats[key];
      node.textContent = Number.isFinite(value) ? String(value) : '—';
    });
    const updated = $('#hero-updated');
    if (updated) {
      const meta = state.current ? state.current.meta : null;
      const version = meta && meta.version ? `v${meta.version}` : 'v0.1';
      const kind = state.builtin ? '内置本体 · 词表生成' : '当前本体';
      updated.textContent = `${version} · ${kind} · 更新于 ${state.updatedAt || '尚未保存'}`;
    }
    const heroTitle = $('#hero-title');
    if (heroTitle) {
      heroTitle.textContent = state.builtin
        ? '社会世界模型本体'
        : ((state.current && state.current.meta && state.current.meta.name) || '本体工作台');
    }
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
    const total = $('#browser-total');
    if (total) total.textContent = String(currentEntities(state.activeType).length);
    const label = $('#new-entity-caption');
    if (label) label.textContent = TYPES[state.activeType] ? TYPES[state.activeType].label : '实体';
  }

  function renderTree() {
    const tree = $('#entity-tree');
    if (!tree || !state.current) return;
    const query = state.search.trim();
    const type = state.activeType;
    const items = currentEntities(type);
    if (!items.length) {
      tree.innerHTML = `<p class="onto-tree__empty">当前还没有${esc(TYPES[type] ? TYPES[type].label : '实体')}。<br>点击下方按钮新建，或导入 OWL 文件。</p>`;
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
      ? `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="m2.5 3.5 2.5 3 2.5-3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>`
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
    state.search = '';
    const search = $('#entity-search');
    if (search) search.value = '';
    const first = currentEntities(type)[0];
    state.selection = first ? { type, id: first.id } : null;
    state.draftAxiom = false;
    state.editingAxiomId = '';
    renderTabs();
    renderTree();
    renderEditor();
    renderInspector();
    if (state.graph) {
      state.graph.setSelected(first ? `${type}:${first.id}` : '');
    }
  }

  function selectEntity(type, id, options = {}) {
    if (!state.current) return;
    state.selection = { type, id };
    state.draftAxiom = false;
    if (type === 'axiom') {
      const axiom = state.axioms.find((item) => item.id === id);
      state.editingAxiomId = axiom && axiom.custom ? axiom.custom_id : '';
    } else {
      state.editingAxiomId = '';
    }
    if (type !== 'axiom' && TYPES[type]) state.activeType = type;
    renderTabs();
    renderTree();
    renderEditor();
    renderInspector();
    if (state.graph) {
      state.graph.setSelected(type === 'axiom' ? '' : `${type}:${id}`);
    }
    if (options.scroll) {
      const node = $(`.onto-node[data-select-id="${CSS.escape(id)}"]`);
      if (node) node.scrollIntoView({ block: 'nearest' });
    }
  }

  /* ------------------------------------------------------------------------
     编辑器
     ------------------------------------------------------------------------ */
  function renderEditor() {
    const body = $('#entity-editor');
    if (!body) return;
    const selection = state.selection;
    if (!state.current) {
      renderEditorHeader(null);
      body.innerHTML = emptyEditorMarkup();
      return;
    }
    if (state.draftAxiom) {
      renderEditorHeader(null, true);
      body.innerHTML = renderAxiomEditor();
      return;
    }
    if (!selection) {
      renderEditorHeader(null);
      body.innerHTML = emptyEditorMarkup();
      return;
    }
    if (selection.type === 'axiom') {
      renderEditorHeader(null, true);
      body.innerHTML = renderAxiomEditor();
      return;
    }
    const entity = selectedEntity();
    if (!entity) {
      state.selection = null;
      renderEditor();
      return;
    }
    renderEditorHeader(entity);
    body.innerHTML = `<form class="onto-form" id="entity-form" data-kind="${esc(selection.type)}" autocomplete="off">
      ${entityFormMarkup(selection.type, entity)}
    </form>`;
  }

  function emptyEditorMarkup() {
    return `<div class="onto-empty">
      <span class="onto-empty__icon" aria-hidden="true">
        <svg viewBox="0 0 48 48"><path d="M9 12h12v10H9zM27 26h12v10H27zM15 22v8h12M21 12v10" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </span>
      <h3>选择一个实体</h3>
      <p>概念类、关系、函数与个体共享同一套 IRI 语义；所有修改会在保存后写入 SQLite，并可随时导出为 OWL。</p>
      <span class="onto-empty__hint">快捷键 <kbd>Ctrl</kbd> + <kbd>S</kbd> 保存</span>
    </div>`;
  }

  function renderEditorHeader(entity, isAxiom = false) {
    const eyebrow = $('#editor-eyebrow');
    const title = $('#editor-title');
    const sub = $('#editor-sub');
    const deleteBtn = $('#btn-delete');
    const saveButtons = $$('.onto-editor__actions [data-action="save"]');
    if (!entity && !isAxiom) {
      eyebrow.textContent = '03 · ENTITY EDITOR';
      title.textContent = '请选择实体';
      sub.textContent = '从左侧浏览器选择概念类、关系、函数或个体开始编辑';
      if (deleteBtn) deleteBtn.disabled = true;
      saveButtons.forEach((button) => { button.disabled = true; });
      return;
    }
    if (isAxiom) {
      const axiom = state.axioms.find((item) => item.id === (state.selection && state.selection.id));
      eyebrow.textContent = state.draftAxiom ? '03 · NEW AXIOM' : '03 · AXIOM DETAIL';
      title.innerHTML = `${state.draftAxiom ? '新增自定义公理' : '公理详情'} <span class="onto-entity-badge onto-entity-badge--axiom">AXIOM</span>`;
      sub.textContent = axiom ? axiom.statement : '定义一条新的 OWL 公理';
      if (deleteBtn) deleteBtn.disabled = true;
      saveButtons.forEach((button) => { button.disabled = false; });
      return;
    }
    const type = state.selection.type;
    const info = TYPES[type];
    eyebrow.textContent = `03 · ${info ? info.en : 'ENTITY'} EDITOR`;
    title.innerHTML = `${esc(entity.label || entity.id)} <span class="onto-entity-badge onto-entity-badge--${esc(type)}">${esc(info ? info.en : '')}</span>`;
    sub.textContent = `:${entity.id} · ${(state.current.meta && state.current.meta.iri) || ''}`;
    if (deleteBtn) deleteBtn.disabled = false;
    saveButtons.forEach((button) => { button.disabled = false; });
  }

  function fieldHTML(label, control, options = {}) {
    const hint = options.hint ? `<em class="onto-field__hint">${esc(options.hint)}</em>` : '';
    const mono = options.mono ? ` <em>${esc(options.mono)}</em>` : '';
    return `<label class="onto-field${options.wide ? ' onto-field--wide' : ''}"><span>${esc(label)}${mono}</span>${control}${hint}</label>`;
  }

  function textField(field, value, options = {}) {
    return fieldHTML(options.label || field, `<input type="${options.type || 'text'}" data-field="${esc(field)}" value="${esc(value)}"${options.readonly ? ' readonly' : ''} placeholder="${esc(options.placeholder || '')}">`, options);
  }

  function selectField(field, value, options, label) {
    return fieldHTML(label, `<select data-field="${esc(field)}">${options.map(([key, text]) => `<option value="${esc(key)}"${key === value ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select>`, {});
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
    if (!list.length) {
      return `<div class="onto-rows__empty">暂无附加注释</div>`;
    }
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
        <select data-res-index="${index}" data-res-field="on_property">
          <option value="">选择对象属性</option>
          ${propertyOptions.map((item) => `<option value="${esc(item.id)}"${item.id === restriction.on_property ? ' selected' : ''}>${esc(item.label)} · ${esc(item.id)}</option>`).join('')}
        </select>
        <select data-res-index="${index}" data-res-field="kind">${RESTRICTION_KINDS.map(([key, text]) => `<option value="${esc(key)}"${key === restriction.kind ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select>
        <input list="onto-filler-list" data-res-index="${index}" data-res-field="filler" value="${esc(restriction.filler)}" placeholder="填充类 / 字面量">
        <input type="number" min="0" data-res-index="${index}" data-res-field="cardinality" value="${restriction.cardinality == null ? '' : esc(restriction.cardinality)}" placeholder="基数"${isCardinality ? '' : ' disabled'}>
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
        <h3 class="onto-form__section-title">注释 <em>ANNOTATIONS</em></h3>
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
        <h3 class="onto-form__section-title">标识与注释 <em>IDENTITY</em></h3>
      </header>
      <div class="onto-form__grid">
        ${textField('id', entity.id, { label: '标识（IRI 片段）', readonly: true, hint: '创建后不可修改；导出时拼接为完整 IRI' })}
        ${textField('label', entity.label, { label: '中文标签', hint: 'rdfs:label' })}
        ${fieldHTML('注释', `<textarea data-field="comment" rows="3" placeholder="用自然语言描述该实体…">${esc(entity.comment)}</textarea>`, { wide: true, hint: 'rdfs:comment' })}
      </div>
    </section>`;

    if (type === 'classes') {
      const selfOptions = classOptions.filter((item) => item.id !== entity.id);
      return `${identity}
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">类层级 <em>TAXONOMY</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('父类', pickerHTML('parents', entity.parents, selfOptions, '添加父类'), { hint: 'rdfs:subClassOf', wide: true })}
            ${fieldHTML('等价类', pickerHTML('equivalents', entity.equivalents, selfOptions, '添加等价类'), { hint: 'owl:equivalentClass' })}
            ${fieldHTML('不相交类', pickerHTML('disjoints', entity.disjoints, selfOptions, '添加不相交类'), { hint: 'owl:disjointWith' })}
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
      const inverseOptions = [`<option value="">无逆属性</option>`].concat(
        objectOptions.filter((item) => item.id !== entity.id).map((item) => `<option value="${esc(item.id)}"${item.id === entity.inverse ? ' selected' : ''}>${esc(item.label)} · ${esc(item.id)}</option>`)
      ).join('');
      const characteristicChecks = CHARACTERISTICS.map(([key, text]) => `<label class="onto-check"><input type="checkbox" data-characteristic="${esc(key)}"${(entity.characteristics || []).includes(key) ? ' checked' : ''}>${esc(text)}</label>`).join('');
      return `${identity}
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">关系结构 <em>PROPERTY</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('定义域 domain', pickerHTML('domain', entity.domain, classOptions, '添加定义域类'), { hint: 'rdfs:domain' })}
            ${fieldHTML('值域 range', pickerHTML('range', entity.range, classOptions, '添加值域类'), { hint: 'rdfs:range' })}
            ${fieldHTML('父属性', pickerHTML('parents', entity.parents, objectOptions.filter((item) => item.id !== entity.id), '添加父属性'), { hint: 'rdfs:subPropertyOf' })}
            ${fieldHTML('逆属性', `<select data-field="inverse">${inverseOptions}</select>`, { hint: 'owl:inverseOf' })}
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
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">函数结构 <em>DATA PROPERTY</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('定义域 domain', pickerHTML('domain', entity.domain, classOptions, '添加定义域类'), { hint: 'rdfs:domain' })}
            ${fieldHTML('值域 range', `<select data-field="range">${ranges.map((item) => `<option value="${esc(item)}"${item === entity.range ? ' selected' : ''}>${esc(item)}</option>`).join('')}</select>`, { hint: 'rdfs:range' })}
            ${fieldHTML('父属性', pickerHTML('parents', entity.parents, dataOptions.filter((item) => item.id !== entity.id), '添加父属性'), { hint: 'rdfs:subPropertyOf' })}
            <label class="onto-check" style="align-self:end;margin-bottom:2px"><input type="checkbox" data-field="functional"${entity.functional ? ' checked' : ''}> 函数式 Functional</label>
          </div>
        </section>
        ${annotationSection(entity)}`;
    }

    return `${identity}
      <section class="onto-form__section">
        <header class="onto-form__section-head"><h3 class="onto-form__section-title">类型 <em>TYPES</em></h3></header>
        ${fieldHTML('所属概念类', pickerHTML('types', entity.types, classOptions, '添加类型'), { hint: 'rdf:type', wide: true })}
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

  function renderAxiomEditor() {
    let axiom = null;
    let custom = false;
    if (state.draftAxiom) {
      axiom = { type: 'SubClassOf', subject: currentEntities('classes')[0]?.id || '', object: currentEntities('classes')[1]?.id || '', predicate: '', note: '' };
      custom = true;
    } else {
      axiom = state.axioms.find((item) => item.id === (state.selection && state.selection.id));
      custom = !!(axiom && axiom.custom);
    }
    if (!axiom) {
      return `<div class="onto-empty"><h3>公理已不存在</h3><p>本体结构可能已变化，请从右侧公理列表重新选择。</p></div>`;
    }

    const entityOptions = allEntities().map((item) => ({ id: item.entity.id, label: entityLabel(item.entity), type: item.type }));
    const optionMarkup = (selected) => {
      const groups = [
        ['classes', '概念类'],
        ['object_properties', '关系'],
        ['data_properties', '函数'],
        ['individuals', '个体'],
      ];
      return groups.map(([type, label]) => {
        const items = entityOptions.filter((item) => item.type === type);
        if (!items.length) return '';
        return `<optgroup label="${esc(label)}">${items.map((item) => `<option value="${esc(item.id)}"${item.id === selected ? ' selected' : ''}>${esc(item.label)} · ${esc(item.id)}</option>`).join('')}</optgroup>`;
      }).join('');
    };

    if (state.draftAxiom || custom) {
      const customId = state.draftAxiom ? '' : axiom.custom_id;
      return `<form class="onto-form" id="axiom-form" autocomplete="off">
        <section class="onto-form__section">
          <header class="onto-form__section-head"><h3 class="onto-form__section-title">${state.draftAxiom ? '定义新公理' : '编辑自定义公理'} <em>AXIOM</em></h3></header>
          <div class="onto-form__grid">
            ${fieldHTML('公理类型', `<select id="axiom-type">${AXIOM_TYPES.map(([key, text]) => `<option value="${esc(key)}"${key === axiom.type ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select>`)}
            ${fieldHTML('谓词（仅 Custom）', `<input id="axiom-predicate" value="${esc(axiom.predicate || '')}" placeholder="owl:sameAs">`, { hint: '可使用 owl: / rdfs: / skos: 前缀' })}
            ${fieldHTML('主语', `<select id="axiom-subject">${optionMarkup(axiom.subject)}</select>`, { hint: 'Manchester 公理左侧' })}
            ${fieldHTML('宾语', `<input id="axiom-object" list="onto-axiom-object-list" value="${esc(axiom.object)}" placeholder="实体标识">`, { hint: 'Manchester 公理右侧' })}
            ${fieldHTML('说明', `<input id="axiom-note" value="${esc(axiom.note || '')}" placeholder="记录这条公理的业务含义">`, { wide: true })}
          </div>
        </section>
        <datalist id="onto-axiom-object-list">${entityOptions.map((item) => `<option value="${esc(item.id)}">${esc(item.label)}</option>`).join('')}</datalist>
        <div class="onto-axiom-detail">
          <div class="onto-axiom-meta">
            <span>来源：<b>${state.draftAxiom ? '新建' : '自定义公理'}</b></span>
            <span>标识：<b>${esc(customId || '保存后生成')}</b></span>
          </div>
          <div class="onto-axiom-meta">
            <button class="btn btn--primary" type="button" data-action="save-axiom">${state.draftAxiom ? '添加公理' : '更新公理'}</button>
            ${!state.draftAxiom ? `<button class="btn btn--ghost" type="button" data-action="delete-axiom">删除公理</button>` : ''}
            ${state.draftAxiom ? `<button class="btn btn--ghost" type="button" data-action="cancel-axiom">取消</button>` : ''}
          </div>
        </div>
      </form>`;
    }

    return `<div class="onto-axiom-detail">
      <span class="onto-axiom-statement">${esc(axiom.statement)}</span>
      <div class="onto-axiom-meta">
        <span>类型：<b>${esc(axiom.type)}</b></span>
        <span>主语：<b>${esc(axiom.subject)}</b></span>
        <span>宾语：<b>${esc(axiom.object || '—')}</b></span>
        <span>来源：<b>由本体结构自动推导</b></span>
      </div>
      ${axiom.note ? `<div class="onto-note">${icon('M8 2.6 14 13H2L8 2.6ZM8 6.4v3.2M8 11.4v.2')}<span>${esc(axiom.note)}</span></div>` : ''}
      <div class="onto-note">${icon('M8 2.6 14 13H2L8 2.6ZM8 6.4v3.2M8 11.4v.2')}<span>这条公理由概念层级、属性域值或个体断言推导得到。修改左侧实体后，公理会自动重新生成，无需单独保存。</span></div>
      <div class="onto-axiom-meta"><button class="btn btn--ghost" type="button" data-action="locate-axiom-subject">定位主语</button><button class="btn btn--ghost" type="button" data-action="locate-axiom-object">定位宾语</button></div>
    </div>`;
  }

  /* ------------------------------------------------------------------------
     检查器
     ------------------------------------------------------------------------ */
  function renderInspector() {
    const body = $('#inspector-body');
    if (!body || !state.current) return;
    $$('.onto-inspector__tabs [data-inspector]').forEach((tab) => {
      const active = tab.dataset.inspector === state.inspectorTab;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    const total = $('#axiom-total');
    if (total) total.textContent = String(state.axioms.length);
    body.innerHTML = state.inspectorTab === 'axioms' ? axiomsPanelMarkup() : infoPanelMarkup();
  }

  function warningsMarkup(limit = 4) {
    if (!state.warnings.length) return '';
    const shown = state.warnings.slice(0, limit);
    const more = state.warnings.length - shown.length;
    return `<div class="onto-warnings">
      <span class="onto-warnings__title">${icon('M8 2.6 14 13H2L8 2.6ZM8 6.4v3.2M8 11.4v.2')} 校验提示 · ${state.warnings.length}</span>
      <ul>${shown.map((item) => `<li>${esc(item)}</li>`).join('')}${more > 0 ? `<li>还有 ${more} 条提示，保存后可在本体信息中查看。</li>` : ''}</ul>
    </div>`;
  }

  function axiomsPanelMarkup() {
    const groups = [
      { key: 'custom', title: '自定义公理', items: state.axioms.filter((item) => item.custom) },
      {
        key: 'tbox',
        title: 'TBox · 类公理',
        items: state.axioms.filter((item) => !item.custom && ['SubClassOf', 'EquivalentClasses', 'DisjointClasses', 'Restriction'].includes(item.type)),
      },
      {
        key: 'property',
        title: '属性公理',
        items: state.axioms.filter((item) => !item.custom && ['Domain', 'Range', 'SubPropertyOf', 'InverseOf', 'Characteristic'].includes(item.type)),
      },
      {
        key: 'abox',
        title: 'ABox · 个体断言',
        items: state.axioms.filter((item) => !item.custom && ['ClassAssertion', 'Assertion'].includes(item.type)),
      },
    ];
    const query = state.axiomFilter.trim().toLowerCase();
    let visible = 0;
    const rendered = groups.map((group) => {
      const items = group.items.filter((item) => !query || `${item.statement} ${item.type} ${item.note || ''}`.toLowerCase().includes(query));
      if (!items.length) return '';
      visible += items.length;
      const shown = items.slice(0, 80);
      return `<div class="onto-inspector__group" data-axiom-group="${group.key}">
        <h4 class="onto-inspector__group-title"><span>${esc(group.title)}</span><span>${items.length}</span></h4>
        <div class="onto-axiom-list">${shown.map((item) => {
          const selected = state.selection && state.selection.type === 'axiom' && state.selection.id === item.id;
          return `<button class="onto-axiom-item${selected ? ' is-selected' : ''}" type="button" data-select-axiom="${esc(item.id)}" data-search-text="${esc(`${item.statement} ${item.type} ${item.note || ''}`.toLowerCase())}">
            <span class="onto-axiom-item__top">
              <span class="onto-axiom-item__type${item.custom ? ' onto-axiom-item__type--custom' : ''}">${esc(item.type)}</span>
              ${item.custom ? '<span class="onto-axiom-item__type onto-axiom-item__type--custom">CUSTOM</span>' : ''}
            </span>
            <span class="onto-axiom-item__statement">${esc(item.statement)}</span>
            ${item.note ? `<span class="onto-axiom-item__note">${esc(item.note)}</span>` : ''}
          </button>`;
        }).join('')}</div>
        ${items.length > shown.length ? `<p class="onto-rows__empty">仅显示前 ${shown.length} 条，请使用过滤。</p>` : ''}
      </div>`;
    }).join('');
    return `<div class="onto-inspector__toolbar">
        <input class="onto-inspector__filter" id="axiom-filter" type="search" placeholder="过滤公理…" value="${esc(state.axiomFilter)}">
        <button class="onto-inspector__add" type="button" data-action="new-axiom">+ 新增</button>
      </div>
      ${warningsMarkup()}
      ${visible ? rendered : '<p class="onto-tree__empty">没有匹配的公理。</p>'}
      <p class="onto-rows__empty" style="margin-top:10px">共 ${state.axioms.length} 条公理 · 自定义 ${state.axioms.filter((item) => item.custom).length} 条</p>`;
  }

  function infoPanelMarkup() {
    const meta = state.current.meta;
    return `<div class="onto-info-grid">
      ${fieldHTML('本体名称', `<input data-onto-meta="name" value="${esc(meta.name)}">`)}
      ${fieldHTML('命名空间 IRI', `<input data-onto-meta="iri" value="${esc(meta.iri)}">`)}
      ${fieldHTML('前缀', `<input data-onto-meta="prefix" value="${esc(meta.prefix)}">`)}
      ${fieldHTML('版本', `<input data-onto-meta="version" value="${esc(meta.version || '')}">`)}
      ${fieldHTML('描述', `<textarea data-onto-meta="description" rows="3">${esc(meta.description || '')}</textarea>`, { wide: true })}
      <div class="onto-mini-stats">
        <div class="onto-mini-stat"><span>限制</span><b>${state.stats.restrictions ?? 0}</b></div>
        <div class="onto-mini-stat"><span>注释</span><b>${state.stats.annotations ?? 0}</b></div>
        <div class="onto-mini-stat"><span>自定义公理</span><b>${state.stats.custom_axioms ?? 0}</b></div>
        <div class="onto-mini-stat"><span>语义连接</span><b>${graphLinkCount()}</b></div>
      </div>
      ${state.warnings.length ? `<div class="onto-warnings"><span class="onto-warnings__title">${icon('M8 2.6 14 13H2L8 2.6ZM8 6.4v3.2M8 11.4v.2')} 校验提示 · ${state.warnings.length}</span><ul>${state.warnings.map((item) => `<li>${esc(item)}</li>`).join('')}</ul></div>` : ''}
      <div class="onto-axiom-meta">
        <span>状态：<b>${state.builtin ? '内置示例本体' : '自建本体'}</b></span>
        <span>更新时间：<b>${esc(state.updatedAt || '—')}</b></span>
      </div>
      <div class="onto-axiom-meta">
        ${state.builtin ? '<button class="btn btn--ghost" type="button" data-action="reset-ontology">重置示例</button>' : '<button class="btn btn--ghost" type="button" data-action="delete-ontology">删除本体</button>'}
        <button class="btn btn--ghost" type="button" data-action="preview">查看 OWL 源码</button>
      </div>
    </div>`;
  }

  /* ------------------------------------------------------------------------
     语义网络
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
      this.initialized = false;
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
      if (!this.initialized && this.nodes.length) {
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
      this.selectedKey = this.selectedKey && this.nodeMap.has(this.selectedKey) ? this.selectedKey : '';
      this.hoverKey = '';
      if (this.radial) {
        // 大本体采用放射状层级布局：按深度分环、按顶层分支分扇区，避免力导向布局爆炸或长期抖动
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
      const padding = 74;
      const width = Math.max(1, maxX - minX);
      const height = Math.max(1, maxY - minY);
      const scale = Math.min((this.width - padding * 2) / width, (this.height - padding * 2) / height, 2.4);
      const k = Math.max(0.15, Math.min(scale, 2.4));
      this.transform.k = k;
      this.transform.x = this.width / 2 - ((minX + maxX) / 2) * k;
      this.transform.y = this.height / 2 - ((minY + maxY) / 2) * k;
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
      const activeNode = activeKey ? this.nodeMap.get(activeKey) : null;
      const activeLinks = new Set();
      if (activeNode) {
        this.links.forEach((link) => {
          if (link.source === activeNode || link.target === activeNode) activeLinks.add(link);
        });
      }

      this.links.forEach((link) => {
        const highlighted = activeLinks.has(link);
        const color = link.kind === 'subclass'
          ? `rgba(96, 165, 250, ${highlighted ? 0.9 : 0.24})`
          : link.kind === 'type'
            ? `rgba(251, 191, 36, ${highlighted ? 0.85 : 0.2})`
            : `rgba(45, 212, 191, ${highlighted ? 0.95 : 0.3})`;
        const width = (highlighted ? 1.8 : 0.9) / Math.max(0.55, scale);
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.setLineDash(link.kind === 'subclass' ? [3 / scale, 4 / scale] : []);
        const dx = link.target.x - link.source.x;
        const dy = link.target.y - link.source.y;
        const distance = Math.hypot(dx, dy) || 1;
        const ux = dx / distance;
        const uy = dy / distance;
        const startX = link.source.x + ux * (link.source.radius + 2);
        const startY = link.source.y + uy * (link.source.radius + 2);
        const endX = link.target.x - ux * (link.target.radius + 4);
        const endY = link.target.y - uy * (link.target.radius + 4);
        ctx.beginPath();
        ctx.moveTo(startX, startY);
        ctx.lineTo(endX, endY);
        ctx.stroke();
        ctx.setLineDash([]);
        if (link.kind !== 'subclass') {
          const angle = Math.atan2(dy, dx);
          const size = (highlighted ? 5 : 3.4) / Math.max(0.65, scale);
          ctx.beginPath();
          ctx.moveTo(endX, endY);
          ctx.lineTo(endX - Math.cos(angle - 0.42) * size, endY - Math.sin(angle - 0.42) * size);
          ctx.lineTo(endX - Math.cos(angle + 0.42) * size, endY - Math.sin(angle + 0.42) * size);
          ctx.closePath();
          ctx.fillStyle = color;
          ctx.fill();
        }
        if (link.label && (this.allLabels || highlighted)) {
          const midX = (link.source.x + link.target.x) / 2;
          const midY = (link.source.y + link.target.y) / 2;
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
        const isClass = node.kind === 'class';
        const fill = isClass ? '#0e7490' : '#b45309';
        const glow = isClass ? 'rgba(34, 211, 238, 0.85)' : 'rgba(251, 191, 36, 0.8)';
        ctx.save();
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
          : isClass
            ? 'rgba(103, 232, 249, 0.85)'
            : 'rgba(253, 230, 138, 0.9)';
        ctx.stroke();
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

      if (scale > 0.42) {
        const placed = [];
        const labels = ordered
          .map((node) => {
            const highlighted = activeKey && node.key === activeKey;
            const isSelected = node.key === this.selectedKey;
            const fontSize = (highlighted || isSelected ? 12 : 10.5) / Math.max(0.62, scale);
            return { node, highlighted, isSelected, fontSize, priority: isSelected ? 3 : highlighted ? 2 : 1 + node.degree / 100 };
          })
          .sort((a, b) => b.priority - a.priority);
        labels.forEach(({ node, highlighted, isSelected, fontSize }) => {
          const label = node.label || node.id;
          const font = `${highlighted || isSelected ? 600 : 500} ${fontSize}px "Microsoft YaHei UI", "PingFang SC", sans-serif`;
          ctx.font = font;
          const textWidth = ctx.measureText(label).width;
          const labelY = node.y + node.radius + 5 / Math.max(0.62, scale);
          const padX = 2.5 / Math.max(0.62, scale);
          const rect = {
            x: node.x - textWidth / 2 - padX,
            y: labelY - 1.5 / Math.max(0.62, scale),
            w: textWidth + padX * 2,
            h: fontSize + 2 / Math.max(0.62, scale),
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
          ctx.textAlign = 'center';
          ctx.textBaseline = 'top';
          ctx.lineWidth = 3 / Math.max(0.62, scale);
          ctx.strokeStyle = 'rgba(2, 7, 16, 0.9)';
          ctx.strokeText(label, node.x, labelY);
          ctx.fillStyle = highlighted || isSelected ? '#f2fdff' : 'rgba(214, 234, 248, 0.9)';
          ctx.fillText(label, node.x, labelY);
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
     语义网络数据：按层级广度优先，最多取 GRAPH_NODE_LIMIT 个概念类
     （词表生成的本体有 400+ 概念类，全量力导向布局会阻塞主线程）
     ------------------------------------------------------------------------ */
  const GRAPH_NODE_LIMIT = 240;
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

  function graphLinkCount() {
    return buildGraphData().links.length;
  }

  function graphSummaryText(data) {
    const classCount = data.nodes.filter((node) => node.kind === 'class').length;
    const individualCount = data.nodes.filter((node) => node.kind === 'individual').length;
    const detail = data.truncated ? `（按层级截取，共 ${data.classTotal} 个概念类）` : '';
    return `${classCount} 个概念类 · ${individualCount} 个个体 · ${data.links.length} 条语义连接${detail}`;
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
    state.graphNeedsFit = false;
    const empty = $('#graph-empty');
    if (empty) empty.hidden = data.nodes.length > 0;
    const summary = $('#graph-summary');
    if (summary) summary.textContent = graphSummaryText(data);
    if (state.selection && state.selection.type !== 'axiom') {
      state.graph.setSelected(`${state.selection.type}:${state.selection.id}`);
    } else {
      state.graph.setSelected('');
    }
  }

  /* ------------------------------------------------------------------------
     编辑：表单事件
     ------------------------------------------------------------------------ */
  function markDirty(options = {}) {
    state.dirty = true;
    renderSaveState();
    if (options.graph !== false) scheduleGraphRefresh();
    if (options.analysis !== false) scheduleAnalysis();
  }

  const scheduleGraphRefresh = debounce(() => {
    if (!state.current) return;
    renderTree();
    renderTabs();
    if (state.graph) {
      const data = buildGraphData();
      state.graph.setData(data, { fit: false });
      const summary = $('#graph-summary');
      if (summary) summary.textContent = graphSummaryText(data);
    }
  }, 420);

  const scheduleAnalysis = debounce(async () => {
    if (!state.current) return;
    const targetId = state.currentId;
    try {
      const result = await api(`${API}/analyze`, { method: 'POST', body: JSON.stringify({ ontology: state.current }) });
      if (state.currentId !== targetId) return;
      state.stats = result.stats || state.stats;
      state.axioms = result.axioms || state.axioms;
      state.warnings = result.warnings || [];
      renderHero();
      renderTabs();
      if (state.inspectorTab === 'axioms' || !document.activeElement || !$('#inspector-body')?.contains(document.activeElement)) {
        renderInspector();
      }
    } catch (error) {
      /* 草稿分析失败不打断编辑 */
    }
  }, 700);

  function renderSaveState(forced) {
    const node = $('#save-state');
    if (!node) return;
    const next = forced || (state.saving ? 'saving' : state.dirty ? 'dirty' : 'saved');
    node.dataset.state = next;
    const text = node.querySelector('span');
    if (text) text.textContent = next === 'saving' ? '保存中…' : next === 'dirty' ? '有未保存更改' : next === 'error' ? '保存失败' : '已保存';
    $('#btn-save')?.classList.toggle('is-dirty', state.dirty);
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
        scheduleGraphRefresh();
      }
      markDirty({ analysis: field !== 'comment' && field !== 'label' });
      return;
    }
    const annotationIndex = target.dataset.annIndex;
    if (annotationIndex != null) {
      const annotation = entity.annotations[Number(annotationIndex)];
      if (annotation && target.dataset.annField) annotation[target.dataset.annField] = target.value;
      markDirty({ analysis: false });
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
      markDirty();
      return;
    }
    const assertionIndex = target.dataset.asiIndex;
    if (assertionIndex != null) {
      const assertion = entity.assertions[Number(assertionIndex)];
      if (assertion && target.dataset.asiField) {
        assertion[target.dataset.asiField] = target.value;
        const property = currentEntities('object_properties').find((item) => item.id === assertion.property);
        if (target.dataset.asiField === 'property') {
          assertion.value_type = property ? 'iri' : 'literal';
          renderEditor();
        }
      }
      markDirty();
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

  /* ------------------------------------------------------------------------
     保存 / 删除 / 公理
     ------------------------------------------------------------------------ */
  async function saveOntology() {
    if (!state.current || !state.currentId || state.saving) return;
    const targetId = state.currentId;
    state.saving = true;
    renderSaveState('saving');
    try {
      const result = await api(`${API}/${encodeURIComponent(targetId)}`, {
        method: 'PUT',
        body: JSON.stringify({ ontology: state.current }),
      });
      if (state.currentId !== targetId) return;
      state.current = result.ontology;
      state.stats = result.stats;
      state.axioms = result.axioms;
      state.warnings = result.warnings;
      state.updatedAt = result.updated_at;
      state.dirty = false;
      renderHero();
      renderTabs();
      renderTree();
      renderEditor();
      if (state.inspectorTab === 'axioms') renderInspector();
      await refreshList();
      toast('本体已保存', 'success');
    } catch (error) {
      renderSaveState('error');
      toast(error.message, 'error', 6000);
    } finally {
      state.saving = false;
      renderSaveState();
    }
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
      title: '删除实体',
      message: `确定删除 <strong>${esc(entity.label || entity.id)}</strong>（${esc(entity.id)}）吗？所有引用该实体的父子关系、限制与公理将一并清理。`,
      confirmLabel: '删除',
      danger: true,
    });
    if (!ok) return;
    const type = state.selection.type;
    state.current[type] = state.current[type].filter((item) => item.id !== entity.id);
    cleanReferences(type, entity.id);
    state.selection = null;
    state.draftAxiom = false;
    state.dirty = true;
    renderAll();
    await saveOntology();
    toast('实体已删除', 'success');
  }

  async function saveAxiomFromForm() {
    const type = $('#axiom-type')?.value || 'SubClassOf';
    const subject = $('#axiom-subject')?.value || '';
    const object = ($('#axiom-object')?.value || '').trim();
    const predicate = ($('#axiom-predicate')?.value || '').trim();
    const note = ($('#axiom-note')?.value || '').trim();
    if (!subject || !object) {
      toast('公理必须选择主语并填写宾语', 'warn');
      return;
    }
    if (type === 'Custom' && !predicate) {
      toast('Custom 公理需要填写谓词', 'warn');
      return;
    }
    const customId = state.draftAxiom ? uid('ax') : state.editingAxiomId;
    const axiom = { id: customId, type, subject, object, predicate, note };
    state.current.axioms = (state.current.axioms || []).filter((item) => item.id !== customId);
    state.current.axioms.push(axiom);
    state.dirty = true;
    state.draftAxiom = false;
    renderEditor();
    await saveOntology();
    const added = state.axioms.find((item) => item.custom_id === customId);
    if (added) state.selection = { type: 'axiom', id: added.id };
    renderEditor();
    renderInspector();
    toast('公理已保存', 'success');
  }

  async function deleteSelectedAxiom() {
    const axiom = state.axioms.find((item) => item.id === (state.selection && state.selection.id));
    if (!axiom || !axiom.custom || !axiom.custom_id) return;
    const ok = await askConfirm({
      title: '删除自定义公理',
      message: `确定删除这条公理吗？<br><code>${esc(axiom.statement)}</code>`,
      confirmLabel: '删除',
      danger: true,
    });
    if (!ok) return;
    state.current.axioms = (state.current.axioms || []).filter((item) => item.id !== axiom.custom_id);
    state.selection = null;
    state.dirty = true;
    renderAll();
    await saveOntology();
    toast('公理已删除', 'success');
  }

  function startNewAxiom() {
    state.inspectorTab = 'axioms';
    state.selection = null;
    state.draftAxiom = true;
    state.editingAxiomId = '';
    renderEditor();
    renderInspector();
  }

  function locateAxiomEntity(key) {
    const axiom = state.axioms.find((item) => item.id === (state.selection && state.selection.id));
    if (!axiom) return;
    const id = key === 'subject' ? axiom.subject : axiom.object;
    const found = allEntities().find((item) => item.entity.id === id);
    if (found) {
      selectEntity(found.type, found.entity.id, { scroll: true });
      toast(`已定位到 ${esc(found.entity.label || found.entity.id)}`, 'info', 1800);
    } else {
      toast('该公理引用的实体不在当前本体中', 'warn');
    }
  }

  /* ------------------------------------------------------------------------
     新建实体 / 本体 / 重置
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

  function openNewEntityModal() {
    const type = state.activeType;
    const info = TYPES[type];
    openModal({
      eyebrow: 'NEW ENTITY',
      title: `新建${info.label}`,
      body: `<div class="onto-form-grid">
        ${fieldHTML('标识（IRI 片段）', `<input id="new-entity-id" placeholder="例如 Person" autocomplete="off">`, { hint: '字母开头，可包含数字、下划线、点与连字符' })}
        ${fieldHTML('中文标签', `<input id="new-entity-label" placeholder="例如 人" autocomplete="off">`)}
        ${fieldHTML('说明', `<textarea id="new-entity-comment" rows="2" placeholder="可选"></textarea>`, { wide: true })}
      </div>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn--primary" type="button" data-modal-primary data-action="modal-create-entity">创建${esc(info.label)}</button>`,
    });
    const input = $('#new-entity-id');
    if (input) input.focus();
    window.setTimeout(() => $('#new-entity-id')?.focus(), 40);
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
    state.current[type].push(entity);
    closeModal();
    selectEntity(type, id, { scroll: true });
    markDirty();
    toast(`已创建${TYPES[type].label} ${label || id}，点击保存写入数据库`, 'success');
  }

  function openNewOntologyModal() {
    openModal({
      eyebrow: 'NEW ONTOLOGY',
      title: '新建本体',
      body: `<div class="onto-form-grid">
        ${fieldHTML('本体名称', `<input id="new-onto-name" value="新建本体" autocomplete="off">`)}
        ${fieldHTML('前缀', `<input id="new-onto-prefix" value="onto" autocomplete="off">`)}
        ${fieldHTML('命名空间 IRI', `<input id="new-onto-iri" value="https://ontology.kingsware.cn/onto" autocomplete="off">`, { wide: true })}
        ${fieldHTML('描述', `<textarea id="new-onto-description" rows="3"></textarea>`, { wide: true })}
        <div class="onto-field onto-field--wide"><span>初始内容</span>
          <div class="onto-radio-cards">
            <label class="onto-radio-card"><input type="radio" name="new-onto-template" value="blank" checked><span><strong>空白本体</strong><em>从零开始建模</em></span></label>
            <label class="onto-radio-card"><input type="radio" name="new-onto-template" value="copy"><span><strong>复制当前本体</strong><em>保留全部实体与公理</em></span></label>
          </div>
        </div>
      </div>`,
      footer: `<button class="btn btn--ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn--primary" type="button" data-modal-primary data-action="modal-create-ontology">创建本体</button>`,
    });
  }

  async function createOntologyFromModal() {
    const name = ($('#new-onto-name')?.value || '').trim();
    const prefix = ($('#new-onto-prefix')?.value || '').trim();
    const iri = ($('#new-onto-iri')?.value || '').trim();
    const description = ($('#new-onto-description')?.value || '').trim();
    const template = document.querySelector('input[name="new-onto-template"]:checked')?.value || 'blank';
    if (!name) {
      toast('请填写本体名称', 'warn');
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
      await refreshList();
      await loadOntology(result.id);
      toast('本体已创建', 'success');
    } catch (error) {
      toast(error.message, 'error', 6000);
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function resetCurrentOntology() {
    const ok = await askConfirm({
      title: '重置内置示例',
      message: '将把当前内置示例恢复为初始的社会世界模型，所有本地修改都会丢失。确定继续吗？',
      confirmLabel: '重置',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`${API}/${encodeURIComponent(state.currentId)}/reset`, { method: 'POST' });
      await loadOntology(state.currentId);
      await refreshList();
      toast('示例本体已重置', 'success');
    } catch (error) {
      toast(error.message, 'error', 6000);
    }
  }

  async function deleteCurrentOntology() {
    if (state.builtin) return;
    const ok = await askConfirm({
      title: '删除本体',
      message: `确定删除本体 <strong>${esc(state.current.meta.name)}</strong> 吗？该操作不可撤销。`,
      confirmLabel: '删除',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`${API}/${encodeURIComponent(state.currentId)}`, { method: 'DELETE' });
      await refreshList();
      const next = state.list[0];
      if (next) await loadOntology(next.id);
      toast('本体已删除', 'success');
    } catch (error) {
      toast(error.message, 'error', 6000);
    }
  }

  /* ------------------------------------------------------------------------
     导入 / 导出 / 预览
     ------------------------------------------------------------------------ */
  function openImportModal() {
    openModal({
      eyebrow: 'IMPORT OWL',
      title: '导入 OWL / RDF',
      wide: true,
      body: `<div class="onto-form-grid">
        <div class="onto-field onto-field--wide"><span>选择文件</span>
          <label class="onto-file-drop" id="import-drop">
            <input type="file" id="import-file" accept=".owl,.rdf,.xml,.ttl,.json,text/turtle,application/rdf+xml,application/json">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M4 20h16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
            <strong>点击选择或拖拽文件到此处</strong>
            <em>支持 RDF/XML (.owl/.rdf)、Turtle (.ttl) 与 SWM JSON</em>
            <em id="import-filename">尚未选择文件</em>
          </label>
        </div>
        <div class="onto-field">
          <span>格式</span>
          <select id="import-format">
            <option value="auto">自动识别</option>
            <option value="rdfxml">RDF/XML</option>
            <option value="turtle">Turtle</option>
            <option value="json">SWM JSON</option>
          </select>
        </div>
        <div class="onto-field">
          <span>导入目标</span>
          <select id="import-target">
            <option value="new">创建为新本体</option>
            <option value="overwrite">覆盖当前本体（${esc(state.current?.meta.name || '')}）</option>
          </select>
        </div>
        <div class="onto-field onto-field--wide">
          <span>或直接粘贴 RDF / OWL 文本</span>
          <textarea id="import-content" rows="9" placeholder="&lt;?xml version=&quot;1.0&quot;?&gt; ... 或 @prefix ..."></textarea>
          <em class="onto-field__hint">导入后会先映射为工作台的实体模型：类、对象属性、数据属性、个体与公理。</em>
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

  function readImportFile(file) {
    if (!file) return;
    const name = $('#import-filename');
    if (name) name.textContent = `${file.name} · ${(file.size / 1024).toFixed(1)} KB`;
    const reader = new FileReader();
    reader.onload = () => {
      const content = $('#import-content');
      if (content) content.value = String(reader.result || '');
    };
    reader.readAsText(file, 'utf-8');
    const format = $('#import-format');
    if (format) {
      const suffix = file.name.split('.').pop().toLowerCase();
      if (['ttl', 'turtle'].includes(suffix)) format.value = 'turtle';
      else if (['owl', 'rdf', 'xml'].includes(suffix)) format.value = 'rdfxml';
      else if (suffix === 'json') format.value = 'json';
    }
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
      await refreshList();
      await loadOntology(result.id);
      const warningCount = (result.warnings || []).length;
      toast(`导入完成：${result.stats.classes} 个概念类、${result.stats.object_properties} 条关系${warningCount ? `，${warningCount} 条提示` : ''}`, warningCount ? 'warn' : 'success', 5200);
    } catch (error) {
      toast(error.message, 'error', 7000);
    } finally {
      if (button) {
        button.disabled = false;
        button.textContent = '开始导入';
      }
    }
  }

  async function ensureSaved() {
    if (state.dirty) {
      await saveOntology();
    }
  }

  async function exportCurrent(format) {
    if (!state.currentId) return;
    $('#export-menu').hidden = true;
    $('[data-action="toggle-export"]')?.setAttribute('aria-expanded', 'false');
    await ensureSaved();
    if (state.dirty) return;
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
        <a class="onto-preview-link" href="/ontology/swm-social-world.owl" target="_blank" rel="noopener">挂载的 OWL 文件 ↗</a>
        <span class="onto-preview-hint">预览的是最近保存的版本，编辑中的修改请先保存</span>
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
      await ensureSaved();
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
     模态框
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
    window.setTimeout(() => {
      const focusTarget = modal.querySelector('input:not([type="radio"]):not([type="file"]), textarea, select, button[data-modal-primary]');
      if (focusTarget) focusTarget.focus();
    }, 60);
  }

  function closeModal(result = false) {
    const modal = $('#onto-modal');
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.style.overflow = '';
    if (state.modalResolve) {
      state.modalResolve(result);
      state.modalResolve = null;
      state.confirmResolve = null;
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

  function toggleExportMenu() {
    const menu = $('#export-menu');
    const button = $('[data-action="toggle-export"]');
    if (!menu) return;
    const next = menu.hidden;
    menu.hidden = !next;
    button?.setAttribute('aria-expanded', String(next));
  }

  /* ------------------------------------------------------------------------
     事件绑定
     ------------------------------------------------------------------------ */
  function bindEvents() {
    document.addEventListener('click', (event) => {
      const actionEl = event.target.closest('[data-action]');
      if (actionEl) {
        const action = actionEl.dataset.action;
        handleAction(action, actionEl, event);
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
      const entityType = event.target.closest('[data-entity-type]');
      if (entityType) {
        switchEntityType(entityType.dataset.entityType);
        return;
      }
      const inspectorTab = event.target.closest('[data-inspector]');
      if (inspectorTab) {
        state.inspectorTab = inspectorTab.dataset.inspector;
        renderInspector();
        return;
      }
      const selectAxiom = event.target.closest('[data-select-axiom]');
      if (selectAxiom) {
        selectEntity('axiom', selectAxiom.dataset.selectAxiom);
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
        return;
      }
      if (!event.target.closest('#export-wrap')) {
        const menu = $('#export-menu');
        if (menu && !menu.hidden) {
          menu.hidden = true;
          $('[data-action="toggle-export"]')?.setAttribute('aria-expanded', 'false');
        }
      }
    });

    document.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        saveOntology();
        return;
      }
      if (event.key === 'Escape') {
        const modal = $('#onto-modal');
        if (modal && !modal.hidden) {
          closeModal(false);
          return;
        }
        const menu = $('#export-menu');
        if (menu && !menu.hidden) {
          menu.hidden = true;
          return;
        }
      }
      if (event.key === '/' && !event.ctrlKey && !event.metaKey) {
        const target = event.target;
        const tag = target.tagName;
        if (!['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) && !target.isContentEditable) {
          event.preventDefault();
          $('#entity-search')?.focus();
        }
      }
      if (event.key === 'Enter') {
        const modal = $('#onto-modal');
        if (modal && !modal.hidden) {
          const target = event.target;
          if (target.tagName === 'INPUT' && target.type !== 'radio' && target.type !== 'file') {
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
      if (target.id === 'axiom-filter') {
        state.axiomFilter = target.value;
        applyAxiomFilter();
        return;
      }
      if (target.dataset.ontoMeta) {
        if (!state.current) return;
        state.current.meta[target.dataset.ontoMeta] = target.value;
        markDirty({ analysis: false });
        return;
      }
      if (target.closest('#entity-editor')) updateEntityFromInput(target);
    });

    document.addEventListener('change', (event) => {
      const target = event.target;
      if (target.id === 'ontology-select') {
        handleOntologySwitch(target);
        return;
      }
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
        markDirty({ analysis: false });
        return;
      }
      if (target.closest('#entity-editor') && (target.dataset.annIndex != null || target.dataset.resIndex != null || target.dataset.asiIndex != null)) {
        updateEntityFromInput(target);
        if (target.dataset.resField === 'kind' || target.dataset.resField === 'on_property') renderEditor();
        return;
      }
      if (target.dataset.field && target.closest('#entity-editor')) {
        updateEntityFromInput(target);
        return;
      }
      if (target.dataset.resField === 'kind' || target.dataset.resField === 'on_property') {
        updateEntityFromInput(target);
        renderEditor();
        return;
      }
      if (target.dataset.asiField === 'property') {
        updateEntityFromInput(target);
      }
    });

    document.addEventListener('pointerdown', (event) => {
      const target = event.target;
      if (target.closest('#export-wrap') || target.closest('#export-menu')) return;
      const menu = $('#export-menu');
      if (menu && !menu.hidden && !event.target.closest('[data-action="toggle-export"]')) {
        menu.hidden = true;
        $('[data-action="toggle-export"]')?.setAttribute('aria-expanded', 'false');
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

  function applyAxiomFilter() {
    const query = state.axiomFilter.trim().toLowerCase();
    $$('.onto-axiom-item').forEach((item) => {
      item.hidden = !!query && !(item.dataset.searchText || '').includes(query);
    });
    $$('[data-axiom-group]').forEach((group) => {
      const visible = $$('.onto-axiom-item', group).some((item) => !item.hidden);
      group.hidden = !visible;
    });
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
      case 'new-ontology':
        openNewOntologyModal();
        break;
      case 'import':
        openImportModal();
        break;
      case 'preview':
        openPreviewModal();
        break;
      case 'toggle-export':
        toggleExportMenu();
        break;
      case 'new-axiom':
        startNewAxiom();
        break;
      case 'save-axiom':
        await saveAxiomFromForm();
        break;
      case 'delete-axiom':
        await deleteSelectedAxiom();
        break;
      case 'cancel-axiom':
        state.draftAxiom = false;
        state.selection = null;
        renderEditor();
        renderInspector();
        break;
      case 'locate-axiom-subject':
        locateAxiomEntity('subject');
        break;
      case 'locate-axiom-object':
        locateAxiomEntity('object');
        break;
      case 'add-restriction': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.restrictions = entity.restrictions || [];
        entity.restrictions.push({ on_property: '', kind: 'some', filler: '', cardinality: null });
        renderEditor();
        markDirty();
        break;
      }
      case 'remove-restriction': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.restrictions.splice(Number(element.dataset.index), 1);
        renderEditor();
        markDirty();
        break;
      }
      case 'add-annotation': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.annotations = entity.annotations || [];
        entity.annotations.push({ property: 'rdfs:seeAlso', value: '', lang: '' });
        renderEditor();
        markDirty({ analysis: false });
        break;
      }
      case 'remove-annotation': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.annotations.splice(Number(element.dataset.index), 1);
        renderEditor();
        markDirty({ analysis: false });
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
        markDirty();
        break;
      }
      case 'remove-assertion': {
        const entity = selectedEntity();
        if (!entity) break;
        entity.assertions.splice(Number(element.dataset.index), 1);
        renderEditor();
        markDirty();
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
        await resetCurrentOntology();
        break;
      case 'delete-ontology':
        await deleteCurrentOntology();
        break;
      case 'modal-create-entity':
        createEntityFromModal();
        break;
      case 'modal-create-ontology':
        await createOntologyFromModal();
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

  function toggleFullscreen() {
    const section = $('#graph-section');
    if (!section) return;
    if (document.fullscreenElement) {
      document.exitFullscreen?.();
      return;
    }
    if (section.requestFullscreen) {
      section.requestFullscreen().catch(() => section.classList.toggle('is-fullscreen'));
    } else {
      section.classList.toggle('is-fullscreen');
    }
  }

  async function handleOntologySwitch(select) {
    const nextId = select.value;
    if (!nextId || nextId === state.currentId) return;
    if (state.dirty) {
      const ok = await askConfirm({
        title: '切换本体',
        message: '当前本体还有未保存的更改，切换后这些修改会丢失。确定继续吗？',
        confirmLabel: '放弃并切换',
        danger: true,
      });
      if (!ok) {
        select.value = state.currentId;
        return;
      }
    }
    await loadOntology(nextId);
  }

  /* ------------------------------------------------------------------------
     启动
     ------------------------------------------------------------------------ */
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
