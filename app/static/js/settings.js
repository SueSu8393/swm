/* ==========================================================================
   SWM · 模型设置
   settings.js — 读取 / 保存 / 测试平台共享的大模型接入配置
   ========================================================================== */
(() => {
  'use strict';

  const root = document.querySelector('[data-settings-app]');
  if (!root) return;

  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => Array.from(scope.querySelectorAll(selector));

  let presets = [];
  try {
    presets = JSON.parse($('#st-preset-data')?.textContent || '[]');
  } catch {
    presets = [];
  }
  const presetMap = new Map((Array.isArray(presets) ? presets : []).map((item) => [item.id, item]));

  const SOURCE_LABELS = {
    database: '本机 SQLite',
    environment: '环境变量',
    default: '默认预设',
  };
  const SCOPE_LABELS = {
    direct: '直接生效',
    inherits: '跟随平台配置',
    override: '独立配置优先',
  };
  const LOCAL_TOKENS = ['127.0.0.1', 'localhost', '0.0.0.0', '::1'];
  const URL_UNSAFE = /[\s<>"{}|\\^`]/;
  const MODEL_UNSAFE = /[\s<>"{}|\\^`]/;

  const state = {
    cfg: null,
    baseline: '',
    activeProvider: 'deepseek',
    customDraft: null,
    savedOrigin: '',
    clearKey: false,
    keyVisible: false,
    saving: false,
    testing: false,
    toastTimer: 0,
  };

  let els = null;

  // ------------------------------------------------------------------------
  // 工具
  // ------------------------------------------------------------------------
  async function api(url, options = {}) {
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
    let response;
    try {
      response = await fetch(url, { ...options, headers, cache: 'no-store' });
    } catch {
      throw new Error('无法连接本机服务，请确认 SWM 平台仍在运行后重试。');
    }

    let data = null;
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = null;
      }
    }

    if (!response.ok) {
      const detail = data && data.detail;
      let message = '';
      if (typeof detail === 'string') message = detail;
      else if (Array.isArray(detail)) message = detail.map((item) => item?.msg || '请求参数格式不正确').join('；');
      else if (detail) message = JSON.stringify(detail);
      throw new Error(message || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  function toast(message, kind = 'success') {
    const node = els.toast;
    node.textContent = message;
    node.dataset.kind = kind;
    node.classList.add('is-show');
    window.clearTimeout(state.toastTimer);
    state.toastTimer = window.setTimeout(
      () => node.classList.remove('is-show'),
      kind === 'error' ? 4400 : 3200
    );
  }

  function setChip(stateName, text) {
    els.headChip.dataset.state = stateName;
    els.headChipText.textContent = text;
  }

  function isLocalBaseUrl(url) {
    const lowered = String(url || '').toLowerCase();
    return LOCAL_TOKENS.some((token) => lowered.includes(token));
  }

  function originOf(url) {
    try {
      return new URL(url).origin.toLowerCase();
    } catch {
      return '';
    }
  }

  function selectedProvider() {
    return els.providerRadios.find((radio) => radio.checked)?.value || state.activeProvider;
  }

  // 已保存的 Key 只在同一服务商、同一接口源下自动沿用；切换后必须重新填写。
  function isSavedKeyReusable() {
    if (!state.cfg || !state.cfg.has_key) return false;
    if (state.activeProvider !== state.cfg.provider) return false;
    const origin = originOf(els.baseUrl?.value || '');
    return Boolean(origin) && origin === state.savedOrigin;
  }

  // ------------------------------------------------------------------------
  // 表单状态与展示
  // ------------------------------------------------------------------------
  function readForm() {
    const typed = els.apiKey.value.trim();
    const storedKey = Boolean(state.cfg && state.cfg.has_key);
    const clearDetachedKey = !typed && storedKey && !isSavedKeyReusable();
    return {
      provider: selectedProvider(),
      base_url: els.baseUrl.value.trim(),
      model: els.model.value.trim(),
      api_key: typed,
      clear_key: state.clearKey || clearDetachedKey,
      temperature: els.temperature.value,
      max_tokens: els.maxTokens.value.trim(),
    };
  }

  function snapshot() {
    return JSON.stringify(readForm());
  }

  function isDirty() {
    return Boolean(state.baseline) && snapshot() !== state.baseline;
  }

  function refreshProviderPresentation() {
    const preset = presetMap.get(state.activeProvider);
    if (!preset) return;
    els.providerNote.textContent =
      preset.id === 'custom'
        ? `${preset.label} · ${preset.tag} · 填写你自己的 OpenAI 兼容 API 地址与模型 ID`
        : `${preset.label} · ${preset.tag} · 兼容 OpenAI Chat Completions 协议`;

    const options = (preset.models || []).map((model) => {
      const option = document.createElement('option');
      option.value = model;
      return option;
    });
    els.modelOptions.replaceChildren(...options);
    els.baseUrl.placeholder = preset.base_url || 'https://your-gateway.example.com/v1';
    els.model.placeholder = preset.model || '例如：your-model-id';
  }

  function refreshEndpointPreview() {
    const raw = els.baseUrl.value.trim();
    if (!raw) {
      els.endpointPreview.textContent = '等待填写 API 地址';
      return;
    }
    const trimmed = raw.replace(/\/+$/, '');
    els.endpointPreview.textContent = trimmed.endsWith('/chat/completions')
      ? trimmed
      : `${trimmed}/chat/completions`;
  }

  function refreshRangeFill() {
    const value = Number(els.temperature.value);
    const percent = Number.isFinite(value) ? Math.max(0, Math.min(100, (value / 2) * 100)) : 15;
    els.temperature.style.setProperty('--fill', `${percent}%`);
    els.temperatureValue.textContent = Number.isFinite(value) ? value.toFixed(1) : '—';
  }

  function refreshAdvanced() {
    refreshRangeFill();
    const output = els.temperatureValue.textContent;
    const max = els.maxTokens.value.trim();
    els.advancedNow.textContent = `温度 ${output} · 最多 ${max || '—'} tokens`;
  }

  function refreshKeyUi() {
    const typed = els.apiKey.value.trim();
    const storedKey = Boolean(state.cfg && state.cfg.has_key);
    const applicable = isSavedKeyReusable();
    const hint = state.cfg?.key_hint || '';

    let mode = 'empty';
    let stateText = '尚未设置';
    if (state.clearKey) {
      mode = 'clear';
      stateText = '保存后清除';
    } else if (typed) {
      mode = 'typing';
      stateText = '新 Key 待保存';
    } else if (applicable) {
      mode = 'saved';
      stateText = `已保存 ${hint}`.trim();
    } else if (storedKey) {
      mode = 'detached';
      stateText = '原 Key 不沿用';
    }
    els.keyState.dataset.state = mode;
    els.keyStateText.textContent = stateText;

    let placeholder = '输入 API Key';
    let hintText = '尚未保存 API Key；保存后只显示掩码，不会回显明文。';
    if (mode === 'clear') {
      placeholder = '保存后将清除已保存的 Key';
      hintText = '保存后将清除本机保存的 API Key；使用远程服务时需重新填写。';
    } else if (mode === 'typing') {
      placeholder = storedKey ? `已保存 ${hint}，留空保持不变` : 'sk-...';
      hintText = storedKey
        ? '将使用新的 API Key；保存后替换本机已保存的值。'
        : '新的 API Key 仅提交至本机后端，保存后只显示掩码。';
    } else if (mode === 'saved') {
      placeholder = `已保存 ${hint}，留空保持不变`;
      hintText = '已保存的 Key 不会回显；留空保持不变，填写新值即可替换。';
    } else if (mode === 'detached') {
      placeholder = isLocalBaseUrl(els.baseUrl.value)
        ? '本地地址可留空，或输入新的 API Key'
        : '请输入新的 API Key';
      hintText = `已保存的 ${state.cfg?.label || ''} Key 不会自动用于当前服务商或地址；请填写新的 Key，保存后将替换原 Key。`;
    } else if (isLocalBaseUrl(els.baseUrl.value)) {
      hintText = '当前为本地地址，Ollama 等免鉴权服务可以不填写 API Key。';
    } else {
      hintText = '尚未保存 API Key；远程服务需要填写，保存后只显示掩码。';
    }
    els.apiKey.placeholder = placeholder;
    els.keyHint.textContent = hintText;

    els.clearKeyBtn.hidden = !storedKey;
    els.clearKeyBtn.dataset.mode = state.clearKey ? 'undo' : 'clear';
    els.clearKeyBtn.textContent = state.clearKey ? '撤销清除' : '清除已保存的 Key';
  }

  function refreshDirtyUi() {
    const dirty = isDirty();
    const busy = state.saving || state.testing;
    let syncState = 'saved';
    let syncText = '已同步';
    if (state.saving) {
      syncState = 'saving';
      syncText = '正在保存…';
    } else if (dirty) {
      syncState = 'dirty';
      syncText = '有未保存的更改';
    }
    els.sync.dataset.state = syncState;
    els.syncText.textContent = syncText;
    els.dirty.hidden = !dirty || state.saving;

    els.save.classList.toggle('is-busy', state.saving);
    els.saveLabel.textContent = state.saving ? '保存中…' : '保存配置';
    els.save.disabled = busy;
    els.save.setAttribute('aria-busy', state.saving ? 'true' : 'false');

    els.test.classList.toggle('is-busy', state.testing);
    els.testLabel.textContent = state.testing ? '测试中…' : '测试连接';
    els.test.disabled = busy;
    els.test.setAttribute('aria-busy', state.testing ? 'true' : 'false');
    els.test.title = '使用当前表单内容测试连接，不会保存配置';

    els.reset.title = '还原为最近一次已保存的配置';
    els.reset.disabled = !dirty || busy;
    els.form.setAttribute('aria-busy', busy ? 'true' : 'false');
  }

  function afterFormMutation() {
    refreshEndpointPreview();
    refreshKeyUi();
    refreshAdvanced();
    refreshDirtyUi();
  }

  function setKeyVisibility(visible) {
    state.keyVisible = Boolean(visible);
    els.apiKey.type = state.keyVisible ? 'text' : 'password';
    els.keyToggle.classList.toggle('is-visible', state.keyVisible);
    els.keyToggle.setAttribute('aria-pressed', state.keyVisible ? 'true' : 'false');
    els.keyToggle.setAttribute('aria-label', state.keyVisible ? '隐藏 API Key' : '显示 API Key');
  }

  // ------------------------------------------------------------------------
  // 字段错误 / 表单提示 / 测试结果
  // ------------------------------------------------------------------------
  function fieldPairs() {
    return [
      { input: els.baseUrl, error: els.baseUrlError },
      { input: els.model, error: els.modelError },
      { input: els.apiKey, error: els.apiKeyError },
      { input: els.maxTokens, error: els.maxTokensError },
    ];
  }

  function clearFieldError(input, error) {
    input.closest('.st-field')?.classList.remove('is-invalid');
    input.removeAttribute('aria-invalid');
    if (error) {
      error.hidden = true;
      error.textContent = '';
    }
  }

  function showFieldError(input, error, message) {
    input.closest('.st-field')?.classList.add('is-invalid');
    input.setAttribute('aria-invalid', 'true');
    if (error) {
      error.textContent = message;
      error.hidden = false;
    }
    if (input === els.maxTokens) els.advanced.open = true;
  }

  function clearErrors() {
    fieldPairs().forEach(({ input, error }) => clearFieldError(input, error));
    els.formAlert.hidden = true;
    els.formAlertText.textContent = '';
  }

  function setFormAlert(message) {
    els.formAlertText.textContent = message;
    els.formAlert.hidden = false;
  }

  function clearTestResult() {
    els.testResult.hidden = true;
    delete els.testResult.dataset.state;
    els.testTitle.textContent = '';
    els.testDetail.textContent = '';
    els.testLatency.hidden = true;
    els.testLatency.textContent = '';
  }

  function showTestResult(kind, title, detail, latency = '') {
    els.testResult.hidden = false;
    els.testResult.dataset.state = kind;
    els.testTitle.textContent = title;
    els.testDetail.textContent = detail || '';
    if (latency) {
      els.testLatency.hidden = false;
      els.testLatency.textContent = latency;
    } else {
      els.testLatency.hidden = true;
      els.testLatency.textContent = '';
    }
  }

  // ------------------------------------------------------------------------
  // 表单校验与请求体
  // ------------------------------------------------------------------------
  function validateForm() {
    clearErrors();
    const value = readForm();
    let firstInvalid = null;
    const fail = (input, error, message) => {
      showFieldError(input, error, message);
      if (!firstInvalid) firstInvalid = input;
    };

    if (!value.base_url) {
      fail(els.baseUrl, els.baseUrlError, '请填写 API Base URL。');
    } else if (!/^https?:\/\//i.test(value.base_url)) {
      fail(els.baseUrl, els.baseUrlError, 'Base URL 必须以 http:// 或 https:// 开头。');
    } else if (value.base_url.length > 300 || URL_UNSAFE.test(value.base_url)) {
      fail(els.baseUrl, els.baseUrlError, 'API 地址不合法或过长，不能包含空格及特殊字符。');
    }

    if (!value.model) {
      fail(els.model, els.modelError, '请填写模型 ID。');
    } else if (value.model.length > 120 || MODEL_UNSAFE.test(value.model)) {
      fail(els.model, els.modelError, '模型 ID 不合法或过长，不能包含空格及特殊字符。');
    }

    if (value.api_key && (value.api_key.length > 400 || /\s/.test(value.api_key))) {
      fail(els.apiKey, els.apiKeyError, 'API Key 不能包含空白字符，且长度不能超过 400。');
    } else if (
      !value.api_key &&
      !state.clearKey &&
      !isSavedKeyReusable() &&
      !isLocalBaseUrl(value.base_url)
    ) {
      const detached = Boolean(state.cfg && state.cfg.has_key);
      fail(
        els.apiKey,
        els.apiKeyError,
        detached
          ? '切换服务商或 API 地址后，原 Key 不会自动沿用；请填写新的 API Key。'
          : '请填写 API Key；本地 Ollama 等免鉴权服务可以留空。'
      );
    }

    const rawMax = els.maxTokens.value.trim();
    const maxTokens = Number(rawMax);
    if (!rawMax || !Number.isFinite(maxTokens) || !Number.isInteger(maxTokens)) {
      fail(els.maxTokens, els.maxTokensError, '最大输出 Token 数必须是整数。');
    } else if (maxTokens < 16 || maxTokens > 32000) {
      fail(els.maxTokens, els.maxTokensError, '最大输出 Token 数需在 16 至 32000 之间。');
    }

    const temperature = Number(els.temperature.value);
    if (!Number.isFinite(temperature) || temperature < 0 || temperature > 2) {
      setFormAlert('温度需在 0.0 至 2.0 之间。');
      if (!firstInvalid) firstInvalid = els.temperature;
    }

    if (firstInvalid) {
      firstInvalid.focus({ preventScroll: false });
      return false;
    }
    return true;
  }

  function buildPayload() {
    const value = readForm();
    const payload = {
      provider: value.provider,
      base_url: value.base_url,
      model: value.model,
      temperature: Number(value.temperature),
      max_tokens: Number(value.max_tokens),
      clear_key: value.clear_key,
    };
    if (value.api_key) payload.api_key = value.api_key;
    return payload;
  }

  // ------------------------------------------------------------------------
  // 保存的服务端配置 → 表单 / 概览
  // ------------------------------------------------------------------------
  function hydrateForm(cfg) {
    const provider = presetMap.has(cfg.provider) ? cfg.provider : 'custom';
    state.activeProvider = provider;
    state.savedOrigin = originOf(cfg.base_url || '');
    els.providerRadios.forEach((radio) => {
      radio.checked = radio.value === provider;
    });
    state.clearKey = false;
    state.customDraft =
      provider === 'custom'
        ? { base_url: cfg.base_url || '', model: cfg.model || '' }
        : null;

    els.baseUrl.value = cfg.base_url || '';
    els.model.value = cfg.model || '';
    els.apiKey.value = '';
    setKeyVisibility(false);

    const temperature = Number.isFinite(Number(cfg.temperature)) ? Number(cfg.temperature) : 0.3;
    els.temperature.value = String(temperature);
    els.temperatureValue.textContent = temperature.toFixed(1);
    const maxTokens = Number.isFinite(Number(cfg.max_tokens)) ? Number(cfg.max_tokens) : 3072;
    els.maxTokens.value = String(maxTokens);

    clearErrors();
    clearTestResult();
    refreshProviderPresentation();
    refreshEndpointPreview();
    refreshKeyUi();
    refreshAdvanced();
    state.baseline = snapshot();
  }

  function applyStatusToScope(cfg) {
    const applications = Array.isArray(cfg.applications) ? cfg.applications : [];
    applications.forEach((app) => {
      const item = els.scopeItems.find((node) => node.dataset.app === app.id);
      if (!item || !Object.prototype.hasOwnProperty.call(SCOPE_LABELS, app.status)) return;
      item.dataset.status = app.status;
      const status = $('.st-scope__status', item);
      if (status) status.textContent = SCOPE_LABELS[app.status];
    });
    const override = applications.some((app) => app.status === 'override');
    els.scopeNote.dataset.state = override ? 'override' : 'default';
    els.scopeNote.textContent = override
      ? '检测到智能体使用独立的模型配置，优先于当前平台配置；可在右下角 SWM 智能体 → 模型设置中调整。'
      : '保存后立即写入本机 SQLite；方法工作台下一次生成即使用新配置，智能体默认跟随平台配置。';
  }

  function renderSavedConfig(cfg) {
    const ready = Boolean(cfg.configured);
    const preset = presetMap.get(cfg.provider);
    const shortLabel = preset?.short_label || cfg.label || cfg.provider || '模型服务';

    els.overview.dataset.state = ready ? 'ready' : 'idle';
    els.overviewBadge.dataset.state = ready ? 'ready' : 'idle';
    els.overviewBadgeText.textContent = ready ? '服务就绪' : '待配置';
    els.overviewState.textContent = ready ? '模型服务已就绪' : '尚未完成配置';
    els.overviewSub.textContent = ready
      ? `${cfg.label || shortLabel} · ${cfg.model || '—'}`
      : `${cfg.label || shortLabel} · 尚未配置可用的 API Key`;

    setChip(ready ? 'ready' : 'idle', ready ? `已配置 · ${shortLabel}` : `待配置 · ${shortLabel}`);

    els.factProvider.textContent = cfg.label || '—';
    els.factUrl.textContent = cfg.base_url || '—';
    els.factUrl.title = cfg.base_url || '';
    els.factModel.textContent = cfg.model || '—';
    if (cfg.has_key) {
      els.factKey.textContent = cfg.key_hint || '已保存';
      els.factKey.classList.remove('is-empty');
    } else {
      els.factKey.textContent = '未设置';
      els.factKey.classList.add('is-empty');
    }
    els.factSource.textContent = SOURCE_LABELS[cfg.source] || cfg.source || '—';
    applyStatusToScope(cfg);
  }

  // ------------------------------------------------------------------------
  // 加载 / 事件
  // ------------------------------------------------------------------------
  function showLoading() {
    els.error.hidden = true;
    els.workspace.hidden = true;
    els.loading.hidden = false;
    setChip('loading', '正在读取配置');
    root.dataset.settingsState = 'loading';
  }

  function showFailure(message) {
    els.loading.hidden = true;
    els.workspace.hidden = true;
    els.error.hidden = false;
    els.errorText.textContent = message || '请确认服务正在运行，然后重试。';
    setChip('error', '配置读取失败');
    root.dataset.settingsState = 'error';
  }

  async function loadSettings() {
    showLoading();
    try {
      const cfg = await api('/api/settings/llm');
      state.cfg = cfg;
      hydrateForm(cfg);
      renderSavedConfig(cfg);
      els.loading.hidden = true;
      els.error.hidden = true;
      els.workspace.hidden = false;
      refreshDirtyUi();
      root.dataset.settingsState = 'ready';
    } catch (error) {
      state.cfg = null;
      showFailure(error.message);
    }
  }

  function handleProviderChange(event) {
    const next = event.target.value;
    if (!next || next === state.activeProvider) return;
    if (state.activeProvider === 'custom') {
      state.customDraft = { base_url: els.baseUrl.value, model: els.model.value };
    }
    state.activeProvider = next;
    const preset = presetMap.get(next);
    if (next === 'custom') {
      els.baseUrl.value = state.customDraft?.base_url || '';
      els.model.value = state.customDraft?.model || '';
    } else {
      els.baseUrl.value = preset?.base_url || '';
      els.model.value = preset?.model || '';
    }
    // 新输入到一半的 Key 不属于新服务商，切换时丢弃；已保存的 Key 仍按“留空保留”处理。
    els.apiKey.value = '';
    state.clearKey = false;
    setKeyVisibility(false);
    clearErrors();
    clearTestResult();
    refreshProviderPresentation();
    afterFormMutation();
  }

  function handleBaseInput() {
    if (state.activeProvider === 'custom') {
      state.customDraft = { base_url: els.baseUrl.value, model: els.model.value };
    }
    clearFieldError(els.baseUrl, els.baseUrlError);
    clearFieldError(els.apiKey, els.apiKeyError);
    clearTestResult();
    refreshEndpointPreview();
    refreshKeyUi();
    refreshDirtyUi();
  }

  function handleModelInput() {
    if (state.activeProvider === 'custom') {
      state.customDraft = { base_url: els.baseUrl.value, model: els.model.value };
    }
    clearFieldError(els.model, els.modelError);
    clearTestResult();
    refreshDirtyUi();
  }

  function handleApiKeyInput() {
    if (state.clearKey && els.apiKey.value.trim()) state.clearKey = false;
    clearFieldError(els.apiKey, els.apiKeyError);
    clearTestResult();
    refreshKeyUi();
    refreshDirtyUi();
  }

  function handleClearKey() {
    if (!state.cfg || !state.cfg.has_key) return;
    state.clearKey = !state.clearKey;
    if (state.clearKey) {
      els.apiKey.value = '';
      setKeyVisibility(false);
    }
    clearFieldError(els.apiKey, els.apiKeyError);
    clearTestResult();
    refreshKeyUi();
    refreshDirtyUi();
  }

  function handleTemperatureInput() {
    clearTestResult();
    refreshAdvanced();
    refreshDirtyUi();
  }

  function handleMaxTokensInput() {
    clearFieldError(els.maxTokens, els.maxTokensError);
    clearTestResult();
    refreshAdvanced();
    refreshDirtyUi();
  }

  function resetForm() {
    if (!state.cfg) return;
    hydrateForm(state.cfg);
    refreshDirtyUi();
    toast('已还原为最近一次保存的配置。', 'info');
  }

  async function saveSettings(event) {
    if (event) event.preventDefault();
    if (state.saving || state.testing) return;
    if (!validateForm()) return;
    const payload = buildPayload();
    state.saving = true;
    refreshDirtyUi();
    try {
      const data = await api('/api/settings/llm', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      state.saving = false;
      state.cfg = data;
      hydrateForm(data);
      renderSavedConfig(data);
      refreshDirtyUi();
      toast(
        data.configured
          ? '配置已保存，模型服务已就绪。'
          : '配置已保存；填写有效的 API Key 后即可启用模型服务。',
        data.configured ? 'success' : 'info'
      );
    } catch (error) {
      state.saving = false;
      refreshDirtyUi();
      setFormAlert(error.message || '保存失败，请检查配置后重试。');
      toast('保存失败，请查看表单中的错误提示。', 'error');
    }
  }

  async function testSettings() {
    if (state.saving || state.testing) return;
    if (!validateForm()) return;
    const dirty = isDirty();
    state.testing = true;
    refreshDirtyUi();
    showTestResult('testing', '正在测试连接…', '正在使用当前表单配置发送一次极短请求，不会保存配置。');
    try {
      const data = await api('/api/settings/llm/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildPayload()),
      });
      state.testing = false;
      const reply = String(data?.message || '').replace(/\s+/g, ' ').trim();
      const shortReply = reply.length > 72 ? `${reply.slice(0, 72)}…` : reply;
      const latency = Number(data?.latency_ms);
      showTestResult(
        'ok',
        dirty ? '连接成功 · 尚未保存' : '连接成功',
        `${data?.model || state.cfg?.model || '模型'} · 回复「${shortReply || 'OK'}」`,
        Number.isFinite(latency) ? `${latency} ms` : ''
      );
      refreshDirtyUi();
      toast(
        dirty ? '连接成功，请保存配置使新设置生效。' : '连接成功，模型服务响应正常。',
        'success'
      );
    } catch (error) {
      state.testing = false;
      showTestResult('error', '连接失败', error.message || '无法连接模型服务，请检查配置后重试。');
      refreshDirtyUi();
      toast('连接失败，请查看诊断信息。', 'error');
    }
  }

  function bindEvents() {
    els.form.addEventListener('submit', saveSettings);
    els.providers.addEventListener('change', handleProviderChange);
    els.baseUrl.addEventListener('input', handleBaseInput);
    els.model.addEventListener('input', handleModelInput);
    els.apiKey.addEventListener('input', handleApiKeyInput);
    els.keyToggle.addEventListener('click', () => setKeyVisibility(!state.keyVisible));
    els.clearKeyBtn.addEventListener('click', handleClearKey);
    els.temperature.addEventListener('input', handleTemperatureInput);
    els.maxTokens.addEventListener('input', handleMaxTokensInput);
    els.reset.addEventListener('click', resetForm);
    els.test.addEventListener('click', testSettings);
    els.retry.addEventListener('click', loadSettings);

    document.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 's') {
        event.preventDefault();
        if (!state.saving && !state.testing && els.workspace.hidden === false) {
          if (typeof els.form.requestSubmit === 'function') els.form.requestSubmit();
          else els.form.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
        }
      }
    });

    window.addEventListener('beforeunload', (event) => {
      if (isDirty() && !state.saving) {
        event.preventDefault();
        event.returnValue = '';
      }
    });
  }

  function cacheElements() {
    return {
      loading: $('#st-loading'),
      error: $('#st-error'),
      errorText: $('#st-error-text'),
      retry: $('#st-retry'),
      workspace: $('#st-workspace'),
      form: $('#st-form'),
      providers: $('#st-providers'),
      providerRadios: $$('input[name="provider"]', $('#st-providers')),
      providerNote: $('#st-provider-note'),
      baseUrl: $('#st-base-url'),
      baseUrlError: $('#st-base-url-error'),
      endpointPreview: $('#st-endpoint-preview'),
      model: $('#st-model'),
      modelOptions: $('#st-model-options'),
      modelError: $('#st-model-error'),
      apiKey: $('#st-api-key'),
      apiKeyError: $('#st-api-key-error'),
      keyHint: $('#st-key-hint'),
      keyState: $('#st-key-state'),
      keyStateText: $('#st-key-state-text'),
      keyToggle: $('#st-key-toggle'),
      clearKeyBtn: $('#st-clear-key'),
      temperature: $('#st-temperature'),
      temperatureValue: $('#st-temperature-value'),
      maxTokens: $('#st-max-tokens'),
      maxTokensError: $('#st-max-tokens-error'),
      advanced: $('#st-advanced'),
      advancedNow: $('#st-advanced-now'),
      formAlert: $('#st-form-alert'),
      formAlertText: $('#st-form-alert-text'),
      dirty: $('#st-dirty'),
      reset: $('#st-reset'),
      test: $('#st-test'),
      testLabel: $('#st-test .st-btn__label'),
      save: $('#st-save'),
      saveLabel: $('#st-save .st-btn__label'),
      sync: $('#st-sync'),
      syncText: $('#st-sync-text'),
      testResult: $('#st-test-result'),
      testTitle: $('#st-test-title'),
      testDetail: $('#st-test-detail'),
      testLatency: $('#st-test-latency'),
      toast: $('#st-toast'),
      headChip: $('#st-head-chip'),
      headChipText: $('#st-head-chip-text'),
      overview: $('#st-overview'),
      overviewBadge: $('#st-overview-badge'),
      overviewBadgeText: $('#st-overview-badge-text'),
      overviewState: $('#st-overview-state'),
      overviewSub: $('#st-overview-sub'),
      factProvider: $('#st-fact-provider'),
      factUrl: $('#st-fact-url'),
      factModel: $('#st-fact-model'),
      factKey: $('#st-fact-key'),
      factSource: $('#st-fact-source'),
      scopeNote: $('#st-scope-note'),
      scopeItems: $$('.st-scope__item'),
    };
  }

  function init() {
    els = cacheElements();
    if (
      !els.form ||
      !els.providers ||
      !els.baseUrl ||
      !els.model ||
      !els.apiKey ||
      !els.testResult ||
      !els.overview
    ) {
      return;
    }
    state.activeProvider = selectedProvider();
    refreshProviderPresentation();
    bindEvents();
    loadSettings();
  }

  init();
})();
