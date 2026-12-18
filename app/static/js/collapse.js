/* ==========================================================================
   collapse.js — 模块页「知识内容」两级折叠
   --------------------------------------------------------------------------
   模块页（m01–m08）的正文顺序原本是「方法知识 → 工作台」。知识部分很长，
   会把工作台推到页面底部，因此做两层折叠：

   1. 整块知识收成一行入口，默认收起，工作台紧跟在下一屏；
   2. 展开整块后，各章节仍保持折叠，按需单独展开 / 收起。

   无脚本或脚本失效时，section 保持展开，内容照常可读；支持锚点自动展开、
   打印前全部展开、键盘操作与 aria-expanded 状态。
   ========================================================================== */
(() => {
  const sections = Array.from(document.querySelectorAll('section[data-collapse]'));
  if (!sections.length) return;

  const BODY_ID = 'knowledge-group-body';
  const GROUP_TEXT = { collapsed: '展开知识', expanded: '收起知识' };
  const CHAPTER_TEXT = { collapsed: '展开内容', expanded: '收起内容' };

  /* ------------------------------------------------------------------ 工具 */
  function createButton(text, className) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    if (text) button.textContent = text;
    return button;
  }

  /** 取 section 头部的小标题与主标题，作为章节条文案 */
  function readHeading(section) {
    const head = section.querySelector(':scope > header') || section.querySelector('header');
    if (!head) return { eyebrow: '', title: '' };

    const clean = (node, fallback) =>
      (node ? node.textContent : '').replace(/\s+/g, ' ').trim() || fallback;

    return {
      eyebrow: clean(head.querySelector('.eyebrow'), ''),
      title: clean(head.querySelector('h2') || head.querySelector('h3'), section.id || '知识内容'),
    };
  }

  /* ------------------------------------------------------- 外层：整块知识 */
  const group = document.createElement('div');
  group.className = 'knowledge-group is-collapsed';
  group.dataset.knowledgeGroup = '';

  const bar = document.createElement('div');
  bar.className = 'knowledge-group__bar';

  const label = document.createElement('div');
  label.className = 'knowledge-group__label';

  const eyebrow = document.createElement('p');
  eyebrow.className = 'knowledge-group__eyebrow';
  eyebrow.textContent = `KNOWLEDGE · ${sections.length} CHAPTERS`;

  const titleRow = document.createElement('p');
  titleRow.className = 'knowledge-group__title-row';
  const title = document.createElement('strong');
  title.className = 'knowledge-group__title';
  title.textContent = '知识内容';
  const hint = document.createElement('span');
  hint.className = 'knowledge-group__hint';
  hint.textContent = '默认折叠，按章节展开';
  titleRow.append(title, hint);
  label.append(eyebrow, titleRow);

  const actions = document.createElement('div');
  actions.className = 'knowledge-group__actions';

  const openAllBtn = createButton('全部展开', 'knowledge-group__btn knowledge-group__btn--chapters');
  const closeAllBtn = createButton('全部收起', 'knowledge-group__btn knowledge-group__btn--chapters');

  const groupToggle = createButton('', 'collapse-bar__toggle knowledge-group__toggle');
  groupToggle.setAttribute('aria-controls', BODY_ID);
  const groupToggleText = document.createElement('span');
  groupToggleText.className = 'collapse-bar__toggle-text';
  const groupChev = document.createElement('span');
  groupChev.className = 'collapse-bar__chev';
  groupChev.setAttribute('aria-hidden', 'true');
  groupToggle.append(groupToggleText, groupChev);

  actions.append(openAllBtn, closeAllBtn, groupToggle);
  bar.append(label, actions);

  const body = document.createElement('div');
  body.className = 'knowledge-group__body';
  body.id = BODY_ID;

  group.append(bar, body);
  sections[0].parentNode.insertBefore(group, sections[0]);
  // 把所有知识 section 收进组内（保持原有先后顺序），工作台因此紧贴整组之后
  sections.forEach((section) => body.append(section));

  /** 切换整块知识的展开状态 */
  function setGroupExpanded(expanded) {
    group.classList.toggle('is-collapsed', !expanded);
    group.dataset.collapsedState = expanded ? 'open' : 'closed';
    groupToggle.setAttribute('aria-expanded', String(expanded));
    groupToggle.setAttribute('aria-label', expanded ? '收起知识内容' : '展开知识内容');
    groupToggleText.textContent = expanded ? GROUP_TEXT.expanded : GROUP_TEXT.collapsed;
  }

  /* ------------------------------------------------------------- 章节折叠 */
  function setChapterExpanded(section, expanded) {
    const toggle = section.querySelector('.collapse-bar__toggle');
    section.classList.toggle('is-collapsed', !expanded);
    section.dataset.collapseState = expanded ? 'open' : 'closed';
    if (!toggle) return;

    toggle.setAttribute('aria-expanded', String(expanded));
    const text = toggle.querySelector('.collapse-bar__toggle-text');
    if (text) text.textContent = expanded ? CHAPTER_TEXT.expanded : CHAPTER_TEXT.collapsed;

    const name = section.querySelector('.collapse-bar__title');
    toggle.setAttribute(
      'aria-label',
      `${expanded ? '收起' : '展开'}「${name ? name.textContent : section.id}」`
    );
  }

  function buildChapterBar(section, index) {
    const chapterBar = document.createElement('div');
    chapterBar.className = 'collapse-bar';

    const chapterLabel = document.createElement('div');
    chapterLabel.className = 'collapse-bar__label';

    const heading = readHeading(section);
    const chapterTitle = document.createElement('h2');
    chapterTitle.className = 'collapse-bar__title';
    chapterTitle.textContent = heading.title;
    chapterLabel.append(chapterTitle);

    const meta = document.createElement('div');
    meta.className = 'collapse-bar__meta';

    const chapterEyebrow = document.createElement('span');
    chapterEyebrow.className = 'collapse-bar__eyebrow';
    chapterEyebrow.textContent =
      heading.eyebrow || `${String(index + 1).padStart(2, '0')} · CHAPTER`;

    const toggle = createButton('', 'collapse-bar__toggle');
    toggle.setAttribute('aria-controls', section.id);
    const toggleText = document.createElement('span');
    toggleText.className = 'collapse-bar__toggle-text';
    const chev = document.createElement('span');
    chev.className = 'collapse-bar__chev';
    chev.setAttribute('aria-hidden', 'true');
    toggle.append(toggleText, chev);

    meta.append(chapterEyebrow, toggle);
    chapterBar.append(chapterLabel, meta);
    section.prepend(chapterBar);

    toggle.addEventListener('click', (event) => {
      event.preventDefault();
      setChapterExpanded(section, section.classList.contains('is-collapsed'));
    });

    // 整条章节条都可点击，命中按钮时交给按钮处理
    chapterBar.addEventListener('click', (event) => {
      if (event.target.closest('button')) return;
      setChapterExpanded(section, section.classList.contains('is-collapsed'));
    });

    setChapterExpanded(section, false);
  }

  /* --------------------------------------------------------------- 交互 */
  groupToggle.addEventListener('click', (event) => {
    event.preventDefault();
    setGroupExpanded(group.classList.contains('is-collapsed'));
  });

  openAllBtn.addEventListener('click', () => {
    setGroupExpanded(true);
    sections.forEach((section) => setChapterExpanded(section, true));
  });

  closeAllBtn.addEventListener('click', () => {
    sections.forEach((section) => setChapterExpanded(section, false));
  });

  /** 锚点命中知识章节时，先展开整块知识，再展开对应章节 */
  function expandForHash() {
    const id = decodeURIComponent((window.location.hash || '').replace(/^#/, ''));
    if (!id) return;
    const target = document.getElementById(id);
    if (!target) return;
    const section = target.closest('section[data-collapse]');
    if (!section) return;
    setGroupExpanded(true);
    setChapterExpanded(section, true);
  }

  /* --------------------------------------------------------------- 初始化 */
  sections.forEach(buildChapterBar);
  setGroupExpanded(false);

  window.addEventListener('hashchange', expandForHash);
  expandForHash();

  window.addEventListener('beforeprint', () => {
    setGroupExpanded(true);
    sections.forEach((section) => setChapterExpanded(section, true));
  });

  window.SWM_COLLAPSE = {
    openGroup: () => setGroupExpanded(true),
    closeGroup: () => setGroupExpanded(false),
    openAll: () => {
      setGroupExpanded(true);
      sections.forEach((section) => setChapterExpanded(section, true));
    },
    closeAll: () => {
      sections.forEach((section) => setChapterExpanded(section, false));
      setGroupExpanded(false);
    },
  };
})();
