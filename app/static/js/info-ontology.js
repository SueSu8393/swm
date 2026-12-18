/* =============================================================================
   info-ontology.js — 社会世界模型词表浏览器
   数据源：GET /api/info-ontology（scripts/import_vocab.py 生成的层级 JSON）
   ========================================================================== */

(function () {
  "use strict";

  var page = document.querySelector('[data-page="info-ontology"]');
  if (!page) return;

  var API_URL = "/api/info-ontology";
  var LEVEL_TOTAL = 13;
  var PLACEHOLDERS = { "—": 1, "-": 1, "－": 1, "–": 1, "——": 1 };

  var state = {
    doc: null,
    root: null,
    nodes: [],
    byId: new Map(),
    nameIndex: new Map(),
    selectedId: null,
    expanded: new Set(),
    searchTerm: "",
    searchHits: [],
    view: "tree",
    leaves: [],
    pathFilter: "",
    pathPage: 1,
    pathSize: 30,
    ready: false,
  };

  var els = {
    status: document.getElementById("vocab-status"),
    tree: document.getElementById("vocab-tree"),
    detail: document.getElementById("vocab-detail"),
    search: document.getElementById("vocab-search"),
    treeHint: document.getElementById("tree-hint"),
    copyPath: document.getElementById("btn-copy-path"),
    treeView: document.getElementById("view-tree"),
    pathsView: document.getElementById("view-paths"),
    tabs: Array.prototype.slice.call(document.querySelectorAll("[data-view]")),
    pathTableBody: document.getElementById("path-tbody"),
    pathSearch: document.getElementById("path-search"),
    pathCount: document.getElementById("path-count"),
    pathRange: document.getElementById("path-range"),
    pathPageEl: document.getElementById("path-page"),
    pathPrev: document.getElementById("path-prev"),
    pathNext: document.getElementById("path-next"),
    pathSize: document.getElementById("path-size"),
    exportCsv: document.getElementById("btn-export-csv"),
    branchCards: Array.prototype.slice.call(document.querySelectorAll("[data-branch-id]")),
    treeActionExpand: document.querySelector('[data-tree-action="expand2"]'),
    treeActionCollapse: document.querySelector('[data-tree-action="collapse"]'),
  };

  /* ---------------------------------------------------------------------------
     工具
     ------------------------------------------------------------------------- */
  function pad2(value) {
    return String(value).padStart(2, "0");
  }

  function bandOf(node) {
    if (node.level <= 3) return "a";
    if (node.level <= 7) return "b";
    if (node.level <= 10) return "c";
    return "d";
  }

  function isPlaceholder(node) {
    return Object.prototype.hasOwnProperty.call(PLACEHOLDERS, node.name);
  }

  function displayName(node) {
    return isPlaceholder(node) ? "未命名分组" : node.name;
  }

  function pathText(node, separator) {
    return node._path.map(function (item) {
      return item.name;
    }).join(separator || " / ");
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function highlight(text, query) {
    if (!query) return escapeHtml(text);
    var source = String(text);
    var needle = String(query);
    var lowerSource = source.toLowerCase();
    var lowerNeedle = needle.toLowerCase();
    var result = "";
    var cursor = 0;
    var hit = lowerSource.indexOf(lowerNeedle, cursor);

    while (hit !== -1) {
      result += escapeHtml(source.slice(cursor, hit));
      result += "<mark>" + escapeHtml(source.slice(hit, hit + needle.length)) + "</mark>";
      cursor = hit + needle.length;
      hit = lowerSource.indexOf(lowerNeedle, cursor);
    }

    return result + escapeHtml(source.slice(cursor));
  }

  function debounce(fn, wait) {
    var timer = null;
    return function () {
      var args = arguments;
      var context = this;
      clearTimeout(timer);
      timer = setTimeout(function () {
        fn.apply(context, args);
      }, wait);
    };
  }

  function setStatus(text, isError) {
    if (!els.status) return;
    els.status.classList.toggle("is-error", Boolean(isError));
    var pulse = els.status.querySelector(".vocab-viewbar__pulse");
    if (pulse) {
      els.status.replaceChildren(pulse, document.createTextNode(" " + text));
    } else {
      els.status.textContent = text;
    }
  }

  /* ---------------------------------------------------------------------------
     数据装载
     ------------------------------------------------------------------------- */
  function hydrate(doc) {
    state.doc = doc;
    state.root = doc.root;
    state.nodes = [];
    state.byId = new Map();
    state.nameIndex = new Map();
    state.leaves = [];

    flatten(state.root, null, []);
    computeSubtree(state.root);
    indexNames();

    state.ready = true;

    var meta = doc.meta || {};
    setStatus(
      "已载入 " + (meta.node_total || state.nodes.length).toLocaleString("zh-CN") +
        " 个节点 · " + (meta.unique_paths || state.leaves.length).toLocaleString("zh-CN") +
        " 条路径 · " + (meta.level_count || LEVEL_TOTAL) + " 层"
    );

    state.expanded.add(state.root.id);
    state.root.children.forEach(function (branch) {
      state.expanded.add(branch.id);
    });

    var initial = parseHash();
    if (initial && state.byId.has(initial)) {
      selectNode(initial, { scroll: false, focus: false });
    } else {
      selectNode(state.root.id, { scroll: false, focus: false });
    }

    renderTree();
    if (state.view === "paths") renderPathTable();
  }

  function flatten(node, parent, ancestors) {
    node._parent = parent;
    node._depth = parent ? parent._depth + 1 : 0;
    node._path = ancestors.concat(node);
    node._pathText = node._path.map(function (item) {
      return item.name;
    }).join(" / ");
    state.nodes.push(node);
    state.byId.set(node.id, node);
    node.children.forEach(function (child) {
      flatten(child, node, node._path);
    });
  }

  function computeSubtree(node) {
    if (!node.children.length) {
      node._descendants = 0;
      node._leafPaths = 1;
      state.leaves.push(node);
      return 1;
    }
    var leaves = 0;
    var descendants = 0;
    node.children.forEach(function (child) {
      leaves += computeSubtree(child);
      descendants += 1 + child._descendants;
    });
    node._leafPaths = leaves;
    node._descendants = descendants;
    return leaves;
  }

  function indexNames() {
    state.nodes.forEach(function (node) {
      var arr = state.nameIndex.get(node.name);
      if (arr) {
        arr.push(node);
      } else {
        state.nameIndex.set(node.name, [node]);
      }
    });
  }

  function parseHash() {
    var match = (window.location.hash || "").match(/^#n(\d+)$/);
    return match ? Number(match[1]) : null;
  }

  function loadData() {
    setStatus("正在载入词表…");
    els.tree.innerHTML =
      '<div class="vocab-tree__skeleton" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span></div>' +
      '<p class="vocab-tree__loading">正在构建词表树…</p>';

    fetch(API_URL, { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) {
          throw new Error("HTTP " + response.status);
        }
        return response.json();
      })
      .then(function (doc) {
        if (!doc || !doc.root) {
          throw new Error("返回数据缺少 root");
        }
        hydrate(doc);
      })
      .catch(function (error) {
        showLoadError(error);
      });
  }

  function showLoadError(error) {
    state.ready = false;
    setStatus("词表载入失败：" + error.message, true);
    els.tree.innerHTML =
      '<div class="tree-search__empty">' +
      "词表数据载入失败。<br>" +
      escapeHtml(error.message) +
      '<br><br><button type="button" class="vocab-mini" id="retry-load">重新载入</button>' +
      "</div>";
    var retry = document.getElementById("retry-load");
    if (retry) retry.addEventListener("click", loadData);
    els.detail.innerHTML =
      '<div class="vocab-detail__empty"><h3>暂时无法读取词表</h3>' +
      "<p>请确认服务已启动，并已运行 <code>python scripts/import_vocab.py</code> 生成词表数据。</p></div>";
  }

  /* ---------------------------------------------------------------------------
     树
     ------------------------------------------------------------------------- */
  function renderTree() {
    if (!state.ready) return;

    var term = state.searchTerm.trim();
    if (term) {
      renderSearch(term);
      return;
    }

    var fragment = document.createDocumentFragment();
    (function walk(node) {
      fragment.appendChild(createTreeRow(node));
      if (state.expanded.has(node.id) && node.children.length) {
        node.children.forEach(walk);
      }
    })(state.root);

    els.tree.replaceChildren(fragment);
    els.treeHint.textContent =
      state.expanded.size > 1 ? "已展开 " + (state.expanded.size - 1) + " 个分组" : "点击节点展开或查看";
    scrollSelectedIntoView();
  }

  function createTreeRow(node) {
    var row = document.createElement("button");
    row.type = "button";
    row.className = "tree-node lvl-" + bandOf(node) + (state.selectedId === node.id ? " is-selected" : "") +
      (isPlaceholder(node) ? " is-placeholder" : "");
    row.dataset.nodeId = String(node.id);
    row.style.setProperty("--depth", String(node._depth));
    row.setAttribute("role", "treeitem");
    row.setAttribute("aria-level", String(node.level));
    row.setAttribute("aria-selected", state.selectedId === node.id ? "true" : "false");
    if (node.children.length) {
      row.setAttribute("aria-expanded", state.expanded.has(node.id) ? "true" : "false");
    }

    var caret = document.createElement("span");
    caret.className = "tree-node__caret" + (node.children.length ? "" : " is-leaf");
    caret.setAttribute("aria-hidden", "true");

    var level = document.createElement("span");
    level.className = "tree-node__level";
    level.textContent = "L" + pad2(node.level);

    var name = document.createElement("span");
    name.className = "tree-node__name";
    name.textContent = displayName(node);
    name.title = node.note ? displayName(node) + "（含注解）" : displayName(node);

    row.appendChild(caret);
    row.appendChild(level);
    row.appendChild(name);

    if (node.note) {
      var note = document.createElement("span");
      note.className = "tree-node__note";
      note.title = node.note.slice(0, 200);
      row.appendChild(note);
    }

    if (node.children.length) {
      var count = document.createElement("span");
      count.className = "tree-node__count";
      count.textContent = String(node.children.length);
      row.appendChild(count);
    }

    row.addEventListener("click", function (event) {
      if (event.target && event.target.closest(".tree-node__caret")) {
        toggleNode(node.id);
        return;
      }
      var wasExpanded = state.expanded.has(node.id);
      selectNode(node.id, { scroll: false, focus: false });
      if (node.children.length && !wasExpanded) {
        state.expanded.add(node.id);
        renderTree();
      }
    });

    return row;
  }

  function toggleNode(id) {
    var node = state.byId.get(id);
    if (!node || !node.children.length) return;
    if (state.expanded.has(id)) {
      state.expanded.delete(id);
    } else {
      state.expanded.add(id);
    }
    renderTree();
  }

  function focusRow(id) {
    var row = els.tree.querySelector('[data-node-id="' + id + '"]');
    if (row) row.focus();
  }

  function handleTreeKeydown(event) {
    var row = event.target.closest ? event.target.closest(".tree-node") : null;
    if (!row) return;
    var rows = Array.prototype.slice.call(els.tree.querySelectorAll(".tree-node"));
    var index = rows.indexOf(row);
    var node = state.byId.get(Number(row.dataset.nodeId));
    if (!node) return;

    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (rows[index + 1]) rows[index + 1].focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (rows[index - 1]) rows[index - 1].focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      if (rows[0]) rows[0].focus();
    } else if (event.key === "End") {
      event.preventDefault();
      if (rows.length) rows[rows.length - 1].focus();
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      if (!node.children.length) return;
      if (!state.expanded.has(node.id)) {
        state.expanded.add(node.id);
        renderTree();
        focusRow(node.id);
      } else if (rows[index + 1]) {
        rows[index + 1].focus();
      }
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (state.expanded.has(node.id)) {
        state.expanded.delete(node.id);
        renderTree();
        focusRow(node.id);
      } else if (node._parent) {
        focusRow(node._parent.id);
      }
    }
  }

  function expandBranch(id) {
    var node = state.byId.get(id);
    if (!node) return;
    var chain = [];
    var cursor = node;
    while (cursor) {
      chain.push(cursor);
      cursor = cursor._parent;
    }
    chain.reverse().forEach(function (item) {
      if (item.children.length) state.expanded.add(item.id);
    });
    selectNode(id, { scroll: true, focus: false });
    var workspace = document.getElementById("view-tree");
    if (workspace) {
      var rect = workspace.getBoundingClientRect();
      if (rect.top < 0 || rect.top > window.innerHeight * 0.6) {
        workspace.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }

  function expandTwoLevels() {
    if (!state.ready) return;
    state.expanded.add(state.root.id);
    state.root.children.forEach(function (branch) {
      state.expanded.add(branch.id);
    });
    state.searchTerm = "";
    if (els.search) els.search.value = "";
    renderTree();
  }

  function collapseAll() {
    if (!state.ready) return;
    state.expanded.clear();
    state.searchTerm = "";
    if (els.search) els.search.value = "";
    renderTree();
  }

  function scrollRowIntoView(row) {
    if (!row || !els.tree) return;
    var container = els.tree;
    var containerRect = container.getBoundingClientRect();
    var rowRect = row.getBoundingClientRect();
    if (rowRect.top >= containerRect.top && rowRect.bottom <= containerRect.bottom) {
      return;
    }
    var padding = (container.clientHeight - rowRect.height) / 2;
    container.scrollTop += rowRect.top - containerRect.top - padding;
  }

  function scrollSelectedIntoView() {
    if (!state.selectedId) return;
    var row = els.tree.querySelector('[data-node-id="' + state.selectedId + '"]');
    scrollRowIntoView(row);
  }

  /* ---------------------------------------------------------------------------
     搜索
     ------------------------------------------------------------------------- */
  function runSearch(term) {
    var query = term.trim().toLowerCase();
    if (!query) {
      state.searchHits = [];
      renderTree();
      return;
    }

    var hits = [];
    state.nodes.forEach(function (node) {
      var name = node.name.toLowerCase();
      var note = (node.note || "").toLowerCase();
      var path = node._pathText.toLowerCase();
      var score = -1;
      if (name === query) score = 0;
      else if (name.indexOf(query) === 0) score = 1;
      else if (name.indexOf(query) !== -1) score = 2;
      else if (note.indexOf(query) !== -1) score = 3;
      else if (path.indexOf(query) !== -1) score = 4;
      if (score >= 0) {
        hits.push({ node: node, score: score });
      }
    });

    hits.sort(function (a, b) {
      if (a.score !== b.score) return a.score - b.score;
      if (a.node.level !== b.node.level) return a.node.level - b.node.level;
      return a.node.name.length - b.node.name.length;
    });

    state.searchHits = hits.slice(0, 300).map(function (hit) {
      return hit.node;
    });
    state.searchTotal = hits.length;
    renderSearch(term);
  }

  function renderSearch(term) {
    var fragment = document.createDocumentFragment();

    var meta = document.createElement("p");
    meta.className = "tree-search__meta";
    var total = typeof state.searchTotal === "number" ? state.searchTotal : state.searchHits.length;
    meta.textContent = "命中 " + total.toLocaleString("zh-CN") + " 项" +
      (total > state.searchHits.length ? " · 显示前 " + state.searchHits.length + " 项" : "");
    fragment.appendChild(meta);

    if (!state.searchHits.length) {
      var empty = document.createElement("div");
      empty.className = "tree-search__empty";
      empty.innerHTML = "没有找到包含「" + escapeHtml(term.trim()) + "」的词条。<br>试试更短的关键词，或检查层级路径。";
      fragment.appendChild(empty);
      els.tree.replaceChildren(fragment);
      return;
    }

    state.searchHits.forEach(function (node) {
      var hit = document.createElement("button");
      hit.type = "button";
      hit.className = "search-hit";
      hit.dataset.nodeId = String(node.id);

      var level = document.createElement("span");
      level.className = "search-hit__level lvl-" + bandOf(node);
      level.textContent = "L" + pad2(node.level);

      var body = document.createElement("span");
      body.className = "search-hit__body";

      var name = document.createElement("span");
      name.className = "search-hit__name";
      name.innerHTML = highlight(displayName(node), term.trim());

      var path = document.createElement("span");
      path.className = "search-hit__path";
      path.innerHTML = highlight(node._pathText, term.trim());

      body.appendChild(name);
      body.appendChild(path);
      hit.appendChild(level);
      hit.appendChild(body);

      hit.addEventListener("click", function () {
        state.searchTerm = "";
        if (els.search) els.search.value = "";
        expandBranch(node.id);
      });

      fragment.appendChild(hit);
    });

    els.tree.replaceChildren(fragment);
    els.treeHint.textContent = "搜索结果";
  }

  /* ---------------------------------------------------------------------------
     词条详情
     ------------------------------------------------------------------------- */
  function selectNode(id, options) {
    var node = state.byId.get(id);
    if (!node) return;
    var opts = options || {};
    state.selectedId = id;

    state.searchTerm = "";
    if (els.search) els.search.value = "";

    var cursor = node._parent;
    while (cursor) {
      state.expanded.add(cursor.id);
      cursor = cursor._parent;
    }

    if (state.view !== "tree") {
      setView("tree");
    }

    renderTree();
    renderDetail(node);

    if (els.copyPath) els.copyPath.disabled = false;

    if (window.location.hash !== "#n" + id) {
      history.replaceState(null, "", "#n" + id);
    }

    if (opts.scroll) {
      var workspace = document.getElementById("view-tree");
      if (workspace && workspace.getBoundingClientRect().top < 0) {
        workspace.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }

  function renderDetail(node) {
    var same = state.nameIndex.get(node.name) || [node];
    var others = same.filter(function (item) {
      return item.id !== node.id;
    });

    var html = [];
    html.push('<article class="term">');

    html.push('<header class="term__head">');
    html.push('<div class="term__eyebrow">');
    html.push('<span class="term__level lvl-' + bandOf(node) + '">L' + pad2(node.level) + " · 第" + node.level + "层</span>");
    html.push('<span class="term__code">' + escapeHtml(node.code || String(node.id)) + "</span>");
    html.push('<span class="term__row">源表第 ' + node.row + " 行</span>");
    html.push("</div>");
    html.push('<h3 class="term__name">' + escapeHtml(displayName(node)) + "</h3>");
    if (node.note) {
      html.push('<p class="term__note">' + escapeHtml(node.note) + "</p>");
    } else if (isPlaceholder(node)) {
      html.push('<p class="term__note">源表以「—」占位，表示该层未命名分组的聚合节点。</p>');
    }
    html.push("</header>");

    html.push('<nav class="term__path" aria-label="完整词表路径">');
    node._path.forEach(function (item, index) {
      if (index > 0) html.push('<span class="term-path__sep">/</span>');
      html.push(
        '<button type="button" class="term-path__item' + (item.id === node.id ? " is-current" : "") +
          '" data-path-id="' + item.id + '" title="' + escapeHtml(item.name) + '">' +
          escapeHtml(displayName(item)) + "</button>"
      );
    });
    html.push("</nav>");

    html.push('<dl class="term__metrics">');
    html.push(metric("直接子类", String(node.children.length), ""));
    html.push(metric("后代节点", node._descendants.toLocaleString("zh-CN"), ""));
    html.push(metric("叶子路径", node._leafPaths.toLocaleString("zh-CN"), ""));
    html.push(metric("同名分布", same.length.toLocaleString("zh-CN"), "处"));
    html.push("</dl>");

    html.push('<section class="term__section">');
    html.push('<div class="term__section-head"><h3>下级词条</h3><span>' + node.children.length + " 个</span></div>");
    if (node.children.length) {
      html.push('<div class="term-children">');
      node.children.forEach(function (child) {
        var badge = child.children.length ? child.children.length + " 子类" : "叶子";
        html.push(
          '<button type="button" class="term-child" data-child-id="' + child.id + '">' +
            '<span class="term-child__name">' + escapeHtml(displayName(child)) + "</span>" +
            '<span class="term-child__count">' + badge + "</span>" +
          "</button>"
        );
      });
      html.push("</div>");
    } else {
      html.push('<p class="term-leaf-note">该词条为叶子节点，共 ' + node._leafPaths + " 条完整路径以此为终点。</p>");
    }
    html.push("</section>");

    if (others.length) {
      html.push('<section class="term__section">');
      html.push(
        '<div class="term__section-head"><h3>同名词条</h3><span>共 ' + same.length + " 处 · 展示其他 " +
          Math.min(others.length, 8) + " 处</span></div>"
      );
      html.push('<div class="term-same">');
      others.slice(0, 8).forEach(function (item) {
        html.push(
          '<button type="button" class="term-same__item" data-same-id="' + item.id + '" title="' +
            escapeHtml(item._pathText) + '">' + escapeHtml(item._pathText) + "</button>"
        );
      });
      html.push("</div>");
      html.push("</section>");
    }

    html.push('<div class="term__actions">');
    html.push('<button type="button" class="vocab-mini" data-action="copy-node">复制完整路径</button>');
    html.push('<button type="button" class="vocab-mini" data-action="locate-paths">在路径总表中定位</button>');
    html.push("</div>");

    html.push("</article>");

    els.detail.innerHTML = html.join("");

    els.detail.querySelectorAll("[data-path-id]").forEach(function (button) {
      button.addEventListener("click", function () {
        selectNode(Number(button.dataset.pathId), { scroll: false, focus: false });
      });
    });

    els.detail.querySelectorAll("[data-child-id]").forEach(function (button) {
      button.addEventListener("click", function () {
        selectNode(Number(button.dataset.childId), { scroll: false, focus: false });
        var row = els.tree.querySelector('[data-node-id="' + button.dataset.childId + '"]');
        scrollRowIntoView(row);
      });
    });

    els.detail.querySelectorAll("[data-same-id]").forEach(function (button) {
      button.addEventListener("click", function () {
        expandBranch(Number(button.dataset.sameId));
      });
    });

    els.detail.querySelectorAll('[data-action="copy-node"]').forEach(function (button) {
      button.addEventListener("click", function () {
        copyText(pathText(node, " / "), button);
      });
    });

    els.detail.querySelectorAll('[data-action="locate-paths"]').forEach(function (button) {
      button.addEventListener("click", function () {
        if (els.pathSearch) els.pathSearch.value = node.name;
        state.pathFilter = node.name;
        state.pathPage = 1;
        setView("paths");
        focusPaths();
      });
    });
  }

  function metric(label, value, unit) {
    return (
      '<div class="term-metric"><dt>' + label + "</dt><dd>" + escapeHtml(value) +
      (unit ? "<em>" + escapeHtml(unit) + "</em>" : "") + "</dd></div>"
    );
  }

  function focusPaths() {
    if (els.pathsView) {
      var rect = els.pathsView.getBoundingClientRect();
      if (rect.top < 0 || rect.top > window.innerHeight * 0.5) {
        els.pathsView.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }

  function copyText(text, button) {
    var done = function () {
      if (!button) return;
      var original = button.textContent;
      button.textContent = "已复制";
      setTimeout(function () {
        button.textContent = original;
      }, 1400);
    };

    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done).catch(function () {
        fallbackCopy(text, done);
      });
    } else {
      fallbackCopy(text, done);
    }
  }

  function fallbackCopy(text, done) {
    var textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    try {
      document.execCommand("copy");
      done();
    } catch (err) {
      /* 忽略：浏览器不支持时保留选择文本能力 */
    }
    document.body.removeChild(textarea);
  }

  /* ---------------------------------------------------------------------------
     路径总表
     ------------------------------------------------------------------------- */
  function filteredLeaves() {
    var query = state.pathFilter.trim().toLowerCase();
    if (!query) return state.leaves;
    return state.leaves.filter(function (leaf) {
      return leaf._pathText.toLowerCase().indexOf(query) !== -1;
    });
  }

  function renderPathTable() {
    if (!state.ready) return;
    var rows = filteredLeaves();
    var total = rows.length;
    var pages = Math.max(1, Math.ceil(total / state.pathSize));
    if (state.pathPage > pages) state.pathPage = pages;
    if (state.pathPage < 1) state.pathPage = 1;

    var start = (state.pathPage - 1) * state.pathSize;
    var pageRows = rows.slice(start, start + state.pathSize);

    var fragment = document.createDocumentFragment();

    if (!pageRows.length) {
      var empty = document.createElement("tr");
      var cell = document.createElement("td");
      cell.colSpan = LEVEL_TOTAL + 2;
      cell.className = "vocab-table__empty";
      cell.textContent = state.pathFilter ? "没有匹配的路径，请调整筛选词。" : "暂无路径数据。";
      empty.appendChild(cell);
      fragment.appendChild(empty);
    } else {
      pageRows.forEach(function (leaf, index) {
        var tr = document.createElement("tr");
        tr.tabIndex = 0;
        tr.dataset.nodeId = String(leaf.id);
        tr.setAttribute("aria-label", "定位到 " + leaf._pathText);

        var idx = document.createElement("td");
        idx.className = "vocab-table__idx";
        idx.textContent = String(start + index + 1);
        tr.appendChild(idx);

        var rowCell = document.createElement("td");
        rowCell.className = "vocab-table__row";
        rowCell.textContent = String(leaf.row);
        tr.appendChild(rowCell);

        for (var level = 1; level <= LEVEL_TOTAL; level += 1) {
          var td = document.createElement("td");
          var item = leaf._path[level - 1];
          if (item) {
            td.textContent = item.name;
            td.classList.add("is-filled");
            td.title = item.name;
          }
          tr.appendChild(td);
        }

        var open = function () {
          selectNode(leaf.id, { scroll: false, focus: false });
          setView("tree");
          var row = els.tree.querySelector('[data-node-id="' + leaf.id + '"]');
          scrollRowIntoView(row);
        };

        tr.addEventListener("click", open);
        tr.addEventListener("keydown", function (event) {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            open();
          }
        });

        fragment.appendChild(tr);
      });
    }

    els.pathTableBody.replaceChildren(fragment);

    if (els.pathCount) {
      els.pathCount.textContent =
        "共 " + total.toLocaleString("zh-CN") + " 条路径" +
        (state.pathFilter ? "（筛选自 " + state.leaves.length.toLocaleString("zh-CN") + " 条）" : "");
    }
    if (els.pathRange) {
      els.pathRange.textContent = total
        ? "显示第 " + (start + 1).toLocaleString("zh-CN") + "–" + (start + pageRows.length).toLocaleString("zh-CN") + " 条"
        : "无结果";
    }
    if (els.pathPageEl) els.pathPageEl.textContent = state.pathPage + " / " + pages;
    if (els.pathPrev) els.pathPrev.disabled = state.pathPage <= 1;
    if (els.pathNext) els.pathNext.disabled = state.pathPage >= pages;
  }

  function exportCsv() {
    var rows = filteredLeaves();
    if (!rows.length) return;

    var lines = [];
    lines.push(["序号", "源表行"].concat(Array.from({ length: LEVEL_TOTAL }, function (_, i) {
      return "第" + (i + 1) + "层";
    })).join(","));

    rows.forEach(function (leaf, index) {
      var cells = [String(index + 1), String(leaf.row)];
      for (var level = 1; level <= LEVEL_TOTAL; level += 1) {
        var item = leaf._path[level - 1];
        cells.push(item ? csvCell(item.name) : "");
      }
      lines.push(cells.join(","));
    });

    var blob = new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = "社会世界模型词表-完整路径.csv";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(function () {
      URL.revokeObjectURL(url);
    }, 1200);
  }

  function csvCell(value) {
    var text = String(value);
    if (/[",\r\n]/.test(text)) {
      return '"' + text.replace(/"/g, '""') + '"';
    }
    return text;
  }

  /* ---------------------------------------------------------------------------
     视图切换
     ------------------------------------------------------------------------- */
  function setView(view) {
    state.view = view;
    if (els.treeView) els.treeView.hidden = view !== "tree";
    if (els.pathsView) els.pathsView.hidden = view !== "paths";
    els.tabs.forEach(function (tab) {
      var active = tab.getAttribute("data-view") === view;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    if (view === "paths") renderPathTable();
  }

  /* ---------------------------------------------------------------------------
     事件绑定
     ------------------------------------------------------------------------- */
  function bindEvents() {
    els.tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        setView(tab.getAttribute("data-view"));
      });
    });

    if (els.tree) els.tree.addEventListener("keydown", handleTreeKeydown);

    if (els.search) {
      var onSearch = debounce(function () {
        state.searchTerm = els.search.value;
        if (state.searchTerm.trim()) {
          runSearch(state.searchTerm);
        } else {
          renderTree();
        }
      }, 120);

      els.search.addEventListener("input", onSearch);
      els.search.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
          els.search.value = "";
          state.searchTerm = "";
          renderTree();
          els.search.blur();
        }
      });
    }

    document.addEventListener("keydown", function (event) {
      var tag = (event.target && event.target.tagName) || "";
      var typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (event.target && event.target.isContentEditable);
      if (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        if (els.search) {
          setView("tree");
          els.search.focus();
          els.search.select();
        }
      }
    });

    els.branchCards.forEach(function (card) {
      card.addEventListener("click", function () {
        expandBranch(Number(card.getAttribute("data-branch-id")));
      });
    });

    if (els.treeActionExpand) els.treeActionExpand.addEventListener("click", expandTwoLevels);
    if (els.treeActionCollapse) els.treeActionCollapse.addEventListener("click", collapseAll);

    if (els.copyPath) {
      els.copyPath.addEventListener("click", function () {
        var node = state.byId.get(state.selectedId);
        if (!node) return;
        copyText(pathText(node, " / "), els.copyPath);
      });
    }

    if (els.pathSearch) {
      var onFilter = debounce(function () {
        state.pathFilter = els.pathSearch.value;
        state.pathPage = 1;
        renderPathTable();
      }, 120);
      els.pathSearch.addEventListener("input", onFilter);
    }

    if (els.pathSize) {
      els.pathSize.addEventListener("change", function () {
        state.pathSize = Number(els.pathSize.value) || 30;
        state.pathPage = 1;
        renderPathTable();
      });
    }

    if (els.pathPrev) {
      els.pathPrev.addEventListener("click", function () {
        state.pathPage -= 1;
        renderPathTable();
      });
    }

    if (els.pathNext) {
      els.pathNext.addEventListener("click", function () {
        state.pathPage += 1;
        renderPathTable();
      });
    }

    if (els.exportCsv) els.exportCsv.addEventListener("click", exportCsv);

    window.addEventListener("hashchange", function () {
      var id = parseHash();
      if (id && state.byId.has(id) && id !== state.selectedId) {
        selectNode(id, { scroll: false, focus: false });
      }
    });
  }

  /* ---------------------------------------------------------------------------
     启动
     ------------------------------------------------------------------------- */
  bindEvents();
  loadData();
})();
