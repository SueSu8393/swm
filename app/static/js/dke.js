/* ==========================================================================
   dke.js — 初始化就绪：项目工作台与预置构件中心交互
   - 项目切换、新建项目
   - 两本账的手工登记与核验
   - 就绪门禁：冻结基线快照
   页面本身由服务端渲染；所有写操作走 /api/dke/*，成功后刷新服务端真相。
   ========================================================================== */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const PROJECT_KEY = 'swm.dke.projectId.v1';
  let toastTimer = 0;
  let busy = false;

  async function api(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) },
    });
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const detail = data && data.detail;
      const message = typeof detail === 'string' ? detail : `请求失败（HTTP ${response.status}）`;
      throw new Error(message);
    }
    return data;
  }

  function toast(message, isError = false) {
    const node = $('[data-dke-toast]');
    if (!node) return;
    node.textContent = message;
    node.classList.toggle('is-error', Boolean(isError));
    node.classList.add('is-show');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => node.classList.remove('is-show'), 5000);
  }

  function flash(message) {
    try {
      window.sessionStorage.setItem('swm.dke.flash', message);
    } catch (error) {
      /* 忽略隐私模式等存储不可用 */
    }
  }

  function rememberProject(id) {
    try {
      if (id) window.localStorage.setItem(PROJECT_KEY, id);
    } catch (error) {
      /* ignore */
    }
  }

  function reloadWith(message, isError = false) {
    if (isError) {
      toast(message, true);
      return;
    }
    flash(message);
    const target = $('[data-dke-form][data-last-kind]');
    window.location.reload();
  }

  function projectId() {
    const page = $('[data-dke-page]');
    return page ? page.dataset.dkeProject || '' : '';
  }

  /* 新建项目 ----------------------------------------------------------------- */
  function openDialog() {
    const dialog = $('#dke-project-dialog');
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
    const first = $('input[name="name"]', dialog);
    if (first) window.setTimeout(() => first.focus(), 50);
  }

  function closeDialog() {
    const dialog = $('#dke-project-dialog');
    if (!dialog) return;
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
  }

  /* 表单提交 ----------------------------------------------------------------- */
  function value(form, name) {
    const field = form.elements.namedItem(name);
    return field && typeof field.value === 'string' ? field.value.trim() : '';
  }

  async function submitForm(kind, form) {
    const pid = projectId();
    const fields = {};
    new FormData(form).forEach((val, key) => {
      if (key === 'required_libraries' || key === 'capabilities') return;
      if (typeof val === 'string') fields[key] = val.trim();
    });

    if (kind === 'create-project') {
      const required = new FormData(form).getAll('required_libraries');
      if (!required.length) {
        toast('请至少勾选一个试点必需库，作为后续就绪检查的最小范围。', true);
        const box = $('[data-dke-required-group]', form);
        if (box) box.scrollIntoView({ behavior: 'smooth', block: 'center' });
        return;
      }
      fields.required_libraries = required;
      const detail = await api('/api/dke/projects', { method: 'POST', body: JSON.stringify(fields) });
      rememberProject(detail.project.id);
      flash('项目已创建。先补齐两本账，再申请基线放行。');
      window.location.href = `/dke?project=${encodeURIComponent(detail.project.id)}`;
      return;
    }

    if (!pid) throw new Error('当前没有可用的初始化项目');
    if (kind === 'add-resource') {
      await api(`/api/dke/projects/${pid}/resources`, { method: 'POST', body: JSON.stringify(fields) });
      reloadWith('资源已登记到客体账，状态为「待核验」。');
    } else if (kind === 'add-knowledge') {
      await api(`/api/dke/projects/${pid}/knowledge`, { method: 'POST', body: JSON.stringify(fields) });
      reloadWith('主题知识已登记到客体账，状态为「待核验」。');
    } else if (kind === 'add-actor') {
      fields.capabilities = new FormData(form).getAll('capabilities');
      await api(`/api/dke/projects/${pid}/actors`, { method: 'POST', body: JSON.stringify(fields) });
      reloadWith('主体档案已登记，状态为「待核验」。');
    } else if (kind === 'release') {
      const snap = await api(`/api/dke/projects/${pid}/snapshots`, { method: 'POST', body: JSON.stringify(fields) });
      reloadWith(`就绪门禁通过：初始化基线快照 #${snap.id} 已冻结。`);
    }
  }

  /* 核验 / 退回 -------------------------------------------------------------- */
  const REVIEW = {
    resource: { url: (id) => `/api/dke/resources/${id}`, noun: '资源条目' },
    knowledge: { url: (id) => `/api/dke/knowledge/${id}`, noun: '主题知识' },
    actor: { url: (id) => `/api/dke/actors/${id}`, noun: '主体档案' },
  };

  async function review(button) {
    if (busy) return;
    const kind = button.dataset.dkeAction;
    const status = button.dataset.dkeStatus;
    const meta = REVIEW[kind];
    if (!meta) return;
    busy = true;
    button.disabled = true;
    try {
      await api(meta.url(button.dataset.dkeId), { method: 'PATCH', body: JSON.stringify({ status }) });
      const verb = status === 'verified' ? '核验通过' : status === 'rejected' ? '已退回' : '已恢复为待审';
      reloadWith(`${meta.noun}${verb}，项目就绪状态已重新计算。`);
    } catch (error) {
      busy = false;
      button.disabled = false;
      toast(error.message || '操作失败', true);
    }
  }

  /* 初始化 ------------------------------------------------------------------ */
  function init() {
    const page = $('[data-dke-page]');
    if (!page) return;
    const pid = projectId();
    if (pid) rememberProject(pid);

    try {
      const message = window.sessionStorage.getItem('swm.dke.flash');
      if (message) {
        window.sessionStorage.removeItem('swm.dke.flash');
        toast(message);
      }
    } catch (error) {
      /* ignore */
    }

    const switcher = $('[data-dke-project-switch]');
    if (switcher) {
      switcher.addEventListener('change', () => {
        rememberProject(switcher.value);
        const url = new URL(window.location.href);
        url.searchParams.set('project', switcher.value);
        window.location.href = url.toString();
      });
    }

    document.addEventListener('click', (event) => {
      const open = event.target.closest('[data-dke-open-project]');
      if (open) {
        openDialog();
        return;
      }
      if (event.target.closest('[data-dke-close-project]')) {
        closeDialog();
        return;
      }
      const action = event.target.closest('[data-dke-action]');
      if (action && !action.disabled) review(action);
    });

    const dialog = $('#dke-project-dialog');
    if (dialog) {
      dialog.addEventListener('click', (event) => {
        if (event.target === dialog) closeDialog();
      });
    }

    $$('form[data-dke-form]').forEach((form) => {
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (busy) return;
        if (!form.reportValidity()) return;
        const kind = form.dataset.dkeForm;
        const submit = $('button[type="submit"]', form);
        const original = submit ? submit.innerHTML : '';
        busy = true;
        if (submit) {
          submit.disabled = true;
          submit.textContent = '处理中…';
        }
        try {
          await submitForm(kind, form);
        } catch (error) {
          toast(error.message || '操作失败', true);
        } finally {
          busy = false;
          if (submit) {
            submit.disabled = false;
            submit.innerHTML = original;
          }
        }
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
