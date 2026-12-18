/* ==========================================================================
   info-entity.js — 信息实体库
   数据集导航、树 / 表 / 链三种视图、检索与分页
   ========================================================================== */
(function () {
  "use strict";

  const BASE = "/api/info-entity";
  const NUMBER = new Intl.NumberFormat("zh-CN");
  const ACCENTS = {
    cyan: "#22d3ee",
    teal: "#2dd4bf",
    violet: "#a78bfa",
    amber: "#fbbf24",
    blue: "#60a5fa",
    gold: "#e0a52e",
  };
  const MODE_LABEL = { tree: "TREE · 层级树", table: "TABLE · 明细表", board: "CHAIN · 层级链" };
  const MODE_SHORT = { tree: "树", table: "表", board: "链" };
  const CHUNK = 200;

  const state = {
    meta: null,
    key: null,
    token: 0,
    ready: false,
    mode: null,
    trees: new Map(),
    details: new Map(),
    hierarchy: null,
    tree: null,
    table: null,
    searchToken: 0,
  };

  const dom = {};

  /* ------------------------------------------------------------------ utils */
  function $(selector, root) {
    return (root || document).querySelector(selector);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function fmt(value) {
    return NUMBER.format(Number(value) || 0);
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => {
      switch (ch) {
        case "&": return "&amp;";
        case "<": return "&lt;";
        case ">": return "&gt;";
        case '"': return "&quot;";
        default: return "&#39;";
      }
    });
  }

  function highlight(text, query) {
    const source = String(text == null ? "" : text);
    const needle = String(query || "").trim();
    if (!needle) return escapeHtml(source);
    const lower = source.toLowerCase();
    const target = needle.toLowerCase();
    let cursor = 0;
    let out = "";
    while (cursor < source.length) {
      const at = lower.indexOf(target, cursor);
      if (at < 0) {
        out += escapeHtml(source.slice(cursor));
        break;
      }
      out += escapeHtml(source.slice(cursor, at));
      out += "<mark>" + escapeHtml(source.slice(at, at + needle.length)) + "</mark>";
      cursor = at + needle.length;
    }
    return out;
  }

  function debounce(fn, wait) {
    let timer = 0;
    return function debounced() {
      const args = arguments;
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(null, args), wait);
    };
  }

  async function getJSON(path) {
    const response = await fetch(path, { headers: { Accept: "application/json" } });
    if (!response.ok) {
      let detail = response.statusText || "请求失败";
      try {
        const payload = await response.json();
        if (payload && payload.detail) detail = payload.detail;
      } catch (error) {
        /* keep status text */
      }
      throw new Error(detail);
    }
    return response.json();
  }

  function formatDate(iso) {
    if (!iso) return "—";
    return String(iso).slice(0, 16).replace("T", " ");
  }

  function activeDataset() {
    if (!state.meta) return null;
    return state.meta.datasets.find((item) => item.key === state.key) || null;
  }

  function modeLabel(dataset) {
    return MODE_LABEL[dataset.mode] || dataset.mode;
  }

  /* ------------------------------------------------------------------- init */
  document.addEventListener("DOMContentLoaded", () => {
    cacheDom();
    bindGlobalEvents();
    boot();
  });

  function cacheDom() {
    dom.rail = $("[data-rail]");
    dom.railCount = $("[data-rail-count]");
    dom.sourceText = $("[data-source-text]");
    dom.work = $(".ie-work");
    dom.workEyebrow = $("[data-work-eyebrow]");
    dom.workTitle = $("[data-work-title]");
    dom.workDesc = $("[data-work-desc]");
    dom.workCount = $("[data-work-count]");
    dom.workMode = $("[data-work-mode]");
    dom.workFoot = $("[data-work-foot]");
    dom.toolbar = $("[data-toolbar]");
    dom.search = $("[data-search]");
    dom.filters = $("[data-filters]");
    dom.toolbarHint = $("[data-toolbar-hint]");
    dom.stage = $("[data-stage]");
    dom.loading = $("[data-loading]");
    dom.treeView = $('[data-view="tree"]');
    dom.tableView = $('[data-view="table"]');
    dom.boardView = $('[data-view="board"]');
    dom.tree = $("[data-tree]");
    dom.treeCaption = $("[data-tree-caption]");
    dom.treeExpand = $("[data-tree-expand]");
    dom.treeCollapse = $("[data-tree-collapse]");
    dom.detail = $("[data-detail]");
    dom.tableScroll = $("[data-table-scroll]");
    dom.table = $("[data-table]");
    dom.pager = $("[data-pager]");
    dom.board = $("[data-board]");
  }

  async function boot() {
    try {
      state.meta = await getJSON(BASE + "/meta");
    } catch (error) {
      renderFatal(error);
      return;
    }
    renderHeroMeta();
    renderRail();
    const initial = hashKey() || "dictionary";
    await activate(initial, { hash: false });
  }

  function hashKey() {
    if (!state.meta) return null;
    const raw = window.location.hash.replace(/^#\/?/, "");
    return state.meta.datasets.some((item) => item.key === raw) ? raw : null;
  }

  function bindGlobalEvents() {
    dom.search.addEventListener("input", debounce(() => onSearch(dom.search.value), 300));
    dom.filters.addEventListener("change", (event) => {
      const select = event.target.closest("select[data-filter]");
      if (!select || !state.table) return;
      state.table.filters[select.dataset.filter] = select.value;
      state.table.page = 1;
      loadTable();
    });
    dom.treeExpand.addEventListener("click", () => {
      if (!state.tree) return;
      state.tree.results = null;
      state.tree.query = "";
      dom.search.value = "";
      expandTree(2);
    });
    dom.treeCollapse.addEventListener("click", () => {
      if (!state.tree) return;
      state.tree.expanded.clear();
      state.tree.results = null;
      state.tree.query = "";
      dom.search.value = "";
      renderTreePane();
    });
    dom.table.addEventListener("click", onTableClick);
    dom.table.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const row = event.target.closest("tr[data-row-index]");
      if (!row) return;
      event.preventDefault();
      toggleRow(row);
    });
    window.addEventListener("hashchange", () => {
      const key = hashKey();
      if (key && key !== state.key) activate(key, { hash: false });
    });
    document.addEventListener("keydown", (event) => {
      const tag = (event.target.tagName || "").toLowerCase();
      const typing = tag === "input" || tag === "textarea" || tag === "select";
      if (event.key === "/" && !typing) {
        event.preventDefault();
        if (!dom.toolbar.hidden) dom.search.focus();
      }
      if (event.key === "Escape" && typing) {
        if (dom.search.value) {
          dom.search.value = "";
          onSearch("");
        }
        dom.search.blur();
      }
    });
  }

  /* ------------------------------------------------------------------- hero */
  function renderHeroMeta() {
    const totals = state.meta.totals;
    setStat("datasets", String(totals.datasets).padStart(2, "0"));
    setStat("dictionary", fmt(totals.dictionary));
    setStat("industry", fmt(totals.industry));
    setStat("entries", fmt(totals.entries));
    dom.sourceText.textContent =
      "数据源：" + state.meta.source.file +
      " · 9 个工作表（不含统计页签）· 导入于 " + formatDate(state.meta.generated_at);
    dom.railCount.textContent = String(totals.datasets).padStart(2, "0");
  }

  function setStat(key, value) {
    const node = document.querySelector('[data-stat="' + key + '"]');
    if (node) node.textContent = value;
  }

  function renderRail() {
    dom.rail.innerHTML = "";
    state.meta.datasets.forEach((dataset, index) => {
      const button = el("button", "ie-rail__item");
      button.type = "button";
      button.dataset.key = dataset.key;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", "false");
      button.style.setProperty("--accent", ACCENTS[dataset.accent] || ACCENTS.cyan);
      button.innerHTML =
        '<span class="ie-rail__index">' + String(index + 1).padStart(2, "0") + "</span>" +
        '<span class="ie-rail__body">' +
        "<strong>" + escapeHtml(dataset.name) + "</strong>" +
        "<em>" + escapeHtml(dataset.en || "") + "</em>" +
        '<span class="ie-rail__count">' + escapeHtml(dataset.count_label) + "</span>" +
        "</span>" +
        '<span class="ie-rail__mode">' + (MODE_SHORT[dataset.mode] || "") + "</span>";
      button.addEventListener("click", () => activate(dataset.key));
      dom.rail.appendChild(button);
    });
  }

  /* --------------------------------------------------------------- activate */
  async function activate(key, options) {
    const dataset = state.meta.datasets.find((item) => item.key === key);
    if (!dataset) return;
    const opts = options || {};
    if (state.key === key && state.ready) {
      if (opts.hash !== false) writeHash(key);
      return;
    }

    const token = ++state.token;
    state.key = key;
    state.mode = dataset.mode;
    state.ready = false;
    state.tree = null;
    state.table = null;
    state.searchToken++;

    if (opts.hash !== false) writeHash(key);
    updateRail(dataset.key);
    renderWorkHead(dataset);
    setupToolbar(dataset);
    showLoading(dataset);

    try {
      if (dataset.mode === "tree") await activateTree(dataset, token);
      else if (dataset.mode === "table") await activateTable(dataset, token);
      else await activateBoard(dataset, token);
    } catch (error) {
      if (token === state.token) renderError(error);
    }
  }

  function writeHash(key) {
    if (window.location.hash !== "#" + key) {
      window.history.replaceState(null, "", "#" + key);
    }
  }

  function updateRail(key) {
    dom.rail.querySelectorAll(".ie-rail__item").forEach((button) => {
      const active = button.dataset.key === key;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
    });
  }

  function renderWorkHead(dataset) {
    const index = state.meta.datasets.indexOf(dataset) + 1;
    dom.work.style.setProperty("--accent", ACCENTS[dataset.accent] || ACCENTS.cyan);
    dom.workEyebrow.textContent = String(index).padStart(2, "0") + " · " + (dataset.en || "");
    dom.workTitle.textContent = dataset.name;
    dom.workDesc.textContent = dataset.desc;
    dom.workCount.innerHTML = "<b>" + fmt(dataset.count) + "</b><span>" + escapeHtml(dataset.unit) + "</span>";
    dom.workMode.textContent = modeLabel(dataset);
    dom.workFoot.textContent = "数据源：" + dataset.sheet + " · " + dataset.count_label;
  }

  function setupToolbar(dataset) {
    dom.toolbar.hidden = dataset.mode === "board";
    dom.filters.innerHTML = "";
    dom.search.value = "";
    dom.toolbarHint.textContent = "";
    if (dataset.mode === "board") return;

    if (dataset.mode === "tree") {
      dom.search.placeholder = dataset.key === "dictionary"
        ? "搜索名称 / 备注 / 定义…"
        : "搜索名称…";
      dom.toolbarHint.textContent = "点击节点查看详情";
    } else {
      dom.search.placeholder = "搜索当前数据表…";
      dom.toolbarHint.textContent = "点击行展开 · 共 " + fmt(dataset.count) + " 条";
    }

    (dataset.facets || []).forEach((facet) => {
      const label = el("label", "ie-filter");
      label.appendChild(el("span", null, facet.label));
      const select = document.createElement("select");
      select.dataset.filter = facet.key;
      const all = document.createElement("option");
      all.value = "";
      all.textContent = "全部";
      select.appendChild(all);
      facet.options.forEach((option) => {
        const item = document.createElement("option");
        item.value = option.value;
        item.textContent = option.value + " (" + fmt(option.count) + ")";
        select.appendChild(item);
      });
      label.appendChild(select);
      dom.filters.appendChild(label);
    });
  }

  function showLoading(dataset) {
    hideStageViews();
    dom.loading.hidden = false;
    const label = dom.loading.querySelector("p");
    if (label) label.textContent = "正在载入 " + dataset.name + "…";
  }

  function hideStageViews() {
    dom.loading.hidden = true;
    dom.treeView.hidden = true;
    dom.tableView.hidden = true;
    dom.boardView.hidden = true;
    dom.stage.querySelectorAll(".ie-state").forEach((node) => node.remove());
  }

  /* -------------------------------------------------------------------- tree */
  async function activateTree(dataset, token) {
    let tree = state.trees.get(dataset.key);
    if (!tree) {
      const data = await getJSON(BASE + "/tree/" + encodeURIComponent(dataset.key));
      if (token !== state.token) return;
      tree = buildTree(data);
      state.trees.set(dataset.key, tree);
    }
    if (token !== state.token) return;

    tree.expanded = new Set();
    tree.offsets = new Map();
    tree.selected = null;
    tree.results = null;
    tree.total = tree.nodes.length;
    tree.query = "";
    autoExpand(tree, dataset.key);

    hideStageViews();
    dom.treeView.hidden = false;
    state.tree = tree;
    renderTreePane();

    const first = tree.roots[0];
    if (first) await selectNode(first.id, { scroll: false });
    state.ready = true;
  }

  function buildTree(data) {
    const nodes = [];
    const byId = new Map();
    const byParent = new Map();
    const roots = [];
    let count = 0;
    data.nodes.forEach((raw) => {
      const parent = raw[1] === null || raw[1] === undefined ? null : String(raw[1]);
      const node = {
        id: String(raw[0]),
        rawId: raw[0],
        parent: parent,
        level: Number(raw[2]) || 1,
        name: raw[3] || "",
        note: raw[4] || "",
        children: Number(raw[5]) || 0,
      };
      nodes.push(node);
      byId.set(node.id, node);
      if (parent === null) roots.push(node);
      else {
        if (!byParent.has(parent)) byParent.set(parent, []);
        byParent.get(parent).push(node);
      }
      count += 1;
    });
    return {
      key: data.key,
      count: count,
      levelNames: data.level_names || {},
      nodes: nodes,
      byId: byId,
      byParent: byParent,
      roots: roots,
      expanded: new Set(),
      offsets: new Map(),
      selected: null,
      results: null,
      total: count,
      query: "",
    };
  }

  function autoExpand(tree, key) {
    if (!tree.roots.length) return;
    if (key === "dictionary") {
      tree.expanded.add(tree.roots[0].id);
      childrenOf(tree, tree.roots[0].id).forEach((child) => tree.expanded.add(child.id));
    } else {
      tree.expanded.add(tree.roots[0].id);
    }
  }

  function childrenOf(tree, id) {
    return tree.byParent.get(String(id)) || [];
  }

  function renderTreePane() {
    const tree = state.tree;
    if (!tree) return;
    const scrollTop = dom.tree.scrollTop;
    dom.tree.innerHTML = "";

    if (tree.results) {
      dom.treeCaption.textContent = "检索结果 " + fmt(tree.results.length) + " / " + fmt(tree.total);
      const list = renderResults(tree.results, tree.query);
      if (tree.total > tree.results.length) {
        list.appendChild(
          el(
            "div",
            "ie-results__empty",
            "共 " + fmt(tree.total) + " 条匹配，仅显示前 " + fmt(tree.results.length) + " 条。可补充更精确的关键词。"
          )
        );
      }
      dom.tree.appendChild(list);
    } else {
      dom.treeCaption.textContent = "层级结构 · 共 " + fmt(tree.count) + " 个节点";
      const fragment = document.createDocumentFragment();
      tree.roots.forEach((root) => renderTreeNode(tree, root, 0, fragment));
      dom.tree.appendChild(fragment);
    }
    dom.tree.scrollTop = scrollTop;
  }

  function renderTreeNode(tree, node, depth, container) {
    const row = el("div", "ie-node");
    row.dataset.nodeId = node.id;
    row.style.setProperty("--depth", String(depth));
    row.setAttribute("role", "treeitem");
    row.setAttribute("aria-level", String(node.level));
    if (tree.selected === node.id) row.classList.add("is-selected");

    const expanded = tree.expanded.has(node.id);
    const toggle = el("button", "ie-node__toggle");
    toggle.type = "button";
    toggle.setAttribute("aria-label", (expanded ? "收起" : "展开") + node.name);
    toggle.setAttribute("aria-expanded", expanded ? "true" : "false");
    if (!node.children) toggle.classList.add("is-leaf");
    toggle.innerHTML = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    toggle.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!node.children) return;
      if (tree.expanded.has(node.id)) tree.expanded.delete(node.id);
      else tree.expanded.add(node.id);
      renderTreePane();
      const current = dom.tree.querySelector('[data-node-id="' + cssEscape(node.id) + '"]');
      if (current) current.scrollIntoView({ block: "nearest" });
    });

    const label = el("button", "ie-node__label");
    label.type = "button";
    const level = el("span", "ie-node__level", "L" + node.level);
    const name = el("span", "ie-node__name", node.name);
    name.title = node.name + (node.note ? " // " + node.note : "");
    label.appendChild(level);
    label.appendChild(name);
    if (state.key === "industry" && node.note) {
      label.appendChild(el("span", "ie-node__code", node.note));
    }
    if (node.children) {
      label.appendChild(el("span", "ie-node__kids", "+" + fmt(node.children)));
    }
    label.addEventListener("click", () => {
      selectNode(node.id, { scroll: false });
    });

    row.appendChild(toggle);
    row.appendChild(label);
    container.appendChild(row);

    if (expanded && node.children) {
      const children = childrenOf(tree, node.id);
      const visible = tree.offsets.get(node.id) || CHUNK;
      children.slice(0, visible).forEach((child) => renderTreeNode(tree, child, depth + 1, container));
      if (children.length > visible) {
        const more = el("button", "ie-node__more");
        more.type = "button";
        more.style.setProperty("--depth", String(depth));
        more.textContent = "继续显示 " + fmt(Math.min(CHUNK, children.length - visible)) + " 项（共 " + fmt(children.length) + "）";
        more.addEventListener("click", () => {
          tree.offsets.set(node.id, visible + CHUNK);
          renderTreePane();
          const current = dom.tree.querySelector('[data-node-id="' + cssEscape(node.id) + '"]');
          if (current) current.scrollIntoView({ block: "nearest" });
        });
        container.appendChild(more);
      }
    }
  }

  function cssEscape(value) {
    if (window.CSS && window.CSS.escape) return window.CSS.escape(String(value));
    return String(value).replace(/["\\]/g, "\\$&");
  }

  function expandTree(levels) {
    const tree = state.tree;
    if (!tree) return;
    const walk = (node, depth) => {
      if (depth >= levels) return;
      if (node.children) {
        tree.expanded.add(node.id);
        childrenOf(tree, node.id).forEach((child) => walk(child, depth + 1));
      }
    };
    tree.roots.forEach((root) => walk(root, 0));
    renderTreePane();
  }

  function renderResults(results, query) {
    const wrap = el("div", "ie-results");
    if (!results.length) {
      wrap.appendChild(el("div", "ie-results__empty", "没有找到匹配的节点，换个关键词试试。"));
      return wrap;
    }
    results.forEach((result) => {
      const button = el("button", "ie-result");
      button.type = "button";
      button.innerHTML =
        '<span class="ie-result__level">L' + result.level + "</span>" +
        '<span class="ie-result__body">' +
        '<span class="ie-result__name">' + highlight(result.name, query) + "</span>" +
        '<span class="ie-result__path">' + escapeHtml(pathText(result.path)) + "</span>" +
        (result.snippet
          ? '<span class="ie-result__snippet">' + highlight(result.snippet, query) + "</span>"
          : "") +
        "</span>";
      button.addEventListener("click", () => revealNode(result.id));
      wrap.appendChild(button);
    });
    return wrap;
  }

  function pathText(path) {
    return (path || []).map((item) => item.name).join(" › ");
  }

  async function onSearch(value) {
    const dataset = activeDataset();
    if (!dataset) return;
    const query = String(value || "").trim();

    if (dataset.mode === "table") {
      if (!state.table) return;
      state.table.q = query;
      state.table.page = 1;
      await loadTable();
      return;
    }
    if (dataset.mode !== "tree" || !state.tree) return;

    const tree = state.tree;
    const token = ++state.searchToken;

    if (!query) {
      tree.results = null;
      tree.query = "";
      renderTreePane();
      return;
    }

    if (dataset.key === "dictionary") {
      dom.treeCaption.textContent = "正在检索…";
      dom.tree.innerHTML = '<div class="ie-results__empty">正在全量检索名称、备注与定义…</div>';
      try {
        const data = await getJSON(
          BASE + "/search/dictionary?q=" + encodeURIComponent(query) + "&limit=200"
        );
        if (token !== state.searchToken) return;
        tree.results = data.results;
        tree.total = data.total;
        tree.query = query;
        renderTreePane();
      } catch (error) {
        if (token !== state.searchToken) return;
        dom.tree.innerHTML = "";
        const box = el("div", "ie-results__empty", "检索失败：" + error.message);
        dom.tree.appendChild(box);
      }
      return;
    }

    const needle = query.toLowerCase();
    const matched = tree.nodes.filter(
      (node) =>
        node.name.toLowerCase().includes(needle) ||
        node.note.toLowerCase().includes(needle)
    );
    if (token !== state.searchToken) return;
    tree.results = matched.slice(0, 120).map((node) => ({
      id: node.rawId,
      level: node.level,
      name: node.name,
      note: node.note,
      snippet: "",
      path: pathOf(node),
    }));
    tree.total = matched.length;
    tree.query = query;
    renderTreePane();
  }

  function pathOf(node) {
    const tree = state.tree;
    const chain = [];
    let current = node;
    let guard = 0;
    while (current && guard++ < 40) {
      chain.push({ id: current.rawId, level: current.level, name: current.name });
      current = current.parent ? tree.byId.get(current.parent) : null;
    }
    chain.reverse();
    return chain;
  }

  function revealNode(id) {
    const tree = state.tree;
    if (!tree) return;
    const node = tree.byId.get(String(id));
    if (!node) return;
    let child = node;
    let parent = node.parent;
    while (parent) {
      tree.expanded.add(parent);
      const siblings = childrenOf(tree, parent);
      const index = siblings.findIndex((item) => item.id === child.id);
      if (index >= 0) {
        const needed = Math.ceil((index + 1) / CHUNK) * CHUNK;
        if ((tree.offsets.get(parent) || CHUNK) < needed) {
          tree.offsets.set(parent, needed);
        }
      }
      const parentNode = tree.byId.get(parent);
      child = parentNode;
      parent = parentNode ? parentNode.parent : null;
    }
    tree.results = null;
    tree.query = "";
    dom.search.value = "";
    renderTreePane();
    selectNode(node.id, { scroll: true });
  }

  /* ------------------------------------------------------------------ detail */
  async function selectNode(id, options) {
    const tree = state.tree;
    if (!tree) return;
    const node = tree.byId.get(String(id));
    if (!node) return;
    tree.selected = node.id;
    dom.tree.querySelectorAll(".ie-node.is-selected").forEach((row) => row.classList.remove("is-selected"));
    const row = dom.tree.querySelector('[data-node-id="' + cssEscape(node.id) + '"]');
    if (row) row.classList.add("is-selected");
    if (options && options.scroll && row) {
      const rowRect = row.getBoundingClientRect();
      const viewRect = dom.tree.getBoundingClientRect();
      if (rowRect.top < viewRect.top + 24 || rowRect.bottom > viewRect.bottom - 24) {
        dom.tree.scrollTop += rowRect.top - viewRect.top - dom.tree.clientHeight / 2;
      }
    }

    const cacheKey = state.key + ":" + node.id;
    if (state.details.has(cacheKey)) {
      renderDetail(state.details.get(cacheKey), node);
      return;
    }

    renderDetailLoading(node);
    try {
      const detail = await getJSON(
        BASE + "/node/" + encodeURIComponent(state.key) + "/" + encodeURIComponent(node.rawId)
      );
      state.details.set(cacheKey, detail);
      if (tree.selected === node.id) renderDetail(detail, node);
    } catch (error) {
      dom.detail.innerHTML = "";
      dom.detail.appendChild(el("div", "ie-detail__empty", "节点详情读取失败：" + error.message));
    }
  }

  function renderDetailLoading(node) {
    dom.detail.innerHTML = "";
    const head = el("div", "ie-detail__head");
    const badge = el("span", "ie-detail__level", "L" + node.level);
    const body = el("div");
    body.appendChild(el("p", "ie-detail__eyebrow", "LOADING NODE"));
    body.appendChild(el("h3", "ie-detail__title", node.name));
    head.appendChild(badge);
    head.appendChild(body);
    dom.detail.appendChild(head);
    const loading = el("div", "ie-loading");
    loading.style.minHeight = "220px";
    loading.innerHTML = '<span class="ie-loading__ring" aria-hidden="true"></span><p>正在读取定义…</p>';
    dom.detail.appendChild(loading);
  }

  function renderDetail(detail, node) {
    const dataset = activeDataset();
    const tree = state.tree;
    dom.detail.innerHTML = "";

    const head = el("div", "ie-detail__head");
    head.appendChild(el("span", "ie-detail__level", "L" + detail.level));
    const body = el("div");
    const levelName = (dataset.level_names || {})[detail.level];
    body.appendChild(
      el(
        "p",
        "ie-detail__eyebrow",
        "NODE #" + detail.id + " · 第 " + detail.level + " 层" + (levelName ? " · " + levelName : "")
      )
    );
    const title = el("h3", "ie-detail__title", detail.name);
    body.appendChild(title);
    if (detail.note) body.appendChild(el("p", "ie-detail__note", detail.note));
    head.appendChild(body);
    dom.detail.appendChild(head);

    const breadcrumb = el("nav", "ie-breadcrumb");
    breadcrumb.setAttribute("aria-label", "节点路径");
    (detail.ancestors || []).forEach((ancestor, index, list) => {
      if (index > 0) breadcrumb.appendChild(el("i", null, "›"));
      if (index === list.length - 1) {
        breadcrumb.appendChild(el("span", null, ancestor.name));
      } else {
        const jump = el("button", null, ancestor.name);
        jump.type = "button";
        jump.title = ancestor.name;
        jump.addEventListener("click", () => revealNode(String(ancestor.id)));
        breadcrumb.appendChild(jump);
      }
    });
    dom.detail.appendChild(breadcrumb);

    const metrics = el("dl", "ie-detail__metrics");
    const metric = (label, value) => {
      const block = el("div");
      block.appendChild(el("dt", null, label));
      block.appendChild(el("dd", null, value));
      metrics.appendChild(block);
    };
    metric("子节点", fmt(detail.children));
    metric("层级", "L" + detail.level);
    if (detail.code) metric("编码", detail.code);
    else metric("定义字数", detail.definition ? fmt(detail.definition.length) : "—");
    dom.detail.appendChild(metrics);

    if (detail.definition) {
      const section = el("section", "ie-detail__section");
      const sectionTitle = el("p", "ie-detail__section-title");
      sectionTitle.innerHTML = '<span class="dot dot--cyan"></span>DEFINITION · 节点定义';
      section.appendChild(sectionTitle);
      const definition = el("div", "ie-definition");
      String(detail.definition).split(/\n{2,}/).forEach((paragraph) => {
        const trimmed = paragraph.trim();
        if (!trimmed) return;
        const p = document.createElement("p");
        const escaped = escapeHtml(trimmed).replace(
          /^（(\d+)）([^：:]{2,24})[：:]/,
          "（$1）<b>$2：</b>"
        );
        p.innerHTML = escaped;
        definition.appendChild(p);
      });
      section.appendChild(definition);
      const hint = el("p", "ie-detail__hint", "定义按「词源学 / 其他学科 / 领域知识工程」三层组织，原文保留。");
      section.appendChild(hint);
      dom.detail.appendChild(section);
    } else {
      const section = el("section", "ie-detail__section");
      section.appendChild(el("p", "ie-detail__section-title", "DEFINITION · 节点定义"));
      section.appendChild(el("p", "ie-detail__hint", "该数据集只提供层级与名称，没有逐节点定义。"));
      dom.detail.appendChild(section);
    }

    if (tree && detail.children) {
      const children = childrenOf(tree, node.id).slice(0, 12);
      if (children.length) {
        const section = el("section", "ie-detail__section");
        section.appendChild(el("p", "ie-detail__section-title", "CHILDREN · 子节点"));
        const wrap = el("div", "ie-detail__children");
        children.forEach((child) => {
          const chip = el("button", "ie-detail__child", child.name);
          chip.type = "button";
          chip.title = child.name;
          chip.addEventListener("click", () => revealNode(child.id));
          wrap.appendChild(chip);
        });
        section.appendChild(wrap);
        if (detail.children > children.length) {
          section.appendChild(
            el("p", "ie-detail__hint", "另有 " + fmt(detail.children - children.length) + " 个子节点，可在左侧树中展开。")
          );
        }
        dom.detail.appendChild(section);
      }
    }
  }

  /* ------------------------------------------------------------------- table */
  async function activateTable(dataset, token) {
    state.table = {
      page: 1,
      size: 50,
      q: "",
      filters: {},
      total: 0,
      pages: 1,
      rows: [],
      columns: dataset.columns || [],
      openIndex: null,
      token: 0,
    };
    hideStageViews();
    dom.tableView.hidden = false;
    await loadTable();
    if (token === state.token) state.ready = true;
  }

  async function loadTable() {
    const dataset = activeDataset();
    const table = state.table;
    if (!dataset || !table) return;
    const token = ++table.token;
    const params = new URLSearchParams();
    params.set("page", String(table.page));
    params.set("page_size", String(table.size));
    if (table.q) params.set("q", table.q);
    Object.keys(table.filters).forEach((key) => {
      if (table.filters[key]) params.set(key, table.filters[key]);
    });
    dom.tableScroll.classList.add("is-loading");
    try {
      const data = await getJSON(BASE + "/rows/" + encodeURIComponent(dataset.key) + "?" + params.toString());
      if (token !== table.token) return;
      table.total = data.total;
      table.pages = data.pages;
      table.page = data.page;
      table.rows = data.rows;
      table.columns = data.columns;
      table.openIndex = null;
      renderTable(data);
      renderPager(data);
    } catch (error) {
      if (token !== table.token) return;
      renderError(error);
    } finally {
      dom.tableScroll.classList.remove("is-loading");
    }
  }

  function renderTable(data) {
    dom.table.innerHTML = "";
    const visible = data.columns
      .map((column, index) => ({ ...column, index }))
      .filter((column) => !column.hidden);
    const colgroup = document.createElement("colgroup");
    visible.forEach((column) => {
      const col = document.createElement("col");
      if (column.width) col.style.width = column.width + "%";
      colgroup.appendChild(col);
    });
    dom.table.appendChild(colgroup);
    const thead = document.createElement("thead");
    const headRow = document.createElement("tr");
    visible.forEach((column) => {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = column.label;
      headRow.appendChild(th);
    });
    thead.appendChild(headRow);
    dom.table.appendChild(thead);

    const tbody = document.createElement("tbody");
    data.rows.forEach((row, index) => {
      const tr = document.createElement("tr");
      tr.dataset.rowIndex = String(index);
      tr.tabIndex = 0;
      tr.setAttribute("role", "button");
      tr.setAttribute("aria-expanded", "false");
      visible.forEach((column) => {
        const td = document.createElement("td");
        const value = row[column.index] == null ? "" : String(row[column.index]);
        if (!value) {
          td.textContent = "—";
          td.classList.add("is-empty");
        } else {
          td.textContent = value;
          td.title = value;
        }
        if (column.wide) td.classList.add("is-wide");
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    dom.table.appendChild(tbody);
  }

  function onTableClick(event) {
    const row = event.target.closest("tr[data-row-index]");
    if (!row) return;
    toggleRow(row);
  }

  function toggleRow(row) {
    const index = Number(row.dataset.rowIndex);
    const table = state.table;
    if (!table) return;
    const existing = row.nextElementSibling;
    if (existing && existing.classList.contains("ie-row-detail")) {
      existing.remove();
      row.classList.remove("is-open");
      row.setAttribute("aria-expanded", "false");
      table.openIndex = null;
      return;
    }
    dom.table.querySelectorAll("tr.ie-row-detail").forEach((detailRow) => detailRow.remove());
    dom.table.querySelectorAll("tr.is-open").forEach((openRow) => {
      openRow.classList.remove("is-open");
      openRow.setAttribute("aria-expanded", "false");
    });

    const detailRow = document.createElement("tr");
    detailRow.className = "ie-row-detail";
    const cell = document.createElement("td");
    cell.colSpan = table.columns.filter((column) => !column.hidden).length;
    const grid = document.createElement("dl");
    grid.className = "ie-row-detail__grid";
    table.columns.forEach((column, columnIndex) => {
      const block = document.createElement("div");
      const dt = document.createElement("dt");
      dt.textContent = column.label;
      const dd = document.createElement("dd");
      const value = table.rows[index][columnIndex];
      dd.textContent = value ? String(value) : "—";
      block.appendChild(dt);
      block.appendChild(dd);
      grid.appendChild(block);
    });
    cell.appendChild(grid);
    detailRow.appendChild(cell);
    row.after(detailRow);
    row.classList.add("is-open");
    row.setAttribute("aria-expanded", "true");
    table.openIndex = index;
  }

  function renderPager(data) {
    dom.pager.innerHTML = "";
    const info = el("span", "ie-pager__info", "共 " + fmt(data.total) + " 条 · 第 " + data.page + " / " + data.pages + " 页");
    dom.pager.appendChild(info);

    const pages = el("div", "ie-pager__pages");
    const prev = el("button", "ie-page-btn", "‹");
    prev.type = "button";
    prev.setAttribute("aria-label", "上一页");
    prev.disabled = data.page <= 1;
    prev.addEventListener("click", () => goPage(data.page - 1));
    pages.appendChild(prev);

    pageWindow(data.page, data.pages).forEach((value) => {
      if (value === "…") {
        pages.appendChild(el("span", "ie-pager__ellipsis", "…"));
        return;
      }
      const button = el("button", "ie-page-btn", String(value));
      button.type = "button";
      if (value === data.page) button.classList.add("is-current");
      button.setAttribute("aria-current", value === data.page ? "page" : "false");
      button.addEventListener("click", () => goPage(value));
      pages.appendChild(button);
    });

    const next = el("button", "ie-page-btn", "›");
    next.type = "button";
    next.setAttribute("aria-label", "下一页");
    next.disabled = data.page >= data.pages;
    next.addEventListener("click", () => goPage(data.page + 1));
    pages.appendChild(next);
    dom.pager.appendChild(pages);

    const sizeLabel = el("label", "ie-pager__size");
    sizeLabel.appendChild(el("span", null, "每页"));
    const select = document.createElement("select");
    [25, 50, 100].forEach((size) => {
      const option = document.createElement("option");
      option.value = String(size);
      option.textContent = String(size);
      if (size === state.table.size) option.selected = true;
      select.appendChild(option);
    });
    select.addEventListener("change", () => {
      state.table.size = Number(select.value);
      state.table.page = 1;
      loadTable();
    });
    sizeLabel.appendChild(select);
    dom.pager.appendChild(sizeLabel);
  }

  function pageWindow(current, total) {
    if (total <= 7) {
      return Array.from({ length: total }, (_, index) => index + 1);
    }
    const values = new Set([1, total, current - 2, current - 1, current, current + 1, current + 2]);
    const sorted = Array.from(values)
      .filter((value) => value >= 1 && value <= total)
      .sort((a, b) => a - b);
    const output = [];
    let previous = 0;
    sorted.forEach((value) => {
      if (previous && value - previous > 1) output.push("…");
      output.push(value);
      previous = value;
    });
    return output;
  }

  function goPage(page) {
    if (!state.table) return;
    state.table.page = Math.max(1, Math.min(page, state.table.pages));
    loadTable();
  }

  /* ------------------------------------------------------------------- board */
  async function activateBoard(dataset, token) {
    if (!state.hierarchy) {
      const data = await getJSON(BASE + "/hierarchy");
      if (token !== state.token) return;
      state.hierarchy = data;
    }
    if (token !== state.token) return;
    hideStageViews();
    dom.boardView.hidden = false;
    renderBoard(state.hierarchy, dataset);
    state.ready = true;
  }

  function renderBoard(data, dataset) {
    dom.board.innerHTML = "";
    const intro = el("div", "ie-board__intro");
    intro.innerHTML =
      "<p>全层级由 <b>政府侧层级</b> 与 <b>市场侧层级</b> 两条参照链组成：政府侧按中央—省—市—县—乡—村展开，市场侧按总部—二级至八级展开。跨级映射时先定位治理侧，再落到市场侧。</p>" +
      '<div class="ie-board__legend"><span><i></i>政府侧</span><span><i></i>市场侧</span></div>';
    dom.board.appendChild(intro);

    (data.chains || []).forEach((chain) => {
      const market = chain.side.indexOf("市场") >= 0;
      const card = el("section", "ie-chain");
      const head = el("header", "ie-chain__head");
      head.appendChild(el("h3", null, chain.side));
      head.appendChild(el("span", "tag", market ? "MARKET" : "GOVERNMENT"));
      const pill = el("span", "pill pill--sm");
      pill.innerHTML = "<b>" + chain.levels.length + "</b><span>级</span>";
      head.appendChild(pill);
      card.appendChild(head);

      const track = el("div", "ie-chain__track");
      chain.levels.forEach((level, index) => {
        if (index > 0) track.appendChild(el("span", "ie-chain__arrow", "→"));
        const node = el("div", "ie-chain__node" + (market ? " ie-chain__node--market" : ""));
        node.appendChild(el("span", null, "L" + (index + 1)));
        node.appendChild(el("b", null, level));
        track.appendChild(node);
      });
      card.appendChild(track);

      const note = market
        ? "市场侧从总部向二级至八级展开，用于定位企业法人与分支机构的层级归属。"
        : "政府侧从中央向省、市、县、乡、村展开，用于定位机关法人的行政层级。";
      card.appendChild(el("p", "ie-chain__note", note));
      dom.board.appendChild(card);
    });

    const meta = el("p", "ie-chain__note");
    meta.textContent = "当前页签为「" + dataset.sheet + "」，共 " + data.chains.length + " 条层级链。";
    dom.board.appendChild(meta);
  }

  /* ------------------------------------------------------------------ states */
  function renderFatal(error) {
    hideStageViews();
    dom.loading.hidden = true;
    const box = el("div", "ie-state");
    box.innerHTML =
      '<span class="ie-state__icon"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="M24 7 43 40H5L24 7Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M24 19v9" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="24" cy="34" r="1.6" fill="currentColor"/></svg></span>' +
      "<h3>信息实体库暂不可用</h3>" +
      "<p>" + escapeHtml(error.message || "无法读取数据源。") + "</p>" +
      "<code>python scripts/import_info_entity.py</code>";
    dom.stage.appendChild(box);
    dom.workTitle.textContent = "信息实体库";
    dom.workDesc.textContent = "运行导入脚本后刷新页面即可读取九类本体资产。";
    dom.workEyebrow.textContent = "ENTITY REPOSITORY";
    dom.workCount.innerHTML = "<b>–</b><span>条</span>";
    dom.workMode.textContent = "—";
    dom.workFoot.textContent = "数据源未就绪";
    dom.sourceText.textContent = "数据源未就绪，请先运行导入脚本";
    dom.rail.innerHTML = "";
  }

  function renderError(error) {
    hideStageViews();
    dom.loading.hidden = true;
    const box = el("div", "ie-state");
    box.innerHTML =
      '<span class="ie-state__icon"><svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="17" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M24 15v11" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="24" cy="33" r="1.6" fill="currentColor"/></svg></span>' +
      "<h3>数据读取失败</h3>" +
      "<p>" + escapeHtml(error.message || "请稍后重试。") + "</p>";
    dom.stage.appendChild(box);
  }
})();
