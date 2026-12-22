/* ==========================================================================
   SWM 全局智能体 · 模块感知、独立记忆、悬浮入口与流式对话
   ========================================================================== */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = (value) =>
    String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');

  const SPARK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.4c.6 5.2 3.1 7.7 8.3 8.3-5.2.6-7.7 3.1-8.3 8.3-.6-5.2-3.1-7.7-8.3-8.3 5.2-.6 7.7-3.1 8.3-8.3Z" fill="currentColor"/></svg>';
  const VISITOR_KEY = 'swm.global-agent.visitor.v1';
  const ORB_KEY = 'swm.global-agent.orb.v1';

  const state = {
    root: null,
    orb: null,
    panel: null,
    input: null,
    messages: [],
    meta: null,
    metaPath: '',
    metaStale: true,
    visitorId: '',
    sending: false,
    pendingStage: '',
    loaded: false,
    opening: null,
    drag: null,
    suppressClick: false,
    config: null,
    settingsOpen: false,
  };

  function getVisitorId() {
    let value = '';
    try {
      value = localStorage.getItem(VISITOR_KEY) || '';
    } catch {
      value = '';
    }
    if (!/^[A-Za-z0-9_-]{8,64}$/.test(value)) {
      if (window.crypto?.randomUUID) value = window.crypto.randomUUID();
      else value = `visitor-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
      try {
        localStorage.setItem(VISITOR_KEY, value);
      } catch {
        /* localStorage 不可用时仅本次页面内存内保持同一标识 */
      }
    }
    return value;
  }

  function designProjectId() {
    try {
      return window.SWMDesignStudio?.projectId || null;
    } catch {
      return null;
    }
  }

  function currentOntologyId() {
    try {
      const current = window.SwmOntology?.current?.();
      return current && current.id ? current.id : null;
    } catch {
      return null;
    }
  }

  async function api(url, options = {}) {
    const opts = { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } };
    if (opts.body && typeof opts.body !== 'string') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(url, opts);
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) {
      let detail = data?.detail;
      if (Array.isArray(detail)) detail = detail.map((item) => item.msg || '请求内容不合法').join('；');
      else if (detail && typeof detail === 'object') detail = detail.message || JSON.stringify(detail);
      throw new Error(detail || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  // ------------------------------------------------------------------------
  // Markdown（先转义再生成有限的标签，不执行任何模型返回的 HTML）
  // ------------------------------------------------------------------------
  function inlineMarkdown(raw) {
    return raw
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code>$1</code>');
  }

  function renderMarkdown(raw) {
    const lines = String(raw || '').replace(/\r\n/g, '\n').split('\n');
    let html = '';
    let paragraph = [];
    let listType = null;
    const closeParagraph = () => {
      if (paragraph.length) {
        html += `<p>${paragraph.map((line) => inlineMarkdown(esc(line))).join('<br>')}</p>`;
        paragraph = [];
      }
    };
    const closeList = () => {
      if (listType) {
        html += `</${listType}>`;
        listType = null;
      }
    };
    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index];
      if (!line.trim()) {
        closeParagraph();
        closeList();
        continue;
      }
      // 轻量 Markdown 表格：| 表头 | ... | + |---|...| + 若干数据行
      if (
        /^\s*\|.*\|\s*$/.test(line) &&
        index + 1 < lines.length &&
        /^\s*\|[\s:|-]+\|\s*$/.test(lines[index + 1])
      ) {
        closeParagraph();
        closeList();
        const splitRow = (row) =>
          row
            .trim()
            .replace(/^\|/, '')
            .replace(/\|$/, '')
            .split('|')
            .map((cell) => inlineMarkdown(esc(cell.trim())));
        const headers = splitRow(line);
        let table = '<div class="ga-tablewrap"><table><thead><tr>';
        table += headers.map((cell) => `<th>${cell}</th>`).join('');
        table += '</tr></thead><tbody>';
        index += 2;
        while (index < lines.length && /^\s*\|.*\|\s*$/.test(lines[index])) {
          const cells = splitRow(lines[index]);
          table += `<tr>${headers.map((_, cellIndex) => `<td>${cells[cellIndex] || ''}</td>`).join('')}</tr>`;
          index += 1;
        }
        table += '</tbody></table></div>';
        html += table;
        index -= 1;
        continue;
      }
      let match;
      if ((match = line.match(/^\s{0,2}#{1,6}\s+(.+)$/))) {
        closeParagraph();
        closeList();
        html += `<span class="ga-md-h">${inlineMarkdown(esc(match[1]))}</span>`;
        continue;
      }
      if ((match = line.match(/^\s*[-*]\s+(.+)$/))) {
        closeParagraph();
        if (listType !== 'ul') {
          closeList();
          html += '<ul>';
          listType = 'ul';
        }
        html += `<li>${inlineMarkdown(esc(match[1]))}</li>`;
        continue;
      }
      if ((match = line.match(/^\s*\d+[.)、]\s+(.+)$/))) {
        closeParagraph();
        if (listType !== 'ol') {
          closeList();
          html += '<ol>';
          listType = 'ol';
        }
        html += `<li>${inlineMarkdown(esc(match[1]))}</li>`;
        continue;
      }
      closeList();
      paragraph.push(line);
    }
    closeParagraph();
    closeList();
    return html || '<p></p>';
  }

  // ------------------------------------------------------------------------
  // 元数据、模式与预设问题
  // ------------------------------------------------------------------------
  async function loadMeta(force = false) {
    const path = window.location.pathname;
    if (!force && state.meta && state.metaPath === path && !state.metaStale) return state.meta;
    const params = new URLSearchParams({ path });
    const projectId = designProjectId();
    if (projectId) params.set('project_id', projectId);
    const meta = await api(`/api/agent/meta?${params.toString()}`);
    state.meta = meta;
    state.metaPath = path;
    state.metaStale = false;
    applyMeta();
    return meta;
  }

  function applyMeta() {
    const meta = state.meta;
    if (!meta) return;
    const module = meta.module || {};
    const modelMode = meta.mode === 'model';
    $('#ga-sub').textContent = `当前：${module.title} · ${modelMode ? '模型模式' : '本地导览'}`;
    if (!state.panel?.classList.contains('is-skill-rich')) {
      $('#ga-context-text').textContent = `已进入「${module.title}」 · 切换模块后面板收起，返回时恢复本模块对话`;
      $('#ga-context-text').removeAttribute('title');
    }
    const mode = $('#ga-mode');
    mode.textContent = modelMode ? '模型就绪' : '本地导览';
    mode.dataset.mode = modelMode ? 'model' : 'guide';
    mode.title = modelMode ? `DeepSeek Harness · ${meta.model.model}` : '尚未配置模型；可点击右上角设置';
    const dot = $('#ga-orb-dot');
    dot.classList.toggle('is-guide', !modelMode);
    $('#ga-orb').title = `${meta.name} · ${module.title}`;
    $('#ga-orb').setAttribute('aria-label', `打开${meta.name}（${module.title}）`);
    $('#ga-orb-tip').textContent = `${meta.name} · ${module.title}`;
    const skillChip = $('#ga-skillchip');
    if (skillChip) {
      const skill = module.skill;
      if (skill && skill.active) {
        skillChip.hidden = false;
        $('#ga-skillchip-name').textContent = skill.display_name || skill.code || 'Skill';
        $('#ga-skillchip-desc').textContent = skill.subtitle || skill.name || '已启用';
        skillChip.title = `${skill.badge || skill.name || skill.code} 已启用：回答将按该 Skill 的方法组织。`;
      } else {
        skillChip.hidden = true;
        skillChip.removeAttribute('title');
      }
    }
    renderPresets();
    if (!state.messages.length) renderMessages();
  }

  function renderPresets() {
    // 本体库教程入口是静态按钮，与动态预设问题共用快捷行；只重绘预设列表，避免把教程入口冲掉。
    const wrap = $('#ga-preset-list') || $('#ga-presets');
    const presets = state.meta?.module?.presets || [];
    wrap.innerHTML = presets
      .map((prompt) => `<button type="button" class="ga-preset" data-ga-preset="${esc(prompt)}" title="${esc(prompt)}"${state.sending ? ' disabled' : ''}>${esc(prompt)}</button>`)
      .join('');
  }

  // ------------------------------------------------------------------------
  // 消息渲染
  // ------------------------------------------------------------------------
  function formatTime(value) {
    if (!value) return '';
    const text = String(value).replace('T', ' ');
    const match = text.match(/\d{1,2}:\d{2}/);
    return match ? match[0] : '';
  }

  function assistantMeta(msg) {
    const meta = msg.metadata || {};
    if (msg.pending) return state.pendingStage || '正在思考';
    if (meta.welcome) {
      const skill = state.meta?.module?.skill;
      return skill && skill.active
        ? `${skill.display_name || 'Skill'} · ${skill.subtitle || '已启用'}`
        : `${state.meta?.model?.label || 'SWM'} · 当前模块`;
    }
    if (msg.error || meta.mode === 'error') return '未能回答';
    if (meta.mode === 'skill') return 'doc-review-loop · 统一建模审阅模板';
    return meta.mode === 'guide' ? '本地导览 · 未调用模型' : `${meta.model || state.meta?.model?.model || '模型'} · ${meta.runtime || state.meta?.model?.label || 'DeepSeek Harness'}`;
  }

  function messageMarkup(msg) {
    const isUser = msg.role === 'user';
    const avatar = isUser ? '<span class="ga-msg__avatar">你</span>' : `<span class="ga-msg__avatar">${SPARK}</span>`;
    let content;
    if (msg.pending) {
      content = '<span class="ga-typing" aria-label="智能体正在思考"><i></i><i></i><i></i></span>';
    } else if (isUser) {
      content = esc(msg.content);
    } else {
      const note = msg.metadata?.welcome ? `<span class="ga-welcome-note">${SPARK} ${esc(state.meta?.module?.title || '当前模块')}</span>` : '';
      content = note + renderMarkdown(msg.content);
    }
    const time = msg.pending ? '' : formatTime(msg.created_at || msg.metadata?.created_at);
    const meta = `${assistantMeta(msg)}${time ? ` · ${time}` : ''}`;
    const skillBadge = !isUser && !msg.pending && msg.metadata?.skill
      ? `<span class="ga-msg__skill">SKILL · ${esc(msg.metadata.skill.display_name || msg.metadata.skill.code || '已启用')}</span>`
      : '';
    return `<div class="ga-msg ${isUser ? 'is-user' : 'is-assistant'}${msg.error ? ' is-error' : ''}">
      ${avatar}
      <div class="ga-msg__body">
        <div class="ga-bubble">${content}</div>
        <div class="ga-msg__meta">${skillBadge}<span>${esc(meta)}</span></div>
      </div>
    </div>`;
  }

  function renderLoading() {
    $('#ga-messages').innerHTML = `<div class="ga-msg is-assistant"><span class="ga-msg__avatar">${SPARK}</span><div class="ga-msg__body"><div class="ga-bubble"><span class="ga-typing"><i></i><i></i><i></i></span></div><div class="ga-msg__meta">正在读取本模块上下文</div></div></div>`;
  }

  function renderMessages() {
    const wrap = $('#ga-messages');
    if (!state.messages.length) {
      const meta = state.meta;
      if (!meta) {
        wrap.innerHTML = '';
        return;
      }
      const welcome = {
        role: 'assistant',
        content: meta.module?.welcome || '你好，我是 SWM 智能体。',
        metadata: { welcome: true },
      };
      wrap.innerHTML = messageMarkup(welcome);
      return;
    }
    wrap.innerHTML = state.messages.map(messageMarkup).join('');
  }

  // ------------------------------------------------------------------------
  // doc-review-loop：技能问答仍属于这个公共智能体，只是回答区域换成建模审阅模板。
  // 模板控制器在 ontology-skill.js 中，通过下面很窄的接口挂载/收起。
  // ------------------------------------------------------------------------
  function latestAssistantMessage() {
    for (let i = state.messages.length - 1; i >= 0; i -= 1) {
      if (state.messages[i].role === 'assistant' && !state.messages[i].pending) return state.messages[i];
    }
    return null;
  }

  function restoreAgentTemplate() {
    const skill = window.SwmOntologySkill;
    if (!skill || typeof skill.openFromAgent !== 'function') return false;
    // 面板已收起时不要复活 Skill 模板：is-skill-rich 会再次隐藏右下角悬浮入口。
    if (!state.root.classList.contains('is-open')) return false;
    const last = latestAssistantMessage();
    const template = last && !last.error ? last.metadata?.template : null;
    if (template && template.kind === 'doc-review-loop' && template.session) {
      return skill.openFromAgent(template.session, last.content || '');
    }
    if (typeof skill.isActive === 'function' && skill.isActive()) skill.hideFromAgent();
    return false;
  }

  function scrollBottom() {
    const wrap = $('#ga-messages');
    wrap.scrollTop = wrap.scrollHeight;
  }

  function autoResize() {
    const input = state.input;
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 112)}px`;
  }

  function updateSendButton() {
    const button = $('#ga-send');
    button.disabled = state.sending || !state.input.value.trim();
  }

  function setSending(value) {
    state.sending = value;
    state.input.disabled = value;
    updateSendButton();
    renderPresets();
  }

  // ------------------------------------------------------------------------
  // 打开 / 收起 / 历史
  // ------------------------------------------------------------------------
  async function openPanel() {
    state.root.classList.add('is-open');
    state.panel.setAttribute('aria-hidden', 'false');
    state.orb.setAttribute('aria-expanded', 'true');
    if (state.sending) {
      renderMessages();
      scrollBottom();
      return;
    }
    if (!state.messages.length) renderLoading();
    if (state.opening) {
      await state.opening;
      return;
    }
    state.opening = (async () => {
      try {
        await loadMeta();
        const params = new URLSearchParams({ visitor_id: state.visitorId, path: window.location.pathname });
        const projectId = designProjectId();
        if (projectId) params.set('project_id', projectId);
        const data = await api(`/api/agent/history?${params.toString()}`);
        if (!state.sending) state.messages = data.messages || [];
        state.loaded = true;
      } catch (error) {
        if (!state.messages.length) {
          state.messages = [{ role: 'assistant', error: true, content: `暂时无法读取本模块上下文：${error.message || '请稍后重试'}`, metadata: { mode: 'error' } }];
        }
      } finally {
        renderMessages();
        renderPresets();
        scrollBottom();
        if (!state.sending) restoreAgentTemplate();
      }
    })();
    await state.opening;
    state.opening = null;
    if (window.innerWidth > 700) window.setTimeout(() => state.input.focus({ preventScroll: true }), 80);
  }

  function closePanel() {
    state.root.classList.remove('is-open');
    state.panel.setAttribute('aria-hidden', 'true');
    state.orb.setAttribute('aria-expanded', 'false');
    // 收起面板时一并退出 doc-review-loop 等内嵌 Skill 模板；否则根部残留
    // is-skill-rich，.ga-orb 会保持 opacity:0 / pointer-events:none，入口再也点不开。
    window.SwmOntologySkill?.hideFromAgent?.();
    closeSettings();
  }

  function togglePanel() {
    if (state.root.classList.contains('is-open')) closePanel();
    else openPanel();
  }

  async function clearHistory() {
    if (state.sending) return;
    const title = state.meta?.module?.title || '当前模块';
    if (!window.confirm(`清空在「${title}」模块中的对话记忆吗？其他模块的对话不受影响。`)) return;
    try {
      const params = new URLSearchParams({ visitor_id: state.visitorId, path: window.location.pathname });
      await api(`/api/agent/history?${params.toString()}`, { method: 'DELETE' });
      state.messages = [];
      window.SwmOntologySkill?.hideFromAgent?.();
      renderMessages();
      scrollBottom();
    } catch (error) {
      state.messages.push({ role: 'assistant', error: true, content: `清空失败：${error.message || '请稍后重试'}`, metadata: { mode: 'error' } });
      renderMessages();
      scrollBottom();
    }
  }

  // ------------------------------------------------------------------------
  // 发送消息与 SSE 解析
  // ------------------------------------------------------------------------
  function parseSseBlock(block) {
    const data = block
      .split('\n')
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart())
      .join('\n');
    if (!data) return null;
    try {
      return JSON.parse(data);
    } catch {
      return null;
    }
  }

  async function sendMessage(rawText = null) {
    const text = String(rawText ?? state.input.value).trim();
    if (!text || state.sending) return;
    if (!state.root.classList.contains('is-open')) await openPanel();
    if (!state.meta) {
      try {
        await loadMeta();
      } catch {
        /* 即使元数据读取失败，仍可尝试发送，由服务端判定 */
      }
    }
    state.input.value = '';
    autoResize();
    // 新的提问先让位给普通会话中的“正在思考”；若回答的是 Skill 动作，
    // done 事件会带回 template，再把同一个面板展开成建模审阅模板。
    if (window.SwmOntologySkill?.isActive?.()) window.SwmOntologySkill.hideFromAgent();
    const now = new Date();
    const stamp = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`;
    const userMessage = { role: 'user', content: text, created_at: stamp, metadata: {} };
    const assistant = { role: 'assistant', content: '', pending: true, created_at: '', metadata: {} };
    state.messages.push(userMessage, assistant);
    state.pendingStage = '正在读取当前模块上下文';
    setSending(true);
    renderMessages();
    scrollBottom();
    try {
      const response = await fetch('/api/agent/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({
          visitor_id: state.visitorId,
          path: window.location.pathname,
          message: text,
          project_id: designProjectId(),
          ontology_id: currentOntologyId(),
        }),
      });
      if (!response.ok) {
        let detail = '';
        try {
          const problem = await response.json();
          detail = typeof problem.detail === 'string' ? problem.detail : '';
        } catch {
          detail = '';
        }
        throw new Error(detail || `请求失败（HTTP ${response.status}）`);
      }
      if (!response.body) throw new Error('浏览器不支持流式读取，请更换现代浏览器。');
      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let doneEvent = null;
      let failure = null;
      const consume = (block) => {
        const event = parseSseBlock(block);
        if (!event) return;
        if (event.type === 'stage') {
          state.pendingStage = event.message || '正在思考';
          renderMessages();
          scrollBottom();
        } else if (event.type === 'delta') {
          assistant.pending = false;
          assistant.content += event.delta || '';
          renderMessages();
          scrollBottom();
        } else if (event.type === 'done') {
          doneEvent = event;
          assistant.pending = false;
          if (event.reply) assistant.content = event.reply;
          assistant.created_at = event.created_at || stamp;
          assistant.metadata = { mode: event.mode, model: event.model, created_at: event.created_at };
          if (event.skill) assistant.metadata.skill = event.skill;
          if (event.template) assistant.metadata.template = event.template;
        } else if (event.type === 'error') {
          failure = new Error(event.message || '智能体暂时无法回答');
        }
      };
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary;
        while ((boundary = buffer.indexOf('\n\n')) >= 0) {
          consume(buffer.slice(0, boundary));
          buffer = buffer.slice(boundary + 2);
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) consume(buffer.trim());
      if (failure) throw failure;
      if (!doneEvent && !assistant.content) throw new Error('智能体没有返回可用内容');
      assistant.pending = false;
      assistant.error = false;
      if (!assistant.metadata.mode) assistant.metadata = { mode: state.meta?.mode || 'model', model: state.meta?.model?.model || '' };
      if (!assistant.created_at) assistant.created_at = stamp;
    } catch (error) {
      assistant.pending = false;
      assistant.error = true;
      assistant.content = `⚠️ ${error.message || '暂时无法回答，请稍后重试。'}`;
      assistant.metadata = { mode: 'error' };
      assistant.created_at = stamp;
    } finally {
      state.pendingStage = '';
      setSending(false);
      state.input.disabled = false;
      updateSendButton();
      renderMessages();
      scrollBottom();
      const template = !assistant.error ? assistant.metadata?.template : null;
      if (
        state.root.classList.contains('is-open')
        && template && template.kind === 'doc-review-loop' && template.session
        && window.SwmOntologySkill?.openFromAgent
      ) {
        window.SwmOntologySkill.openFromAgent(template.session, assistant.content || '');
      }
      state.input.focus({ preventScroll: true });
    }
  }

  // ------------------------------------------------------------------------
  // 模型设置（复用 /api/agent/config，与本体智能体共享）
  // ------------------------------------------------------------------------
  function setSettingsMessage(text, kind = '') {
    const node = $('#ga-settings-msg');
    node.textContent = text;
    node.classList.toggle('is-ok', kind === 'ok');
    node.classList.toggle('is-error', kind === 'error');
  }

  async function loadConfig() {
    const stateNode = $('#ga-config-state');
    stateNode.textContent = '读取中…';
    stateNode.classList.remove('is-ok');
    try {
      const cfg = await api('/api/agent/config');
      state.config = cfg;
      $('#ga-base-url').value = cfg.base_url || '';
      $('#ga-model').value = cfg.model || '';
      $('#ga-api-key').value = '';
      $('#ga-api-key').placeholder = cfg.has_key ? `已保存 ${cfg.key_hint}，留空保持不变` : 'sk-...';
      const ready = cfg.configured && cfg.runtime?.available;
      stateNode.textContent = !cfg.configured ? '未配置' : cfg.runtime?.available ? '已配置' : '运行时不可用';
      stateNode.classList.toggle('is-ok', Boolean(ready));
      setSettingsMessage(
        ready
          ? `当前 ${cfg.model} 已就绪。未配置时仍可使用本地导览。`
          : cfg.configured
            ? '已保存模型配置，但未找到 DeepSeek Harness 运行时。'
            : '尚未配置模型。填写后保存即可启用模型模式；未配置时使用本地导览。'
      );
    } catch (error) {
      stateNode.textContent = '读取失败';
      setSettingsMessage(error.message || '无法读取模型配置', 'error');
    }
  }

  async function saveSettings() {
    const baseUrl = $('#ga-base-url').value.trim();
    const model = $('#ga-model').value.trim();
    const apiKey = $('#ga-api-key').value.trim();
    if (!baseUrl || !model) {
      setSettingsMessage('请填写 Base URL 与模型 ID。', 'error');
      return;
    }
    const button = $('#ga-save');
    button.disabled = true;
    button.textContent = '保存中…';
    setSettingsMessage('正在保存设置…');
    try {
      const cfg = await api('/api/agent/config', { method: 'PUT', body: { base_url: baseUrl, model, api_key: apiKey } });
      state.config = cfg;
      $('#ga-api-key').value = '';
      $('#ga-api-key').placeholder = cfg.has_key ? `已保存 ${cfg.key_hint}，留空保持不变` : 'sk-...';
      const ready = cfg.configured && cfg.runtime?.available;
      $('#ga-config-state').textContent = !cfg.configured ? '未配置' : cfg.runtime?.available ? '已配置' : '运行时不可用';
      $('#ga-config-state').classList.toggle('is-ok', Boolean(ready));
      setSettingsMessage(ready ? `设置已保存，模型 ${cfg.model} 已就绪。后续提问将使用模型模式。` : '设置已保存，但运行时当前不可用，将继续使用本地导览。', ready ? 'ok' : 'error');
      state.metaStale = true;
      state.meta = null;
      await loadMeta(true);
    } catch (error) {
      setSettingsMessage(error.message || '保存失败，请检查配置后重试。', 'error');
    } finally {
      button.disabled = false;
      button.textContent = '保存设置';
    }
  }

  async function testConnection() {
    const button = $('#ga-test');
    button.disabled = true;
    button.textContent = '测试中…';
    setSettingsMessage('正在通过 DeepSeek Harness 发送一次极短请求，可能需要几秒…');
    try {
      const result = await api('/api/agent/config/test', { method: 'POST' });
      setSettingsMessage(
        `${result.ok ? '连接成功' : '已连通，但回复未匹配预期'} · ${result.model || ''} · ${result.latency_ms ?? '—'} ms · 回复：${String(result.reply || '').slice(0, 80)}`,
        result.ok ? 'ok' : ''
      );
    } catch (error) {
      setSettingsMessage(error.message || '连接测试失败', 'error');
    } finally {
      button.disabled = false;
      button.textContent = '测试连接';
    }
  }

  function openSettings() {
    state.settingsOpen = true;
    $('#ga-settings').hidden = false;
    $('#ga-settings-toggle').setAttribute('aria-expanded', 'true');
    loadConfig();
  }

  function closeSettings() {
    state.settingsOpen = false;
    const settings = $('#ga-settings');
    if (settings) settings.hidden = true;
    $('#ga-settings-toggle')?.setAttribute('aria-expanded', 'false');
  }

  function toggleSettings() {
    if (state.settingsOpen) closeSettings();
    else openSettings();
  }

  // ------------------------------------------------------------------------
  // 可拖动悬浮入口
  // ------------------------------------------------------------------------
  function clampPosition(left, top) {
    const size = state.orb.offsetWidth || 60;
    const margin = 8;
    return {
      left: Math.min(Math.max(margin, left), Math.max(margin, window.innerWidth - size - margin)),
      top: Math.min(Math.max(margin, top), Math.max(margin, window.innerHeight - size - margin)),
    };
  }

  function applyPosition(left, top) {
    state.orb.style.left = `${left}px`;
    state.orb.style.top = `${top}px`;
    state.orb.style.right = 'auto';
    state.orb.style.bottom = 'auto';
  }

  function loadPosition() {
    try {
      const saved = JSON.parse(localStorage.getItem(ORB_KEY) || 'null');
      if (saved && Number.isFinite(Number(saved.left)) && Number.isFinite(Number(saved.top))) {
        const pos = clampPosition(Number(saved.left), Number(saved.top));
        applyPosition(pos.left, pos.top);
      }
    } catch {
      /* 忽略损坏的本地位置 */
    }
  }

  function onPointerDown(event) {
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    const rect = state.orb.getBoundingClientRect();
    state.drag = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      startLeft: rect.left,
      startTop: rect.top,
      moved: false,
    };
    try {
      state.orb.setPointerCapture(event.pointerId);
    } catch {
      /* 某些环境不支持 pointer capture */
    }
  }

  function onPointerMove(event) {
    const drag = state.drag;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    if (!drag.moved && Math.hypot(dx, dy) > 4) {
      drag.moved = true;
      state.orb.classList.add('is-dragging');
    }
    if (drag.moved) {
      const pos = clampPosition(drag.startLeft + dx, drag.startTop + dy);
      applyPosition(pos.left, pos.top);
    }
  }

  function onPointerUp(event) {
    const drag = state.drag;
    if (!drag || drag.pointerId !== event.pointerId) return;
    try {
      state.orb.releasePointerCapture(event.pointerId);
    } catch {
      /* ignore */
    }
    if (drag.moved) {
      const rect = state.orb.getBoundingClientRect();
      try {
        localStorage.setItem(ORB_KEY, JSON.stringify({ left: rect.left, top: rect.top }));
      } catch {
        /* ignore */
      }
      state.suppressClick = true;
      window.setTimeout(() => {
        state.suppressClick = false;
      }, 0);
    }
    state.orb.classList.remove('is-dragging');
    state.drag = null;
  }

  // ------------------------------------------------------------------------
  // 事件绑定
  // ------------------------------------------------------------------------
  function bindEvents() {
    state.orb.addEventListener('pointerdown', onPointerDown);
    state.orb.addEventListener('pointermove', onPointerMove);
    state.orb.addEventListener('pointerup', onPointerUp);
    state.orb.addEventListener('pointercancel', onPointerUp);
    state.orb.addEventListener('click', (event) => {
      if (state.suppressClick) {
        event.preventDefault();
        return;
      }
      togglePanel();
    });
    $('#ga-close').addEventListener('click', closePanel);
    $('#ga-clear').addEventListener('click', clearHistory);
    $('#ga-settings-toggle').addEventListener('click', toggleSettings);
    $('#ga-save').addEventListener('click', saveSettings);
    $('#ga-test').addEventListener('click', testConnection);
    $('#ga-presets').addEventListener('click', (event) => {
      const button = event.target.closest('[data-ga-preset]');
      if (button && !button.disabled) sendMessage(button.dataset.gaPreset);
    });
    $('#ga-send').addEventListener('click', () => sendMessage());
    state.input.addEventListener('input', () => {
      autoResize();
      updateSendButton();
    });
    state.input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        sendMessage();
      }
    });
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      if (document.querySelector('dialog[open]')) return;
      if (document.querySelector('#ga-tutorial-modal:not([hidden])')) return;
      if (state.root.classList.contains('is-open')) closePanel();
    });
    window.addEventListener('resize', () => {
      if (state.orb.style.left) {
        const rect = state.orb.getBoundingClientRect();
        const pos = clampPosition(rect.left, rect.top);
        applyPosition(pos.left, pos.top);
      }
    });
    window.addEventListener('swm:design-project-changed', () => {
      state.metaStale = true;
      if (state.root.classList.contains('is-open')) loadMeta(true).catch(() => {});
    });
    window.addEventListener('swm:skill-view-sync', (event) => {
      const detail = event.detail || {};
      if (!detail.session) return;
      const last = latestAssistantMessage();
      if (!last) return;
      last.metadata = last.metadata || {};
      last.metadata.template = { kind: 'doc-review-loop', session: detail.session };
      if (state.meta?.module?.skill?.active) last.metadata.skill = state.meta.module.skill;
      if (detail.reply) last.content = detail.reply;
    });
    window.addEventListener('swm:skill-view-closed', () => {
      if (!state.meta) return;
      const target = $('#ga-context-text');
      if (target) {
        target.textContent = `已进入「${state.meta.module.title}」 · 切换模块后面板收起，返回时恢复本模块对话`;
        target.removeAttribute('title');
      }
      // 在模板内完成批注 / 修订后回到普通会话时，让气泡摘要立即反映最新状态。
      if (state.messages.length && !state.sending) {
        renderMessages();
        scrollBottom();
      }
    });
  }

  function init() {
    state.root = $('#ga-root');
    state.orb = $('#ga-orb');
    state.panel = $('#ga-panel');
    state.input = $('#ga-input');
    if (!state.root || !state.orb || !state.panel || !state.input) return;
    state.visitorId = getVisitorId();
    // 公共智能体是唯一入口：模板内的“开始新一轮”仍通过同一问答发送。
    window.SwmGlobalAgent = Object.freeze({
      send(text) {
        const value = String(text || '').trim();
        if (value) sendMessage(value);
      },
      isOpen() { return state.root.classList.contains('is-open'); },
    });
    loadPosition();
    bindEvents();
    updateSendButton();
    // 预取当前模块的身份与模式，用于悬浮入口提示；失败不影响页面。
    loadMeta().catch(() => {});
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
