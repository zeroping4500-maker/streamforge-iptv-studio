/* ZEMYIPTV admin panel. Plain browser JavaScript, no build step. */
'use strict';

(function () {
  const $ = (selector, root) => (root || document).querySelector(selector);
  const $$ = (selector, root) => Array.from((root || document).querySelectorAll(selector));
  const modal = $('#modal');
  const sidePanel = $('#side-panel');
  const popover = $('#popover');
  const pageEl = $('#page');

  const ICONS = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>',
    dots: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>',
    download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11M8 11l4 4 4-4M5 20h14"/></svg>',
    upload: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20V9M8 13l4-4 4 4M5 4h14"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>',
    trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V5h6v2M6 7l1 13h10l1-13"/></svg>',
    edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4L19 9l-4-4L4 16z"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5L20 7"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11a8 8 0 1 0-2.3 6.4"/><path d="M20 4v7h-7"/></svg>',
    x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    link: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L11.6 6.7"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.4-1.4"/></svg>',
    external: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5H5V6h5"/></svg>',
    chevronLeft: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M15 18l-6-6 6-6"/></svg>',
    chevronRight: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M9 6l6 6-6 6"/></svg>',
    chevronRightSmall: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M9 6l6 6-6 6"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
    tv: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 9.5l5 2.5-5 2.5z"/></svg>',
    menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>',
    panelLeft: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></svg>',
    logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4"/><path d="M10 8l-4 4 4 4M6 12h9"/></svg>'
  };

  const state = {
    user: null,
    page: 'playlists',
    playlists: [],
    detail: null,
    sources: [],
    monitor: { q: '', status: 'attention', playlist: '', sort: 'status', page: 1, total: 0, items: [] },
    finder: { tab: 'single', sources: { single: [], gh: [] }, ghRepos: [], bulkResults: [] }
  };

  // ---------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function safeUrl(value) {
    const url = String(value || '').trim();
    return /^https?:\/\//i.test(url) ? esc(url) : '';
  }

  function fmtDate(epoch) {
    if (!epoch) return '—';
    const date = new Date(Number(epoch) * 1000);
    if (Number.isNaN(date.getTime())) return '—';
    return date.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  }

  function fmtShortDate(epoch) {
    if (!epoch) return '—';
    const date = new Date(Number(epoch) * 1000);
    if (Number.isNaN(date.getTime())) return '—';
    return date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
  }

  function fmtAgo(epoch) {
    if (!epoch) return 'never';
    const seconds = Math.max(0, Math.floor(Date.now() / 1000 - Number(epoch)));
    if (seconds < 60) return 'just now';
    if (seconds < 3600) return Math.floor(seconds / 60) + ' min ago';
    if (seconds < 86400) return Math.floor(seconds / 3600) + ' h ago';
    return Math.floor(seconds / 86400) + ' d ago';
  }

  function fmtMs(ms) {
    const value = Number(ms || 0);
    if (!value) return '—';
    return value >= 1000 ? (value / 1000).toFixed(1) + ' s' : value + ' ms';
  }

  function fmtCount(value) {
    return Number(value || 0).toLocaleString();
  }

  function plural(count, one, many) {
    const value = Number(count || 0);
    return fmtCount(value) + ' ' + (value === 1 ? one : (many || one + 's'));
  }

  function statusInfo(status, note, checkedAt) {
    const map = {
      online: ['Online', 'online'],
      offline: ['Offline', 'offline'],
      unknown: [checkedAt ? 'Unknown' : 'Not checked', 'unknown'],
      warning: ['Expiring', 'warning']
    };
    const [label, cls] = map[status] || ['Not checked', 'unknown'];
    const extra = note ? `<span class="cell-sub">${esc(note)}</span>` : '';
    return `<span class="status status-${cls}">${label}</span>${extra}`;
  }

  function toast(message, kind) {
    const node = document.createElement('div');
    node.className = 'toast' + (kind === 'error' ? ' error' : '');
    node.textContent = message;
    $('#toasts').appendChild(node);
    setTimeout(() => { node.style.opacity = '0'; }, 4200);
    setTimeout(() => node.remove(), 4700);
  }

  function sleep(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

  function debounce(fn, wait) {
    let handle;
    return function () { clearTimeout(handle); handle = setTimeout(() => fn.apply(this, arguments), wait); };
  }

  class ApiError extends Error {
    constructor(message, status, body) {
      super(message);
      this.status = status;
      this.body = body || {};
    }
  }

  async function api(path, options) {
    const opts = options || {};
    const init = { method: opts.method || 'GET', headers: {}, credentials: 'same-origin' };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    if (init.method !== 'GET') init.headers['X-Requested-With'] = 'zemy-admin';
    let response;
    try {
      response = await fetch(path, init);
    } catch (error) {
      throw new ApiError('The server could not be reached.', 0);
    }
    let data = null;
    const type = response.headers.get('Content-Type') || '';
    try { data = type.includes('application/json') ? await response.json() : null; } catch (error) { data = null; }
    if (!response.ok) {
      if (response.status === 401 && state.user && !opts.keepSession) {
        state.user = null;
        showLogin('Your session has expired. Sign in again.');
      }
      throw new ApiError((data && (data.error || data.message)) || ('Request failed (' + response.status + ')'), response.status, data);
    }
    return data;
  }

  function busy(button, isBusy, label) {
    if (!button) return;
    if (isBusy) {
      button.dataset.label = button.textContent;
      button.setAttribute('aria-busy', 'true');
      button.disabled = true;
      button.innerHTML = '<span class="spinner"></span>' + esc(label || 'Working');
    } else {
      button.removeAttribute('aria-busy');
      button.disabled = false;
      if (button.dataset.label) {
        button.textContent = button.dataset.label;
        delete button.dataset.label;
      }
    }
  }

  async function async_copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (error) {
      try {
        const area = document.createElement('textarea');
        area.value = text;
        area.style.position = 'fixed';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.select();
        const ok = document.execCommand('copy');
        area.remove();
        return ok;
      } catch (fallbackError) {
        return false;
      }
    }
  }

  // ---------------------------------------------------------------------
  // Dialog, side panel and menu primitives
  // ---------------------------------------------------------------------

  let dialogSubmit = null;

  function closeDialog() {
    dialogSubmit = null;
    if (modal.open) modal.close();
    modal.innerHTML = '';
  }

  function openDialog(opts) {
    const submitLabel = opts.submitLabel || 'Save';
    const cancelLabel = opts.cancelLabel || 'Cancel';
    modal.innerHTML = `
      <form novalidate>
        <div class="dialog-head">
          <div>
            <h2 id="modal-title">${esc(opts.title)}</h2>
            ${opts.subtitle ? `<p class="dialog-sub">${esc(opts.subtitle)}</p>` : ''}
          </div>
          <button type="button" class="icon-btn" data-close aria-label="Close">${ICONS.x}</button>
        </div>
        <div class="dialog-body">
          <div class="alert alert-error dialog-error" hidden></div>
          ${opts.body || ''}
        </div>
        <div class="dialog-foot">
          <button type="button" class="btn" data-close>${esc(cancelLabel)}</button>
          <button type="submit" class="btn ${opts.danger ? 'btn-danger' : 'btn-primary'}">${esc(submitLabel)}</button>
        </div>
      </form>`;
    const form = $('form', modal);
    const errorBox = $('.dialog-error', modal);
    $$('[data-close]', modal).forEach((button) => button.addEventListener('click', closeDialog));
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const submit = $('button[type="submit"]', modal);
      errorBox.hidden = true;
      busy(submit, true, 'Saving');
      try {
        const keepOpen = dialogSubmit ? await dialogSubmit(form) : false;
        if (!keepOpen) closeDialog();
      } catch (error) {
        errorBox.textContent = error.message || 'Something went wrong.';
        errorBox.hidden = false;
      } finally {
        if (!modal.open) return;
        busy(submit, false);
      }
    });
    dialogSubmit = opts.onSubmit || null;
    modal.addEventListener('cancel', () => { dialogSubmit = null; }, { once: true });
    modal.addEventListener('close', () => { dialogSubmit = null; }, { once: true });
    modal.showModal();
    const first = $('input:not([type="hidden"]):not([type="checkbox"]), textarea, select', modal);
    if (first) first.focus();
  }

  function confirmDialog(opts) {
    return new Promise((resolve) => {
      let result = false;
      openDialog({
        title: opts.title || 'Confirm',
        subtitle: opts.subtitle,
        body: `<p class="body-text">${esc(opts.message || '')}</p>`,
        submitLabel: opts.confirmLabel || 'Delete',
        danger: true,
        onSubmit: async () => { result = true; return false; }
      });
      dialogSubmit = async () => { result = true; return false; };
      modal.addEventListener('close', () => resolve(result), { once: true });
    });
  }

  let panelSubmit = null;

  function closePanel() {
    panelSubmit = null;
    if (sidePanel.open) sidePanel.close();
    sidePanel.innerHTML = '';
  }

  function openPanel(opts) {
    sidePanel.innerHTML = `
      <form novalidate>
        <div class="dialog-head">
          <div>
            <h2 id="panel-title">${esc(opts.title)}</h2>
            ${opts.subtitle ? `<p class="dialog-sub">${esc(opts.subtitle)}</p>` : ''}
          </div>
          <button type="button" class="icon-btn" data-close aria-label="Close">${ICONS.x}</button>
        </div>
        <div class="dialog-body">
          <div class="alert alert-error dialog-error" hidden></div>
          ${opts.body || ''}
        </div>
        <div class="drawer-foot">
          <button type="button" class="btn" data-close>Cancel</button>
          <button type="submit" class="btn btn-primary">${esc(opts.submitLabel || 'Save changes')}</button>
        </div>
      </form>`;
    const form = $('form', sidePanel);
    const errorBox = $('.dialog-error', sidePanel);
    $$('[data-close]', sidePanel).forEach((button) => button.addEventListener('click', closePanel));
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const submit = $('button[type="submit"]', sidePanel);
      errorBox.hidden = true;
      busy(submit, true, 'Saving');
      try {
        const keepOpen = panelSubmit ? await panelSubmit(form) : false;
        if (!keepOpen) closePanel();
      } catch (error) {
        errorBox.textContent = error.message || 'Something went wrong.';
        errorBox.hidden = false;
      } finally {
        if (!sidePanel.open) return;
        busy(submit, false);
      }
    });
    panelSubmit = opts.onSubmit || null;
    sidePanel.addEventListener('close', () => { panelSubmit = null; }, { once: true });
    sidePanel.showModal();
    const first = $('input:not([type="hidden"]):not([type="checkbox"]), textarea, select', sidePanel);
    if (first) first.focus();
  }

  let popoverAnchor = null;

  function closePopover() {
    popover.hidden = true;
    popover.innerHTML = '';
    popoverAnchor = null;
  }

  function openRowMenu(anchor, items) {
    closePopover();
    for (const item of items) {
      if (!item || item === 'sep') {
        popover.appendChild(document.createElement('hr'));
        continue;
      }
      const button = document.createElement('button');
      button.type = 'button';
      if (item.danger) button.className = 'danger';
      if (item.icon) button.innerHTML = item.icon + '<span>' + esc(item.label) + '</span>';
      else button.textContent = item.label;
      button.addEventListener('click', () => { closePopover(); item.onSelect(); });
      popover.appendChild(button);
    }
    popover.hidden = false;
    popover.style.top = '0px';
    popover.style.left = '0px';
    popoverAnchor = anchor;
    const rect = anchor.getBoundingClientRect();
    const size = popover.getBoundingClientRect();
    let top = rect.bottom + 4;
    let left = rect.right - size.width;
    if (top + size.height > window.innerHeight - 8) top = Math.max(8, rect.top - size.height - 4);
    left = Math.max(8, Math.min(left, window.innerWidth - size.width - 8));
    popover.style.top = top + 'px';
    popover.style.left = left + 'px';
    const first = popover.querySelector('button');
    if (first) first.focus();
  }

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || popover.hidden) return;
    closePopover();
    if (popoverAnchor) popoverAnchor.focus();
  });

  document.addEventListener('click', (event) => {
    if (!event.target.closest('#popover') && !event.target.closest('[data-menu]')) closePopover();
  });

  // Broken channel logos fall back to a letter tile.
  document.addEventListener('error', (event) => {
    const image = event.target;
    if (!image || image.tagName !== 'IMG' || !image.classList.contains('logo')) return;
    const row = image.closest('tr');
    const name = row ? row.querySelector('.channel-name') : null;
    const tile = document.createElement('span');
    tile.className = 'logo logo-letter';
    tile.textContent = (name ? name.textContent : '?').trim().charAt(0) || '?';
    image.replaceWith(tile);
  }, true);
  window.addEventListener('resize', closePopover);
  window.addEventListener('scroll', closePopover, true);

  // ---------------------------------------------------------------------
  // Authentication
  // ---------------------------------------------------------------------

  function loginAlert(message, kind) {
    const box = $('#login-alert');
    if (!message) { box.hidden = true; return; }
    box.className = 'alert alert-' + (kind || 'error');
    box.textContent = message;
    box.hidden = false;
  }

  function showLogin(message) {
    $('#shell').hidden = true;
    $('#login-view').hidden = false;
    $('#login-code-step').hidden = true;
    $('#login-email-step').hidden = false;
    loginAlert(message || '');
  }

  async function showApp(user) {
    state.user = user;
    $('#login-view').hidden = true;
    $('#shell').hidden = false;
    $('#user-email').textContent = user.email;
    $('#user-role').textContent = user.role;
    if (!location.hash) location.hash = '#/playlists';
    await route();
  }

  async function boot() {
    bindChrome();
    bindLogin();
    let session = null;
    try { session = await api('/api/session'); } catch (error) { session = { authenticated: false }; }
    if (session && session.authenticated) {
      await showApp(session.user);
    } else {
      showLogin();
      loadAuthConfig();
    }
  }

  function bindChrome() {
    $('#collapse-btn').innerHTML = ICONS.panelLeft;
    $('#menu-btn').innerHTML = ICONS.menu;
    $('#sign-out').innerHTML = ICONS.logout;

    const scrim = document.createElement('button');
    scrim.type = 'button';
    scrim.className = 'scrim';
    scrim.hidden = true;
    scrim.setAttribute('aria-label', 'Close navigation');
    document.body.appendChild(scrim);

    if (localStorage.getItem('zemy.sidebar') === 'collapsed') document.body.classList.add('sidebar-collapsed');
    syncCollapseLabel();

    const isNarrow = () => window.matchMedia('(max-width: 900px)').matches;
    const openNav = () => {
      document.body.classList.add('sidebar-open');
      scrim.hidden = false;
    };
    const closeNav = () => {
      document.body.classList.remove('sidebar-open');
      scrim.hidden = true;
    };

    $('#collapse-btn').addEventListener('click', () => {
      if (isNarrow()) { closeNav(); return; }
      document.body.classList.toggle('sidebar-collapsed');
      localStorage.setItem('zemy.sidebar', document.body.classList.contains('sidebar-collapsed') ? 'collapsed' : 'open');
      syncCollapseLabel();
    });
    $('#menu-btn').addEventListener('click', openNav);
    scrim.addEventListener('click', closeNav);
    $$('.nav a').forEach((link) => link.addEventListener('click', closeNav));
    window.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeNav(); });
  }

  function syncCollapseLabel() {
    const collapsed = document.body.classList.contains('sidebar-collapsed');
    const button = $('#collapse-btn');
    button.setAttribute('aria-label', collapsed ? 'Expand sidebar' : 'Collapse sidebar');
    button.setAttribute('title', collapsed ? 'Expand sidebar' : 'Collapse sidebar');
  }

  async function loadAuthConfig() {
    try {
      const config = await api('/api/auth/config');
      if (!config.enabled) {
        loginAlert('Sign-in is not configured on this server. Set NEON_AUTH_BASE_URL and restart.', 'warn');
      }
    } catch (error) {
      loginAlert(error.message);
    }
  }

  let pendingEmail = '';

  function bindLogin() {
    $('#login-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      loginAlert('');
      const onCodeStep = !$('#login-code-step').hidden;
      if (!onCodeStep) {
        const email = $('#login-email').value.trim();
        const button = $('#login-send');
        busy(button, true, 'Sending');
        try {
          await api('/api/auth/otp/send', { method: 'POST', body: { email } });
          pendingEmail = email;
          $('#login-code-hint').textContent = 'Code sent to ' + email;
          $('#login-email-step').hidden = true;
          $('#login-code-step').hidden = false;
          $('#login-code').focus();
          loginAlert('Check your inbox for a sign-in code.', 'ok');
        } catch (error) {
          loginAlert(error.message);
        } finally {
          busy(button, false);
        }
        return;
      }
      const otp = $('#login-code').value.trim();
      const button = $('#login-verify');
      busy(button, true, 'Signing in');
      try {
        const result = await api('/api/auth/otp/verify', { method: 'POST', body: { email: pendingEmail, otp } });
        const session = await api('/api/session', { method: 'POST', body: { token: result.token } });
        await showApp(session.user);
      } catch (error) {
        loginAlert(error.message);
      } finally {
        busy(button, false);
      }
    });
    $('#login-back').addEventListener('click', () => {
      $('#login-code-step').hidden = true;
      $('#login-email-step').hidden = false;
      loginAlert('');
    });
    $('#sign-out').addEventListener('click', async () => {
      try { await api('/api/logout', { method: 'POST' }); } catch (error) { /* session is gone either way */ }
      state.user = null;
      showLogin('You have signed out.');
    });
  }

  // ---------------------------------------------------------------------
  // Routing and shared page parts
  // ---------------------------------------------------------------------

  let routeSeq = 0;

  async function route() {
    if (!state.user) return;
    closePopover();
    const seq = ++routeSeq;
    const parts = location.hash.replace(/^#\/?/, '').split('/');
    state.page = parts[0] || 'playlists';
    $$('.nav a').forEach((link) => link.classList.toggle('active', link.dataset.nav === state.page));
    try {
      if (state.page === 'playlists' && parts[1]) await renderPlaylist(parts[1], parts[2] || 'channels', seq);
      else if (state.page === 'sources') await renderSources(seq);
      else if (state.page === 'finder') await renderFinder(seq);
      else if (state.page === 'monitor') await renderMonitor(seq);
      else if (state.page === 'settings') await renderSettings(seq);
      else if (state.page === 'admin') await renderAdmin(seq);
      else await renderPlaylists(seq);
    } catch (error) {
      if (seq !== routeSeq) return;
      if (error.status === 401) return;
      pageEl.innerHTML = errorPage(error.message);
    }
  }

  window.addEventListener('hashchange', route);

  function pageHead(title, subtitle, actions) {
    return `
      <div class="page-head">
        <div>
          <h1>${esc(title)}</h1>
          ${subtitle ? `<p class="page-sub">${subtitle}</p>` : ''}
        </div>
        <div class="page-actions">${actions || ''}</div>
      </div>`;
  }

  function errorPage(message) {
    return `<div class="empty" style="margin-top:32px">
      <h2>Could not load this page</h2>
      <p>${esc(message || 'The server returned an error.')}</p>
      <button class="btn" data-act="retry">Try again</button>
    </div>`;
  }

  function loadingPage() {
    return '<div class="loading-block"><span class="spinner" aria-label="Loading"></span></div>';
  }

  function emptyState(title, text, action, icon) {
    return `<div class="empty">
      ${icon ? `<div class="empty-icon">${icon}</div>` : ''}
      <h2>${esc(title)}</h2>
      <p>${esc(text)}</p>
      ${action || ''}
    </div>`;
  }

  function pagination(total, page, pageSize, act) {
    const pages = Math.max(1, Math.ceil(total / pageSize));
    const start = total === 0 ? 0 : (page - 1) * pageSize + 1;
    const end = Math.min(total, page * pageSize);
    return `<div class="pager">
      <span>${fmtCount(start)}–${fmtCount(end)} of ${fmtCount(total)}</span>
      <span class="pager-buttons">
        <button class="btn btn-sm" data-act="${act}" data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''} aria-label="Previous page">${ICONS.chevronLeft}</button>
        <span class="pager-page">${page} / ${pages}</span>
        <button class="btn btn-sm" data-act="${act}" data-page="${page + 1}" ${page >= pages ? 'disabled' : ''} aria-label="Next page">${ICONS.chevronRight}</button>
      </span>
    </div>`;
  }

  // ---------------------------------------------------------------------
  // Playlists list
  // ---------------------------------------------------------------------

  const NEW_PLAYLIST_BUTTON = '<button class="btn btn-primary" data-act="new-playlist">' + ICONS.plus + 'New playlist</button>';

  async function renderPlaylists(seq) {
    pageEl.innerHTML = pageHead('Playlists', 'Manage channel lists and subscription links.', NEW_PLAYLIST_BUTTON) + loadingPage();
    const data = await api('/api/playlists');
    if (seq !== routeSeq) return;
    state.playlists = data.items;
    if (!data.items.length) {
      pageEl.innerHTML = pageHead('Playlists', 'Manage channel lists and subscription links.', NEW_PLAYLIST_BUTTON) +
        emptyState('No playlists yet', 'Create a playlist, then import an M3U file, a subscription URL or pasted channel lines.',
          NEW_PLAYLIST_BUTTON, ICONS.tv);
      return;
    }
    const rows = data.items.map((item) => `
      <tr>
        <td>
          <a class="row-link" href="#/playlists/${esc(item.id)}">${esc(item.name)}</a>
          ${item.description ? `<span class="cell-sub truncate">${esc(item.description)}</span>` : ''}
        </td>
        <td class="num">${fmtCount(item.channel_count)}</td>
        <td class="num col-hide-sm">${fmtCount(item.enabled_count)}</td>
        <td class="col-hide-sm">${item.epg_url ? 'Set' : '<span class="cell-muted">None</span>'}</td>
        <td class="cell-muted col-hide-md">${fmtShortDate(item.updated_at)}</td>
        <td class="actions"><button class="icon-btn" data-menu="playlist" data-id="${esc(item.id)}" aria-label="Playlist actions">${ICONS.dots}</button></td>
      </tr>`).join('');
    pageEl.innerHTML = pageHead('Playlists', 'Manage channel lists and subscription links.', NEW_PLAYLIST_BUTTON) + `
      <div class="panel">
        <div class="table-wrap"><table>
          <thead><tr><th>Name</th><th class="num">Channels</th><th class="num col-hide-sm">Enabled</th>
            <th class="col-hide-sm">EPG</th><th class="col-hide-md">Updated</th><th class="actions"></th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>
      </div>`;
  }

  function openPlaylistDialog(playlist) {
    openDialog({
      title: playlist ? 'Playlist settings' : 'New playlist',
      submitLabel: playlist ? 'Save changes' : 'Create playlist',
      body: `
        <div class="field"><label for="pl-name">Name</label>
          <input id="pl-name" name="name" required maxlength="120" value="${esc(playlist ? playlist.name : '')}" placeholder="Main playlist"></div>
        <div class="field"><label for="pl-desc">Description <span class="label-note">(optional)</span></label>
          <input id="pl-desc" name="description" maxlength="500" value="${esc(playlist ? playlist.description : '')}"></div>
        <div class="field"><label for="pl-epg">EPG URL <span class="label-note">(optional)</span></label>
          <input id="pl-epg" name="epg_url" type="url" maxlength="2000" value="${esc(playlist ? playlist.epg_url : '')}" placeholder="https://example.com/guide.xml">
          <p class="hint">Written to the playlist header for IPTV players.</p></div>`,
      onSubmit: async (form) => {
        const body = {
          name: form.elements.name.value.trim(),
          description: form.elements.description.value.trim(),
          epg_url: form.elements.epg_url.value.trim()
        };
        if (!body.name) throw new Error('Enter a playlist name.');
        if (playlist) {
          await api('/api/playlists/' + encodeURIComponent(playlist.id), { method: 'PATCH', body });
          toast('Playlist updated.');
          if (state.detail && state.detail.playlist.id === playlist.id) await refreshDetail(playlist.id);
          else await route();
        } else {
          const created = await api('/api/playlists', { method: 'POST', body });
          toast('Playlist created.');
          location.hash = '#/playlists/' + created.playlist.id;
        }
      }
    });
  }

  async function deletePlaylist(playlist) {
    const ok = await confirmDialog({
      title: 'Delete playlist',
      message: 'Delete "' + playlist.name + '" and all of its channels? This cannot be undone.',
      confirmLabel: 'Delete playlist'
    });
    if (!ok) return;
    await api('/api/playlists/' + encodeURIComponent(playlist.id), { method: 'DELETE' });
    toast('Playlist deleted.');
    if (state.detail && state.detail.playlist.id === playlist.id) location.hash = '#/playlists';
    else await route();
  }

  async function duplicatePlaylist(playlist) {
    const result = await api('/api/playlists/' + encodeURIComponent(playlist.id) + '/duplicate', { method: 'POST' });
    toast('Playlist duplicated.');
    location.hash = '#/playlists/' + result.playlist.id;
  }

  async function rotateShare(playlist) {
    const ok = await confirmDialog({
      title: 'Rotate subscription link',
      message: 'The current subscription URL stops working immediately. Players must use the new link.',
      confirmLabel: 'Rotate link'
    });
    if (!ok) return;
    await api('/api/playlists/' + encodeURIComponent(playlist.id) + '/share/rotate', { method: 'POST' });
    toast('A new subscription link was generated.');
    if (state.detail && state.detail.playlist.id === playlist.id) await refreshDetail(playlist.id);
    else await route();
  }

  function openPlaylistMenu(playlist) {
    return [
      { label: 'Copy subscription URL', icon: ICONS.copy, onSelect: async () => {
        const ok = await async_copy(playlist.share_url);
        toast(ok ? 'Subscription URL copied.' : 'Copy failed. Select the URL and copy it manually.', ok ? '' : 'error');
      } },
      { label: 'Download M3U', icon: ICONS.download, onSelect: () => {
        window.location.href = '/api/playlists/' + encodeURIComponent(playlist.id) + '/export.m3u';
      } },
      { label: 'Duplicate playlist', icon: ICONS.copy, onSelect: () => duplicatePlaylist(playlist).catch((error) => toast(error.message, 'error')) },
      { label: 'Rotate subscription link', icon: ICONS.refresh, onSelect: () => rotateShare(playlist).catch((error) => toast(error.message, 'error')) },
      { label: 'Playlist settings', icon: ICONS.edit, onSelect: () => { location.hash = '#/playlists/' + playlist.id + '/settings'; } },
      'sep',
      { label: 'Delete playlist', icon: ICONS.trash, danger: true, onSelect: () => deletePlaylist(playlist).catch((error) => toast(error.message, 'error')) }
    ];
  }

  // ---------------------------------------------------------------------
  // Playlist detail
  // ---------------------------------------------------------------------

  async function renderPlaylist(id, tab, seq) {
    const knownTab = ['channels', 'categories', 'settings'].includes(tab) ? tab : 'channels';
    state.detail = {
      playlist: null,
      channels: { items: [], total: 0 },
      categories: [],
      tab: knownTab,
      filters: { q: '', category: '', status: '', sort: 'name', page: 1 },
      selected: new Set()
    };
    pageEl.innerHTML = loadingPage();
    await loadDetail(id);
    if (seq !== routeSeq) return;
    if (!state.detail.playlist) return;
    drawDetail();
  }

  async function loadDetail(id) {
    const detail = state.detail;
    const [playlistData, categoryData] = await Promise.all([
      api('/api/playlists/' + encodeURIComponent(id)),
      api('/api/playlists/' + encodeURIComponent(id) + '/categories')
    ]);
    // The user can open another page while the request runs. Then state.detail
    // is a new object, and this result must be dropped.
    if (state.detail !== detail) return false;
    detail.playlist = playlistData.playlist;
    detail.categories = categoryData.items || [];
    await loadChannels();
    if (state.detail === detail) pageEl.setAttribute('data-playlist', playlistData.playlist.name);
    return true;
  }

  // Reload the open playlist, then redraw only if it is still on screen.
  async function refreshDetail(id) {
    const detail = state.detail;
    if (!detail || !detail.playlist) return;
    const current = detail.playlist.id;
    if (id && id !== current) return;
    await loadDetail(current);
    if (state.detail !== detail) return;
    drawDetail();
  }

  async function loadChannels() {
    if (!state.detail || !state.detail.playlist) return;
    const detail = state.detail;
    const filters = detail.filters;
    const params = new URLSearchParams({
      limit: '50', offset: String((filters.page - 1) * 50), sort: filters.sort
    });
    if (filters.q) params.set('q', filters.q);
    if (filters.category) params.set('category', filters.category);
    if (filters.status) params.set('status', filters.status);
    const data = await api('/api/playlists/' + encodeURIComponent(detail.playlist.id) + '/channels?' + params.toString());
    if (state.detail !== detail) return;
    if (!data.items.length && data.total > 0 && filters.page > 1) {
      filters.page -= 1;
      return loadChannels();
    }
    detail.channels = data;
    detail.selected.clear();
    if (detail.tab === 'channels') drawChannelRows();
  }

  function drawDetail() {
    if (!state.detail || !state.detail.playlist) return;
    const playlist = state.detail.playlist;
    const tab = state.detail.tab;
    const categories = state.detail.categories.length;
    const sub = `${plural(playlist.channel_count, 'channel')} · ${plural(categories, 'category', 'categories')} · ${fmtCount(playlist.enabled_count)} enabled · Updated ${fmtAgo(playlist.updated_at)}`;
    const actions = `
      <button class="btn" data-act="playlist-menu" data-id="${esc(playlist.id)}" aria-label="Playlist actions">${ICONS.dots}Actions</button>
      <button class="btn btn-primary" data-act="import" data-id="${esc(playlist.id)}">${ICONS.upload}Import</button>
      <button class="btn" data-act="new-channel" data-id="${esc(playlist.id)}">${ICONS.plus}Add channel</button>`;
    const body = tab === 'categories' ? categoriesTab() : tab === 'settings' ? settingsTab() : channelsTab();
    pageEl.innerHTML = `
      <nav class="breadcrumb" aria-label="Breadcrumb">
        <a href="#/playlists">Playlists</a>${ICONS.chevronRightSmall}<span>${esc(playlist.name)}</span>
      </nav>
      ${pageHead(playlist.name, sub, actions)}
      <div class="tabs" role="tablist">
        <button class="tab ${tab === 'channels' ? 'active' : ''}" role="tab" aria-selected="${tab === 'channels'}" data-act="tab" data-tab="channels">Channels</button>
        <button class="tab ${tab === 'categories' ? 'active' : ''}" role="tab" aria-selected="${tab === 'categories'}" data-act="tab" data-tab="categories">Categories</button>
        <button class="tab ${tab === 'settings' ? 'active' : ''}" role="tab" aria-selected="${tab === 'settings'}" data-act="tab" data-tab="settings">Playlist settings</button>
      </div>
      ${body}`;
    if (tab === 'channels') {
      drawChannelRows();
      bindChannelControls();
    } else if (tab === 'settings') {
      bindSettingsForm();
    }
  }

  function channelsTab() {
    const filters = state.detail.filters;
    const categoryOptions = state.detail.categories.map((category) =>
      `<option value="${esc(category.name)}" ${filters.category === category.name ? 'selected' : ''}>${esc(category.name)} (${category.count})</option>`).join('');
    return `
      <div id="job-region"></div>
      <div class="toolbar">
        <div class="search">${ICONS.search}
          <input id="channel-search" type="search" placeholder="Search channels" value="${esc(filters.q)}" aria-label="Search channels">
        </div>
        <select data-pl-filter="category" aria-label="Filter by category">
          <option value="">All categories</option>${categoryOptions}
        </select>
        <select data-pl-filter="status" aria-label="Filter by status">
          <option value="">Any status</option>
          <option value="online" ${filters.status === 'online' ? 'selected' : ''}>Online</option>
          <option value="offline" ${filters.status === 'offline' ? 'selected' : ''}>Offline</option>
          <option value="unknown" ${filters.status === 'unknown' ? 'selected' : ''}>Not checked</option>
          <option value="warning" ${filters.status === 'warning' ? 'selected' : ''}>Expiring</option>
        </select>
        <select data-pl-filter="sort" aria-label="Sort channels">
          <option value="name" ${filters.sort === 'name' ? 'selected' : ''}>Name</option>
          <option value="category" ${filters.sort === 'category' ? 'selected' : ''}>Category</option>
          <option value="status" ${filters.sort === 'status' ? 'selected' : ''}>Status</option>
          <option value="latency" ${filters.sort === 'latency' ? 'selected' : ''}>Latency</option>
          <option value="updated" ${filters.sort === 'updated' ? 'selected' : ''}>Recently checked</option>
        </select>
        <span class="spacer"></span>
        <button class="btn" data-act="check-playlist" data-id="${esc(state.detail.playlist.id)}">${ICONS.refresh}Check streams</button>
      </div>
      <div class="bulkbar" id="bulkbar" hidden>
        <span class="count" id="bulk-count">0 selected</span>
        <button class="btn btn-sm" data-act="bulk-check">Check</button>
        <button class="btn btn-sm" data-act="bulk-enable">Enable</button>
        <button class="btn btn-sm" data-act="bulk-disable">Disable</button>
        <button class="btn btn-sm btn-danger" data-act="bulk-delete">Delete</button>
        <span class="spacer"></span>
        <button class="btn btn-sm btn-ghost" data-act="bulk-clear">Clear</button>
      </div>
      <div class="panel">
        <div class="table-wrap">
          <table class="channels-table">
            <thead><tr>
              <th class="check"><input type="checkbox" id="check-all" aria-label="Select all channels on this page"></th>
              <th>Channel</th><th class="col-hide-sm">Category</th><th>Status</th>
              <th class="num col-hide-md">Latency</th><th class="col-hide-md">Checked</th><th class="actions"></th>
            </tr></thead>
            <tbody id="channel-body"></tbody>
          </table>
        </div>
      </div>
      <div id="channel-pager"></div>`;
  }

  function bindChannelControls() {
    const search = $('#channel-search');
    if (search) {
      const onSearch = debounce(() => {
        state.detail.filters.q = search.value.trim();
        state.detail.filters.page = 1;
        loadChannels().catch((error) => toast(error.message, 'error'));
      }, 280);
      search.addEventListener('input', onSearch);
    }
    $$('[data-pl-filter]').forEach((select) => {
      select.addEventListener('change', () => {
        state.detail.filters[select.dataset.plFilter] = select.value;
        state.detail.filters.page = 1;
        loadChannels().catch((error) => toast(error.message, 'error'));
      });
    });
  }

  function drawChannelRows() {
    if (!state.detail) return;
    const body = $('#channel-body');
    const pager = $('#channel-pager');
    if (!body || !pager) return;
    const { items } = state.detail.channels;
    if (!items.length) {
      const filtered = state.detail.filters.q || state.detail.filters.category || state.detail.filters.status;
      body.innerHTML = `<tr><td colspan="7" class="cell-muted" style="padding:36px 16px;text-align:center">
        ${filtered ? 'No channels match these filters.' : 'This playlist has no channels yet. Use Import or Add channel.'}
      </td></tr>`;
      pager.innerHTML = '';
      syncSelection();
      return;
    }
    body.innerHTML = items.map((channel) => {
      const logo = safeUrl(channel.logo);
      const selected = state.detail.selected.has(channel.id);
      return `<tr class="${selected ? 'selected' : ''}">
        <td class="check"><input type="checkbox" data-select="${esc(channel.id)}" ${selected ? 'checked' : ''} aria-label="Select ${esc(channel.name)}"></td>
        <td>
          <div class="channel-cell">
            ${logo
              ? `<img class="logo" src="${logo}" alt="" loading="lazy" referrerpolicy="no-referrer">`
              : `<span class="logo logo-letter" aria-hidden="true">${esc((channel.name || '?').trim().charAt(0))}</span>`}
            <span class="channel-body">
              <a class="channel-name" href="#/playlists/${esc(channel.playlist_id)}" data-act="edit-channel" data-id="${esc(channel.id)}">${esc(channel.name)}</a>
              <span class="cell-sub">${esc(channel.tvg_id || (channel.chno ? 'No. ' + channel.chno : 'No EPG ID'))}${channel.enabled ? '' : ' · Disabled'}</span>
            </span>
          </div>
        </td>
        <td class="cell-muted col-hide-sm">${esc(channel.category || 'Uncategorized')}</td>
        <td>${statusInfo(channel.status, channel.status_note, channel.last_checked_at)}${channel.status === 'offline' && channel.last_error ? `<span class="cell-sub">${esc(channel.last_error)}</span>` : ''}</td>
        <td class="num col-hide-md">${fmtMs(channel.latency_ms)}</td>
        <td class="cell-muted col-hide-md">${channel.last_checked_at ? fmtAgo(channel.last_checked_at) : '—'}</td>
        <td class="actions"><button class="icon-btn" data-menu="channel" data-id="${esc(channel.id)}" aria-label="Channel actions">${ICONS.dots}</button></td>
      </tr>`;
    }).join('');
    pager.innerHTML = pagination(state.detail.channels.total, state.detail.filters.page, 50, 'pl-page')
      + (state.detail.channels.truncated ? '<p class="hint" style="padding:8px 2px">Showing the first 10,000 matching channels.</p>' : '');
    syncSelection();
  }

  function syncSelection() {
    const bar = $('#bulkbar');
    const countEl = $('#bulk-count');
    if (!bar || !state.detail) return;
    const count = state.detail.selected.size;
    bar.hidden = count === 0;
    if (countEl) countEl.textContent = count + ' selected';
    const boxes = $$('#channel-body input[data-select]');
    const all = $('#check-all');
    if (all) {
      const checkedOnPage = boxes.filter((box) => box.checked).length;
      all.checked = boxes.length > 0 && checkedOnPage === boxes.length;
      all.indeterminate = checkedOnPage > 0 && checkedOnPage < boxes.length;
    }
  }

  function toggleRowSelection(id, checked) {
    if (!state.detail) return;
    if (checked) state.detail.selected.add(id);
    else state.detail.selected.delete(id);
    const row = $('#channel-body input[data-select="' + CSS.escape(id) + '"]');
    if (row) row.closest('tr').classList.toggle('selected', checked);
    syncSelection();
  }

  async function runBulk(action, button) {
    const ids = Array.from(state.detail.selected);
    if (!ids.length) return;
    if (action === 'delete') {
      const ok = await confirmDialog({
        title: 'Delete channels',
        message: 'Delete ' + ids.length + ' selected channel' + (ids.length === 1 ? '' : 's') + '? This cannot be undone.',
        confirmLabel: 'Delete channels'
      });
      if (!ok) return;
    }
    if (action === 'check') {
      const result = await api('/api/channels/bulk', { method: 'POST', body: { ids, action } });
      const region = $('#job-region');
      if (region) region.innerHTML = '<div class="job-line"><span class="spinner"></span><span id="job-text">Checking channels…</span></div>';
      const job = await pollJob(result.job_id, (update) => {
        const text = $('#job-text');
        if (text) text.textContent = `Checking ${update.done} of ${update.total} · ${update.online} online · ${update.offline} offline`;
      });
      if (region) region.innerHTML = '';
      toast(`Check finished: ${job.online} online, ${job.offline} offline, ${job.unknown} unknown.`);
    } else {
      if (button) busy(button, true, 'Working');
      try {
        const result = await api('/api/channels/bulk', { method: 'POST', body: { ids, action } });
        if (action === 'delete') toast(plural(result.affected, 'channel') + ' deleted.');
        else toast(plural(result.affected, 'channel') + ' ' + (action === 'enable' ? 'enabled' : 'disabled') + '.');
      } finally {
        if (button) busy(button, false);
      }
    }
    await refreshDetail();
  }

  // ---------------------------------------------------------------------
  // Categories tab
  // ---------------------------------------------------------------------

  function categoriesTab() {
    const rows = state.detail.categories.map((category) => `
      <tr>
        <td class="cell-strong">${esc(category.name)}</td>
        <td class="num">${fmtCount(category.count)}</td>
        <td class="actions">
          <button class="icon-btn" data-menu="category" data-name="${esc(category.name)}" aria-label="Category actions">${ICONS.dots}</button>
        </td>
      </tr>`).join('');
    return `<div class="panel"><div class="table-wrap"><table>
      <thead><tr><th>Category</th><th class="num">Channels</th><th class="actions"></th></tr></thead>
      <tbody>${rows || '<tr><td colspan="3" class="cell-muted" style="padding:32px;text-align:center">No categories yet. Import or edit channels to create some.</td></tr>'}</tbody>
    </table></div></div>`;
  }

  function renameCategory(name) {
    const playlistId = state.detail && state.detail.playlist ? state.detail.playlist.id : '';
    openDialog({
      title: 'Rename category',
      subtitle: name,
      submitLabel: 'Rename',
      body: `<div class="field"><label for="cat-new">New name</label>
        <input id="cat-new" name="name" required maxlength="120" value="${esc(name)}"></div>`,
      onSubmit: async (form) => {
        const next = form.elements.name.value.trim();
        if (!next) throw new Error('Enter a category name.');
        await api('/api/playlists/' + encodeURIComponent(playlistId) + '/categories/rename',
          { method: 'POST', body: { from: name, to: next } });
        toast('Category renamed.');
        await refreshDetail(playlistId);
      }
    });
  }

  async function deleteCategory(name) {
    const playlistId = state.detail && state.detail.playlist ? state.detail.playlist.id : '';
    if (!playlistId) return;
    const ok = await confirmDialog({
      title: 'Delete category',
      message: 'Delete the category "' + name + '" and every channel in it?',
      confirmLabel: 'Delete category'
    });
    if (!ok) return;
    await api('/api/playlists/' + encodeURIComponent(playlistId) + '/categories/delete',
      { method: 'POST', body: { name } });
    toast('Category deleted.');
    await refreshDetail(playlistId);
  }

  // ---------------------------------------------------------------------
  // Playlist settings tab
  // ---------------------------------------------------------------------

  function settingsTab() {
    const playlist = state.detail.playlist;
    return `
      <form id="playlist-settings">
        <section class="section">
          <div class="section-head"><h2>Details</h2></div>
          <div class="section-body">
            <div class="form-narrow">
              <div class="field"><label for="set-name">Name</label>
                <input id="set-name" name="name" required maxlength="120" value="${esc(playlist.name)}"></div>
              <div class="field"><label for="set-desc">Description <span class="label-note">(optional)</span></label>
                <input id="set-desc" name="description" maxlength="500" value="${esc(playlist.description || '')}"></div>
              <div class="field"><label for="set-epg">EPG URL <span class="label-note">(optional)</span></label>
                <input id="set-epg" name="epg_url" type="url" maxlength="2000" value="${esc(playlist.epg_url || '')}" placeholder="https://example.com/guide.xml">
                <p class="hint">Written to the playlist header for IPTV players.</p></div>
            </div>
          </div>
          <div class="section-foot"><button class="btn btn-primary" type="submit">Save changes</button></div>
        </section>
      </form>

      <section class="section">
        <div class="section-head">
          <div><h2>Subscription link</h2><p class="section-sub">Anyone with this link can read this playlist.</p></div>
          <button class="btn btn-sm" data-act="rotate-share" data-id="${esc(playlist.id)}">${ICONS.refresh}Rotate</button>
        </div>
        <div class="section-body">
          <div class="link-row">
            <input id="share-url" type="text" readonly value="${esc(playlist.share_url)}" aria-label="Subscription URL">
            <button class="btn btn-sm" data-act="copy" data-copy="${esc(playlist.share_url)}">${ICONS.copy}Copy</button>
            <button class="btn btn-sm" data-act="copy" data-copy="${esc(playlist.share_url.replace(/\.m3u$/, '.m3u8'))}">${ICONS.copy}.m3u8</button>
            <a class="btn btn-sm" href="/api/playlists/${encodeURIComponent(playlist.id)}/export.m3u" download>${ICONS.download}M3U file</a>
          </div>
        </div>
      </section>

      <section class="section">
        <div class="section-head"><div><h2>Delete playlist</h2><p class="section-sub">Removes the playlist and all of its channels.</p></div></div>
        <div class="section-body">
          <button class="btn btn-danger" data-act="delete-playlist" data-id="${esc(playlist.id)}">${ICONS.trash}Delete playlist</button>
        </div>
      </section>`;
  }

  function bindSettingsForm() {
    const form = $('#playlist-settings');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const button = $('button[type="submit"]', form);
      const body = {
        name: form.elements.name.value.trim(),
        description: form.elements.description.value.trim(),
        epg_url: form.elements.epg_url.value.trim()
      };
      if (!body.name) { toast('Enter a playlist name.', 'error'); form.elements.name.focus(); return; }
      busy(button, true, 'Saving');
      try {
        await api('/api/playlists/' + encodeURIComponent(state.detail.playlist.id), { method: 'PATCH', body });
        toast('Playlist updated.');
        await refreshDetail();
      } catch (error) {
        toast(error.message, 'error');
        busy(button, false);
      }
    });
    const shareInput = $('#share-url');
    if (shareInput) shareInput.addEventListener('focus', () => shareInput.select());
  }

  // ---------------------------------------------------------------------
  // Channel editor (side panel)
  // ---------------------------------------------------------------------

  function openChannelPanel(channel, playlistId) {
    const isEdit = Boolean(channel);
    openPanel({
      title: isEdit ? 'Edit channel' : 'Add channel',
      subtitle: isEdit ? channel.name : 'New entry in this playlist',
      submitLabel: isEdit ? 'Save changes' : 'Add channel',
      body: `
        <div class="field"><label for="ch-name">Name</label>
          <input id="ch-name" name="name" required maxlength="300" value="${esc(channel ? channel.name : '')}"></div>
        <div class="field"><label for="ch-url">Stream URL</label>
          <textarea id="ch-url" name="url" required placeholder="https://example.com/live.m3u8">${esc(channel ? channel.url : '')}</textarea></div>
        <div class="field-row">
          <div class="field"><label for="ch-category">Category</label>
            <input id="ch-category" name="category" maxlength="120" list="category-options" value="${esc(channel ? channel.category : '')}" placeholder="Uncategorized">
            <datalist id="category-options">${(state.detail ? state.detail.categories : []).map((c) => `<option value="${esc(c.name)}">`).join('')}</datalist></div>
          <div class="field"><label for="ch-chno">Channel number</label>
            <input id="ch-chno" name="chno" maxlength="40" value="${esc(channel ? channel.chno : '')}"></div>
        </div>
        <div class="field-row">
          <div class="field"><label for="ch-tvg">EPG ID</label>
            <input id="ch-tvg" name="tvg_id" maxlength="200" value="${esc(channel ? channel.tvg_id : '')}"></div>
          <div class="field"><label for="ch-tvgname">EPG name</label>
            <input id="ch-tvgname" name="tvg_name" maxlength="200" value="${esc(channel ? channel.tvg_name : '')}"></div>
        </div>
        <div class="field"><label for="ch-logo">Logo URL</label>
          <input id="ch-logo" name="logo" type="url" maxlength="2000" value="${esc(channel ? channel.logo : '')}"></div>
        <div class="field-row">
          <div class="field"><label for="ch-ua">HTTP user agent</label>
            <input id="ch-ua" name="user_agent" maxlength="500" value="${esc(channel ? channel.user_agent : '')}"></div>
          <div class="field"><label for="ch-ref">HTTP referrer</label>
            <input id="ch-ref" name="referrer" type="url" maxlength="2000" value="${esc(channel ? channel.referrer : '')}"></div>
        </div>
        <label class="checkbox"><input type="checkbox" name="enabled" ${!channel || channel.enabled ? 'checked' : ''}>Enabled</label>`,
      onSubmit: async (form) => {
        const body = {
          name: form.elements.name.value.trim(), url: form.elements.url.value.trim(), category: form.elements.category.value.trim(),
          chno: form.elements.chno.value.trim(), tvg_id: form.elements.tvg_id.value.trim(), tvg_name: form.elements.tvg_name.value.trim(),
          logo: form.elements.logo.value.trim(), user_agent: form.elements.user_agent.value.trim(),
          referrer: form.elements.referrer.value.trim(), enabled: form.elements.enabled.checked
        };
        if (!body.name) throw new Error('Enter a channel name.');
        if (!body.url) throw new Error('Enter a stream URL.');
        if (isEdit) {
          await api('/api/channels/' + encodeURIComponent(channel.id), { method: 'PATCH', body });
          toast('Channel updated.');
        } else {
          await api('/api/playlists/' + encodeURIComponent(playlistId) + '/channels', { method: 'POST', body });
          toast('Channel added.');
        }
        await refreshDetail();
      }
    });
  }

  // ---------------------------------------------------------------------
  // Import
  // ---------------------------------------------------------------------

  function openImportDialog(playlistId) {
    let preview = null;
    let sourceMode = 'url';
    modal.innerHTML = `
      <form>
        <div class="dialog-head">
          <div><h2 id="modal-title">Import channels</h2>
          <p class="dialog-sub">Preview first. Duplicates are skipped by stream URL.</p></div>
          <button type="button" class="icon-btn" data-close aria-label="Close">${ICONS.x}</button>
        </div>
        <div class="dialog-body">
          <div class="alert alert-error dialog-error" hidden></div>
          <div id="import-step-1">
            <div class="tabs" role="tablist">
              <button type="button" class="tab active" data-mode="url">From URL</button>
              <button type="button" class="tab" data-mode="paste">Paste text</button>
              <button type="button" class="tab" data-mode="file">From file</button>
            </div>
            <div data-pane="url">
              <div class="field"><label for="import-url">Playlist URL</label>
                <input id="import-url" type="url" placeholder="https://example.com/playlist.m3u" spellcheck="false"></div>
            </div>
            <div data-pane="paste" hidden>
              <div class="field"><label for="import-text">M3U content</label>
                <textarea id="import-text" placeholder="#EXTM3U&#10;#EXTINF:-1 tvg-id=&quot;...&quot; group-title=&quot;News&quot;,Channel name&#10;https://.../live.m3u8" style="min-height:170px;font-family:var(--mono);font-size:11.5px"></textarea></div>
            </div>
            <div data-pane="file" hidden>
              <div class="field"><label for="import-file">M3U or M3U8 file</label>
                <input id="import-file" type="file" accept=".m3u,.m3u8,audio/x-mpegurl,text/plain"></div>
            </div>
            <p class="hint">Remote playlists are fetched by the server. Private network addresses are refused.</p>
          </div>
          <div id="import-step-2" hidden></div>
        </div>
        <div class="dialog-foot">
          <button type="button" class="btn" data-close>Cancel</button>
          <button type="submit" class="btn btn-primary" id="import-submit">Preview</button>
        </div>
      </form>`;
    const form = $('form', modal);
    const errorBox = $('.dialog-error', modal);
    const submit = $('#import-submit');
    $$('[data-close]', modal).forEach((button) => button.addEventListener('click', closeDialog));
    $$('.tab', modal).forEach((tab) => tab.addEventListener('click', () => {
      sourceMode = tab.dataset.mode;
      $$('.tab', modal).forEach((t) => t.classList.toggle('active', t === tab));
      $$('[data-pane]', modal).forEach((pane) => { pane.hidden = pane.dataset.pane !== sourceMode; });
    }));
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      if (preview) {
        const selected = $$('input[name="import-cat"]:checked', modal).map((box) => box.value);
        busy(submit, true, 'Importing');
        try {
          const payload = { categories: selected };
          if (preview.text !== null) payload.text = preview.text;
          else payload.url = preview.url;
          const result = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/import', {
            method: 'POST',
            body: payload
          });
          const summary = result.summary;
          toast(`Imported ${summary.imported} channels. ${summary.duplicates} duplicates skipped.`);
          closeDialog();
          await refreshDetail(playlistId);
        } catch (error) {
          errorBox.textContent = error.message;
          errorBox.hidden = false;
          busy(submit, false);
        }
        return;
      }
      let text = '';
      if (sourceMode === 'url') {
        const url = $('#import-url').value.trim();
        if (!url) { errorBox.textContent = 'Enter a playlist URL.'; errorBox.hidden = false; return; }
        busy(submit, true, 'Fetching');
        try {
          const data = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/import/preview',
            { method: 'POST', body: { url } });
          preview = { ...data, text: null, url };
          busy(submit, false);
          showImportPreview(preview);
        } catch (error) {
          errorBox.textContent = error.message;
          errorBox.hidden = false;
          busy(submit, false);
        }
        return;
      }
      if (sourceMode === 'paste') {
        text = $('#import-text').value;
        if (!text.trim()) { errorBox.textContent = 'Paste playlist text first.'; errorBox.hidden = false; return; }
      } else {
        const file = $('#import-file').files[0];
        if (!file) { errorBox.textContent = 'Choose a playlist file.'; errorBox.hidden = false; return; }
        text = await file.text();
      }
      busy(submit, true, 'Reading');
      try {
        const data = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/import/preview',
          { method: 'POST', body: { text } });
        preview = { ...data, text };
        busy(submit, false);
        showImportPreview(preview);
      } catch (error) {
        errorBox.textContent = error.message;
        errorBox.hidden = false;
        busy(submit, false);
      }
    });
    modal.showModal();
    $('#import-url').focus();

    function showImportPreview(data) {
      const categories = data.categories.map((category) => `
        <div class="category-row">
          <label><input type="checkbox" name="import-cat" value="${esc(category.name)}" checked>
            ${esc(category.name)}</label>
          <span class="count">${category.count}</span>
        </div>`).join('');
      $('#import-step-1').hidden = true;
      $('#import-step-2').hidden = false;
      $('#import-step-2').innerHTML = `
        <div class="import-summary">
          <div class="import-stat"><strong>${fmtCount(data.total)}</strong>channels found</div>
          <div class="import-stat"><strong>${fmtCount(data.new)}</strong>new</div>
          <div class="import-stat"><strong>${fmtCount(data.duplicates)}</strong>duplicates</div>
          <div class="import-stat"><strong>${fmtCount(data.categories.length)}</strong>categories</div>
        </div>
        ${data.epg_url ? `<p class="hint">EPG URL found: <span class="mono">${esc(data.epg_url)}</span>. It is added if the playlist has none.</p>` : ''}
        ${data.categories.length ? `<div class="field" style="margin-top:12px"><label>Categories to import</label>
          <div class="category-list">${categories}</div>
          <p class="hint"><button type="button" class="link-btn" data-act="toggle-all-categories">Select all / none</button></p></div>` : ''}
        <p class="hint">${data.sample.length ? 'Sample: ' + data.sample.slice(0, 5).map((c) => esc(c.name)).join(', ') : ''}</p>`;
      submit.textContent = 'Import ' + plural(data.new, 'channel');
      $$('#import-step-2 [data-act="toggle-all-categories"]').forEach((button) => {
        button.addEventListener('click', () => {
          const boxes = $$('#import-step-2 input[name="import-cat"]');
          const all = boxes.every((box) => box.checked);
          boxes.forEach((box) => { box.checked = !all; });
        });
      });
    }
  }

  // ---------------------------------------------------------------------
  // Stream preview
  // ---------------------------------------------------------------------

  function openPlayer(channel) {
    modal.innerHTML = `
      <div>
        <div class="dialog-head">
          <div><h2 id="modal-title">${esc(channel.name)}</h2>
          <p class="dialog-sub">${esc(channel.category || 'Uncategorized')}</p></div>
          <button type="button" class="icon-btn" data-close aria-label="Close">${ICONS.x}</button>
        </div>
        <div class="dialog-body">
          <div class="player-wrap"><video id="player" controls playsinline autoplay></video></div>
          <div class="player-status" id="player-status"><span class="spinner"></span>Starting preview…</div>
          <div class="player-actions">
            <button class="btn btn-sm" data-act="copy" data-copy="${esc(channel.url)}">${ICONS.copy}Copy stream URL</button>
            <a class="btn btn-sm" href="${safeUrl(channel.url)}" target="_blank" rel="noopener noreferrer">${ICONS.external}Open direct</a>
          </div>
        </div>
      </div>`;
    $$('[data-close]', modal).forEach((button) => button.addEventListener('click', closeDialog));
    modal.showModal();
    const video = $('#player');
    const status = $('#player-status');
    let hls = null;
    const source = '/api/proxy?url=' + encodeURIComponent(channel.url)
      + (channel.user_agent ? '&ua=' + encodeURIComponent(channel.user_agent) : '')
      + (channel.referrer ? '&ref=' + encodeURIComponent(channel.referrer) : '');
    const fail = (message) => {
      status.innerHTML = '<span class="status status-offline">Preview unavailable</span><span>' + esc(message) + '</span>';
    };
    if (window.Hls && window.Hls.isSupported()) {
      hls = new window.Hls({ maxBufferLength: 20, enableWorker: true });
      hls.loadSource(source);
      hls.attachMedia(video);
      hls.on(window.Hls.Events.MANIFEST_PARSED, () => {
        status.textContent = 'Connected. The stream may start muted until you press play.';
        video.play().catch(() => {});
      });
      hls.on(window.Hls.Events.ERROR, (event, data) => {
        if (data && data.fatal) {
          const message = data.type === 'networkError' ? 'The stream server did not return playable video.'
            : data.type === 'mediaError' ? 'The browser could not decode this stream.' : 'The stream could not be loaded.';
          fail(message);
          hls.destroy();
          hls = null;
        }
      });
    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = source;
      video.addEventListener('loadedmetadata', () => { status.textContent = 'Connected.'; video.play().catch(() => {}); }, { once: true });
      video.addEventListener('error', () => fail('The browser could not play this stream.'), { once: true });
    } else {
      fail('This browser does not support HLS playback.');
    }
    modal.addEventListener('close', () => {
      if (hls) { hls.destroy(); hls = null; }
      video.removeAttribute('src');
      video.load();
    }, { once: true });
  }

  function loadHls() {
    if (window.Hls) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://cdn.jsdelivr.net/npm/hls.js@1.5.17/dist/hls.min.js';
      script.onload = resolve;
      script.onerror = () => reject(new Error('The HLS player library could not be loaded.'));
      document.head.appendChild(script);
    });
  }

  // ---------------------------------------------------------------------
  // Sources
  // ---------------------------------------------------------------------

  async function renderSources(seq) {
    const header = pageHead('Sources', 'Subscription URLs that can refresh signed channel links.',
      '<a class="btn" href="#/finder">' + ICONS.search + 'Find sources</a>' +
      '<button class="btn btn-primary" data-act="new-source">' + ICONS.plus + 'Add source</button>');
    pageEl.innerHTML = header + loadingPage();
    const data = await api('/api/sources');
    if (seq !== routeSeq) return;
    state.sources = data.items;
    if (!data.items.length) {
      pageEl.innerHTML = header + emptyState('No sources yet',
        'Add a provider subscription URL. Syncing it updates channel links without deleting your playlist.',
        '<button class="btn btn-primary" data-act="new-source">' + ICONS.plus + 'Add source</button>', ICONS.link);
      return;
    }
    const rows = data.items.map((source) => `
      <tr>
        <td><span class="cell-strong">${esc(source.name)}</span>
          ${source.last_error ? `<span class="cell-sub" style="color:var(--error)">${esc(source.last_error)}</span>` : ''}</td>
        <td class="cell-mono col-hide-sm"><span class="truncate" title="${esc(source.url)}">${esc(source.url)}</span></td>
        <td class="num">${fmtCount(source.linked_channels || 0)}</td>
        <td class="cell-muted col-hide-md">${source.last_synced_at ? fmtAgo(source.last_synced_at) : 'Never'}</td>
        <td>${source.enabled ? '<span class="status status-online">Enabled</span>' : '<span class="status status-unknown">Disabled</span>'}</td>
        <td class="actions"><button class="icon-btn" data-menu="source" data-id="${esc(source.id)}" aria-label="Source actions">${ICONS.dots}</button></td>
      </tr>`).join('');
    pageEl.innerHTML = header + `
      <div class="panel"><div class="table-wrap"><table>
        <thead><tr><th>Name</th><th class="col-hide-sm">URL</th><th class="num">Channels</th>
          <th class="col-hide-md">Last sync</th><th>Status</th><th class="actions"></th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div></div>
      <p class="hint">Enabled sources are refreshed automatically every few hours. A failed sync never replaces a stored stream URL.</p>`;
  }

  function openSourceDialog(source) {
    openDialog({
      title: source ? 'Edit source' : 'Add source',
      submitLabel: source ? 'Save changes' : 'Add source',
      body: `
        <div class="field"><label for="src-name">Name</label>
          <input id="src-name" name="name" required maxlength="120" value="${esc(source ? source.name : '')}" placeholder="Provider name"></div>
        <div class="field"><label for="src-url">Playlist URL</label>
          <input id="src-url" name="url" type="url" required maxlength="2000" value="${esc(source ? source.url : '')}" placeholder="https://provider.example/subscription.m3u"></div>
        <p class="hint">The URL is fetched by the server. Only http and https are accepted.</p>`,
      onSubmit: async (form) => {
        const body = { name: form.elements.name.value.trim(), url: form.elements.url.value.trim() };
        if (!body.name) throw new Error('Enter a source name.');
        if (source) {
          await api('/api/sources/' + encodeURIComponent(source.id), { method: 'PATCH', body });
          toast('Source updated.');
        } else {
          await api('/api/sources', { method: 'POST', body });
          toast('Source added.');
        }
        await renderSources(routeSeq);
      }
    });
  }

  function openSyncDialog(source) {
    const options = state.playlists.map((playlist) =>
      `<option value="${esc(playlist.id)}">${esc(playlist.name)}</option>`).join('');
    openDialog({
      title: 'Sync source',
      subtitle: source.name,
      submitLabel: 'Sync now',
      body: `
        <div class="field"><label for="sync-playlist">Playlist</label>
          <select id="sync-playlist" name="playlist_id" required>${options || '<option value="">No playlists</option>'}</select></div>
        <p class="hint">New channels are added. Matching channels get the provider's fresh URL. Nothing is deleted.</p>`,
      onSubmit: async (form) => {
        const playlistId = form.elements.playlist_id.value;
        if (!playlistId) throw new Error('Create a playlist first.');
        const result = await api('/api/sources/' + encodeURIComponent(source.id) + '/sync',
          { method: 'POST', body: { playlist_id: playlistId } });
        const summary = result.summary;
        toast(`Sync finished: ${summary.added} added, ${summary.updated} updated.`);
        await renderSources(routeSeq);
      }
    });
  }

  async function deleteSource(source) {
    const ok = await confirmDialog({
      title: 'Delete source',
      message: 'Remove the source "' + source.name + '"? Channels already imported stay in their playlists.',
      confirmLabel: 'Delete source'
    });
    if (!ok) return;
    await api('/api/sources/' + encodeURIComponent(source.id), { method: 'DELETE' });
    toast('Source deleted.');
    await renderSources(routeSeq);
  }

  // ---------------------------------------------------------------------
  // Source finder (Televizio, GitHub, web, bulk and deep search)
  // ---------------------------------------------------------------------

  function finderPlaylist() {
    const select = $('#finder-playlist');
    const value = select ? select.value : '';
    if (!value) toast('Create a playlist first.', 'error');
    return value;
  }

  function channelsToM3u(items) {
    const lines = ['#EXTM3U'];
    for (const item of items || []) {
      if (!item || !item.url) continue;
      const attrs = [];
      if (item.tvg_id) attrs.push('tvg-id="' + String(item.tvg_id).replace(/"/g, '') + '"');
      if (item.logo) attrs.push('tvg-logo="' + String(item.logo).replace(/"/g, '') + '"');
      attrs.push('group-title="' + String(item.category || 'Live TV').replace(/"/g, '') + '"');
      const name = String(item.name || item.requested_name || 'Channel').replace(/[\r\n]+/g, ' ');
      lines.push('#EXTINF:-1 ' + attrs.join(' ') + ',' + name);
      if (item.referrer) lines.push('#EXTVLCOPT:http-referrer=' + item.referrer);
      if (item.user_agent) lines.push('#EXTVLCOPT:http-user-agent=' + item.user_agent);
      lines.push(item.url);
    }
    return lines.length > 1 ? lines.join('\n') + '\n' : '';
  }

  function finderStatus(item) {
    if (item.status === 'online') {
      return '<span class="status status-online">Online' + (item.latency_ms ? ' ' + fmtMs(item.latency_ms) : '') + '</span>';
    }
    if (item.status === 'offline') return '<span class="status status-offline">Offline</span>';
    if (item.status === 'not_found') return '<span class="status status-unknown">Not found</span>';
    return '<span class="status status-unknown">Not checked</span>';
  }

  function foundRows(sources, key) {
    return sources.map((item, index) => `
      <tr>
        <td><span class="cell-strong">${esc(item.name)}</span>
          <span class="cell-sub">${esc(item.source || '')}${item.confidence ? ' · ' + item.confidence + '%' : ''}</span></td>
        <td>${finderStatus(item)}</td>
        <td class="cell-mono col-hide-sm"><span class="truncate" title="${esc(item.url)}">${esc(item.url)}</span></td>
        <td class="actions"><button class="btn btn-sm" data-act="finder-add" data-key="${key}" data-idx="${index}">${ICONS.plus}Add</button></td>
      </tr>`).join('');
  }

  function foundTable(sources, key) {
    return `<div class="panel"><div class="table-wrap"><table>
      <thead><tr><th>Channel</th><th>Status</th><th class="col-hide-sm">Stream URL</th><th class="actions"></th></tr></thead>
      <tbody>${foundRows(sources, key)}</tbody></table></div></div>`;
  }

  async function renderFinder(seq) {
    await ensurePlaylists();
    if (seq !== routeSeq) return;
    const finder = state.finder;
    const playlistOptions = state.playlists.map((playlist) =>
      `<option value="${esc(playlist.id)}">${esc(playlist.name)}</option>`).join('');
    const pane = (key) => finder.tab === key ? '' : ' hidden';
    pageEl.innerHTML = pageHead('Source finder',
      'Find live stream links by channel name from Televizio, GitHub and the open web.') + `
      <div class="tabs" role="tablist">
        <button class="tab ${finder.tab === 'single' ? 'active' : ''}" data-act="finder-tab" data-tab="single">Single channel</button>
        <button class="tab ${finder.tab === 'bulk' ? 'active' : ''}" data-act="finder-tab" data-tab="bulk">Bulk names</button>
        <button class="tab ${finder.tab === 'gh' ? 'active' : ''}" data-act="finder-tab" data-tab="gh">GitHub &amp; web</button>
      </div>
      <div class="panel finder-panel">
        <div class="finder-target">
          <label for="finder-playlist">Add to playlist</label>
          <select id="finder-playlist">${playlistOptions || '<option value="">No playlists</option>'}</select>
          ${state.playlists.length ? '' : '<span class="hint">Create a playlist first to add found channels.</span>'}
        </div>
        <div data-pane="single"${pane('single')}>
          <div class="finder-form">
            <div class="field"><label for="finder-q">Channel name</label>
              <input id="finder-q" type="text" maxlength="120" placeholder="e.g. BBC One, Rossiya 1, Arena Sport"></div>
            <div class="check-row">
              <label class="checkbox"><input type="checkbox" id="finder-tv" checked> Televizio live</label>
              <label class="checkbox"><input type="checkbox" id="finder-web" checked> Web search</label>
              <label class="checkbox"><input type="checkbox" id="finder-gh" checked> GitHub code</label>
              <label class="checkbox"><input type="checkbox" id="finder-probe" checked> Probe live</label>
              <label class="checkbox"><input type="checkbox" id="finder-strict" checked> Strict match</label>
            </div>
            <button class="btn btn-primary" id="btn-finder-search" type="button">${ICONS.search}Search sources</button>
          </div>
          <div id="finder-single-results" class="finder-results"></div>
        </div>
        <div data-pane="bulk"${pane('bulk')}>
          <div class="finder-form">
            <div class="field"><label for="bulk-names">Channel names <span class="label-note">(one per line, up to 100)</span></label>
              <textarea id="bulk-names" placeholder="One channel name per line"></textarea></div>
            <div class="check-row">
              <label class="checkbox"><input type="checkbox" id="bulk-tv" checked> Televizio live</label>
              <label class="checkbox"><input type="checkbox" id="bulk-web" checked> Web search</label>
              <label class="checkbox"><input type="checkbox" id="bulk-gh" checked> GitHub code</label>
              <label class="checkbox"><input type="checkbox" id="bulk-probe" checked> Probe live</label>
              <label class="checkbox"><input type="checkbox" id="bulk-strict" checked> Strict match</label>
            </div>
            <button class="btn btn-primary" id="btn-bulk-search" type="button">${ICONS.search}Search names</button>
            <span id="bulk-progress" class="hint"></span>
          </div>
          <div id="bulk-results" class="finder-results"></div>
          <div style="margin-top:12px"><button class="btn" id="btn-bulk-import" type="button" hidden>${ICONS.upload}Import all found</button></div>
        </div>
        <div data-pane="gh"${pane('gh')}>
          <div class="finder-form">
            <div class="field"><label for="gh-q">Channel or keyword</label>
              <input id="gh-q" type="text" maxlength="80" placeholder="e.g. sport, news, albania, lithuania"></div>
            <button class="btn btn-primary" id="btn-gh-search" type="button">${ICONS.search}Search GitHub &amp; web</button>
          </div>
          <div id="gh-results" class="finder-results"></div>
        </div>
      </div>`;
    bindFinder();
  }

  function bindFinder() {
    const singleBtn = $('#btn-finder-search');
    if (singleBtn) singleBtn.addEventListener('click', () => runDeepFinder(singleBtn).catch((error) => toast(error.message, 'error')));
    const bulkBtn = $('#btn-bulk-search');
    if (bulkBtn) bulkBtn.addEventListener('click', () => runBulkFinder(bulkBtn).catch((error) => toast(error.message, 'error')));
    const ghBtn = $('#btn-gh-search');
    if (ghBtn) ghBtn.addEventListener('click', () => runGithubFinder(ghBtn).catch((error) => toast(error.message, 'error')));
    const importBtn = $('#btn-bulk-import');
    if (importBtn) importBtn.addEventListener('click', () => importBulkFound(importBtn).catch((error) => toast(error.message, 'error')));
    const input = $('#finder-q');
    if (input) input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') { event.preventDefault(); runDeepFinder(singleBtn).catch((error) => toast(error.message, 'error')); }
    });
  }

  async function runDeepFinder(button) {
    const input = $('#finder-q');
    const q = input ? input.value.trim() : '';
    if (!q) { toast('Enter a channel name.', 'error'); return; }
    const params = new URLSearchParams({
      q,
      probe: $('#finder-probe') && $('#finder-probe').checked ? '1' : '0',
      include_televizo: $('#finder-tv') && $('#finder-tv').checked ? '1' : '0',
      include_web: $('#finder-web') && $('#finder-web').checked ? '1' : '0',
      include_github: $('#finder-gh') && $('#finder-gh').checked ? '1' : '0',
      strict: $('#finder-strict') && $('#finder-strict').checked ? '1' : '0'
    });
    const wrap = $('#finder-single-results');
    busy(button, true, 'Searching');
    if (wrap) wrap.innerHTML = '<div class="loading-block"><span class="spinner" aria-label="Searching"></span></div>';
    try {
      const data = await api('/api/sources/search?' + params.toString());
      const sources = data.sources || [];
      state.finder.sources.single = sources;
      if (!wrap) return;
      wrap.innerHTML = sources.length
        ? `<h3 class="section-title">Results (${sources.length})</h3>` + foundTable(sources, 'single')
        : emptyState('No sources found', 'Try a shorter name, clear Strict match or enable more engines.', '', ICONS.search);
    } catch (error) {
      if (wrap) wrap.innerHTML = `<div class="alert alert-error">${esc(error.message)}</div>`;
    } finally {
      busy(button, false);
    }
  }

  function renderBulkResults(results) {
    const wrap = $('#bulk-results');
    if (!wrap) return;
    if (!results.length) { wrap.innerHTML = ''; return; }
    wrap.innerHTML = `<div class="panel"><div class="table-wrap"><table>
      <thead><tr><th>Requested</th><th>Best match</th><th>Status</th><th>Source</th><th class="col-hide-sm">Stream URL</th></tr></thead>
      <tbody>${results.map((item) => `
        <tr>
          <td>${esc(item.requested_name)}</td>
          <td><span class="cell-strong">${esc(item.name || '—')}</span>${item.options_count > 1 ? `<span class="cell-sub">${item.options_count} options</span>` : ''}</td>
          <td>${finderStatus(item)}</td>
          <td>${esc(item.source || '—')}</td>
          <td class="cell-mono col-hide-sm"><span class="truncate" title="${esc(item.url || '')}">${esc(item.url || '—')}</span></td>
        </tr>`).join('')}</tbody></table></div></div>`;
  }

  async function runBulkFinder(button) {
    const area = $('#bulk-names');
    const raw = area ? area.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean) : [];
    const names = [];
    for (const name of raw) if (!names.includes(name)) names.push(name);
    if (!names.length) { toast('Enter at least one channel name.', 'error'); return; }
    if (names.length > 100) { toast('Only the first 100 names are searched.', 'error'); names.length = 100; }
    const wrap = $('#bulk-results');
    const progress = $('#bulk-progress');
    const importBtn = $('#btn-bulk-import');
    if (importBtn) importBtn.hidden = true;
    const options = {
      probe_live: $('#bulk-probe') && $('#bulk-probe').checked,
      include_televizo: $('#bulk-tv') && $('#bulk-tv').checked,
      include_web: $('#bulk-web') && $('#bulk-web').checked,
      include_github: $('#bulk-gh') && $('#bulk-gh').checked,
      strict: $('#bulk-strict') && $('#bulk-strict').checked
    };
    const results = [];
    state.finder.bulkResults = results;
    busy(button, true, 'Searching');
    try {
      for (let index = 0; index < names.length; index += 8) {
        const chunk = names.slice(index, index + 8);
        if (progress) progress.textContent = 'Searching ' + (index + 1) + '–' + Math.min(index + 8, names.length) + ' of ' + names.length + '…';
        const data = await api('/api/sources/bulk-search', { method: 'POST', body: { names: chunk, ...options } });
        results.push(...(data.results || []));
        state.finder.bulkResults = results;
        renderBulkResults(results);
      }
      const found = results.filter((item) => item.found).length;
      if (progress) progress.textContent = 'Done: ' + found + ' of ' + results.length + ' names have a match.';
      if (importBtn) importBtn.hidden = found === 0;
    } catch (error) {
      if (progress) progress.textContent = '';
      if (wrap) wrap.innerHTML = `<div class="alert alert-error">${esc(error.message)}</div>`;
    } finally {
      busy(button, false);
    }
  }

  async function importBulkFound(button) {
    const playlistId = finderPlaylist();
    if (!playlistId) return;
    const items = (state.finder.bulkResults || []).filter((item) => item.found && item.url);
    const text = channelsToM3u(items);
    if (!text) { toast('No found channels to import.', 'error'); return; }
    busy(button, true, 'Importing');
    try {
      const result = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/import', { method: 'POST', body: { text } });
      toast('Imported ' + result.summary.imported + ' channels. ' + result.summary.duplicates + ' duplicates skipped.');
    } finally {
      busy(button, false);
    }
  }

  async function addFoundSource(item) {
    const playlistId = finderPlaylist();
    if (!playlistId) return;
    await api('/api/playlists/' + encodeURIComponent(playlistId) + '/channels', {
      method: 'POST',
      body: {
        name: item.name || item.query_name || 'Channel', url: item.url,
        category: item.category || 'Live TV', logo: item.logo || '',
        tvg_id: item.tvg_id || '', user_agent: item.user_agent || '',
        referrer: item.referrer || ''
      }
    });
    toast('Channel added to the playlist.');
  }

  async function runGithubFinder(button) {
    const input = $('#gh-q');
    const q = input ? input.value.trim() : '';
    if (!q) { toast('Enter a channel name or keyword.', 'error'); return; }
    const wrap = $('#gh-results');
    busy(button, true, 'Searching');
    if (wrap) wrap.innerHTML = '<div class="loading-block"><span class="spinner" aria-label="Searching"></span></div>';
    try {
      const [reposResult, webResult] = await Promise.allSettled([
        api('/api/github/search-repos?q=' + encodeURIComponent(q)),
        api('/api/sources/web-search?q=' + encodeURIComponent(q) + '&probe=1')
      ]);
      const repos = reposResult.status === 'fulfilled' ? (reposResult.value.repositories || []) : [];
      const web = webResult.status === 'fulfilled' ? (webResult.value.sources || []) : [];
      state.finder.sources.gh = web;
      state.finder.ghRepos = repos;
      if (!wrap) return;
      let html = '';
      if (web.length) {
        html += `<h3 class="section-title">Web streams (${web.length})</h3>` + foundTable(web, 'gh');
      }
      if (repos.length) {
        html += `<h3 class="section-title" style="margin-top:18px">GitHub repositories (${repos.length})</h3>`;
        html += repos.map((repo, repoIndex) => `
          <div class="panel repo-card">
            <div class="repo-head">
              <a href="${safeUrl(repo.html_url)}" target="_blank" rel="noopener noreferrer">${esc(repo.full_name)}</a>
              <span class="cell-muted"> · ${fmtCount(repo.stars)} stars</span>
              ${repo.description ? `<div class="cell-sub">${esc(repo.description)}</div>` : ''}
            </div>
            ${(repo.files || []).length ? `<div class="repo-files">${repo.files.map((file, fileIndex) => `
              <div class="repo-file">
                <span class="mono">${esc(file.name)}</span>
                <span class="repo-file-actions">
                  <button class="btn btn-sm" type="button" data-act="gh-inspect" data-idx="${repoIndex}" data-file="${fileIndex}">Inspect</button>
                  <button class="btn btn-sm" type="button" data-act="gh-import" data-idx="${repoIndex}" data-file="${fileIndex}">Import</button>
                  <button class="btn btn-sm" type="button" data-act="gh-source" data-idx="${repoIndex}" data-file="${fileIndex}">Connect source</button>
                </span>
              </div>`).join('')}</div>` : '<p class="hint" style="padding:10px 12px">No .m3u files in the repository root.</p>'}
          </div>`).join('');
      }
      wrap.innerHTML = html || emptyState('No results', 'Try a broader keyword such as news, sport or a country name.', '', ICONS.search);
    } catch (error) {
      if (wrap) wrap.innerHTML = `<div class="alert alert-error">${esc(error.message)}</div>`;
    } finally {
      busy(button, false);
    }
  }

  function githubFile(repoIndex, fileIndex) {
    const repo = state.finder.ghRepos[Number(repoIndex)];
    const file = repo && repo.files ? repo.files[Number(fileIndex)] : null;
    if (!repo || !file) throw new Error('That file is no longer in the results.');
    return { repo, file };
  }

  async function importGithubFile(repo, file) {
    const playlistId = finderPlaylist();
    if (!playlistId) return;
    const data = await api('/api/github/preview-playlist', { method: 'POST', body: { url: file.download_url } });
    const text = channelsToM3u(data.channels || []);
    if (!text) { toast('No channels found in that playlist.', 'error'); return; }
    const result = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/import', { method: 'POST', body: { text } });
    toast('Imported ' + result.summary.imported + ' channels. ' + result.summary.duplicates + ' duplicates skipped.');
  }

  function inspectGithubFile(repo, file) {
    let data = null;
    openDialog({
      title: 'Inspect playlist',
      subtitle: repo.full_name + ' / ' + file.name,
      submitLabel: 'Import all',
      body: loadingPage(),
      onSubmit: async () => {
        const playlistId = finderPlaylist();
        if (!playlistId) throw new Error('Create a playlist first.');
        const text = channelsToM3u((data && data.channels) || []);
        if (!text) throw new Error('No channels found in that playlist.');
        const result = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/import', { method: 'POST', body: { text } });
        toast('Imported ' + result.summary.imported + ' channels. ' + result.summary.duplicates + ' duplicates skipped.');
        return false;
      }
    });
    api('/api/github/preview-playlist', { method: 'POST', body: { url: file.download_url } }).then((preview) => {
      data = preview;
      const body = $('.dialog-body', modal);
      if (!body) return;
      const channels = preview.channels || [];
      body.innerHTML = `<p class="hint">${fmtCount(preview.total_channels)} channels found${preview.total_channels > channels.length ? ' (showing the first ' + channels.length + ')' : ''}.</p>` +
        (channels.length ? `<div class="panel scroll" style="margin-top:10px"><div class="table-wrap"><table>
          <thead><tr><th>Name</th><th class="col-hide-sm">Category</th><th class="col-hide-sm">URL</th></tr></thead>
          <tbody>${channels.map((channel) => `<tr><td>${esc(channel.name)}</td><td class="col-hide-sm">${esc(channel.category || '')}</td><td class="cell-mono col-hide-sm"><span class="truncate" title="${esc(channel.url)}">${esc(channel.url)}</span></td></tr>`).join('')}</tbody>
        </table></div></div>` : '<p class="hint">No channels found.</p>');
    }).catch((error) => {
      const body = $('.dialog-body', modal);
      if (body) body.innerHTML = `<div class="alert alert-error">${esc(error.message)}</div>`;
    });
  }

  async function connectGithubSource(repo, file) {
    const name = (repo.full_name + ' (' + file.name + ')').slice(0, 120);
    await api('/api/sources', { method: 'POST', body: { name, url: file.download_url } });
    toast('Source added. Sync it into a playlist from the Sources page.');
  }

  // ---------------------------------------------------------------------
  // Stream monitoring
  // ---------------------------------------------------------------------

  async function renderMonitor(seq) {
    const monitor = state.monitor;
    if (!state.playlists.length) {
      try { state.playlists = (await api('/api/playlists')).items; } catch (error) { /* handled by the empty table */ }
    }
    if (seq !== routeSeq) return;
    const playlistOptions = state.playlists.map((playlist) =>
      `<option value="${esc(playlist.id)}" ${monitor.playlist === playlist.id ? 'selected' : ''}>${esc(playlist.name)}</option>`).join('');
    pageEl.innerHTML = pageHead('Stream monitoring', 'Verify that channels actually return playable media.',
      '<button class="btn" data-act="monitor-refresh">' + ICONS.refresh + 'Refresh</button>' +
      '<button class="btn btn-primary" data-act="monitor-check-all">' + ICONS.check + 'Check all channels</button>') + `
      <div id="monitor-summary" class="meta">
        <div class="meta-cell"><div class="meta-label">Channels</div><div class="meta-value">—</div></div>
      </div>
      <div id="monitor-job"></div>
      <div class="toolbar">
        <div class="search">${ICONS.search}
          <input id="monitor-search" type="search" placeholder="Search channels" value="${esc(monitor.q)}" aria-label="Search monitored channels"></div>
        <select id="monitor-playlist" aria-label="Playlist"><option value="">All playlists</option>${playlistOptions}</select>
        <select id="monitor-status" aria-label="Status">
          <option value="attention" ${monitor.status === 'attention' ? 'selected' : ''}>Needs attention</option>
          <option value="" ${monitor.status === '' ? 'selected' : ''}>All channels</option>
          <option value="online" ${monitor.status === 'online' ? 'selected' : ''}>Online</option>
          <option value="offline" ${monitor.status === 'offline' ? 'selected' : ''}>Offline</option>
          <option value="unknown" ${monitor.status === 'unknown' ? 'selected' : ''}>Not checked</option>
          <option value="warning" ${monitor.status === 'warning' ? 'selected' : ''}>Expiring</option>
        </select>
        <select id="monitor-sort" aria-label="Sort">
          <option value="status" ${monitor.sort === 'status' ? 'selected' : ''}>Attention first</option>
          <option value="name" ${monitor.sort === 'name' ? 'selected' : ''}>Name</option>
          <option value="latency" ${monitor.sort === 'latency' ? 'selected' : ''}>Slowest first</option>
        </select>
      </div>
      <div class="panel"><div class="table-wrap"><table class="search-table">
        <thead><tr><th>Channel</th><th class="col-hide-sm">Playlist</th><th>Status</th>
          <th class="num col-hide-md">Latency</th><th class="col-hide-md">Last checked</th><th class="actions"></th></tr></thead>
        <tbody id="monitor-body"></tbody>
      </table></div></div>
      <div id="monitor-pager"></div>`;
    bindMonitorControls();
    await Promise.all([loadMonitor(), loadMonitorSummary()]);
  }

  function bindMonitorControls() {
    const search = $('#monitor-search');
    search.addEventListener('input', debounce(() => {
      state.monitor.q = search.value.trim();
      state.monitor.page = 1;
      loadMonitor().catch((error) => toast(error.message, 'error'));
    }, 280));
    [['#monitor-playlist', 'playlist'], ['#monitor-status', 'status'], ['#monitor-sort', 'sort']].forEach(([selector, key]) => {
      $(selector).addEventListener('change', (event) => {
        state.monitor[key] = event.target.value;
        state.monitor.page = 1;
        loadMonitor().catch((error) => toast(error.message, 'error'));
      });
    });
  }

  async function loadMonitorSummary() {
    try {
      const data = await api('/api/admin/overview');
      const summary = $('#monitor-summary');
      if (!summary) return;
      const last = data.last_health;
      summary.innerHTML = `
        <div class="meta-cell"><div class="meta-label">Channels</div><div class="meta-value">${fmtCount(data.channels)}</div>
          <div class="meta-note">${fmtCount(data.channels_enabled)} enabled</div></div>
        <div class="meta-cell"><div class="meta-label">Online</div><div class="meta-value">${fmtCount(data.status_counts.online)}</div>
          <div class="meta-note">last stored result</div></div>
        <div class="meta-cell"><div class="meta-label">Offline</div><div class="meta-value">${fmtCount(data.status_counts.offline)}</div>
          <div class="meta-note">last stored result</div></div>
        <div class="meta-cell"><div class="meta-label">Unknown</div><div class="meta-value">${fmtCount(data.status_counts.unknown)}</div>
          <div class="meta-note">never checked or stale</div></div>
        <div class="meta-cell"><div class="meta-label">Last check</div><div class="meta-value small">${last ? fmtAgo(last.ran_at) : 'Never'}</div>
          <div class="meta-note">${last ? plural(last.total_checked, 'channel') + ' checked' : 'Run a check to start'}</div></div>`;
    } catch (error) { /* summary is optional */ }
  }

  async function loadMonitor() {
    const monitor = state.monitor;
    const params = new URLSearchParams({
      limit: '50', offset: String((monitor.page - 1) * 50), sort: monitor.sort, status: monitor.status
    });
    if (monitor.q) params.set('q', monitor.q);
    if (monitor.playlist) params.set('playlist', monitor.playlist);
    const data = await api('/api/monitor?' + params.toString());
    const body = $('#monitor-body');
    const pager = $('#monitor-pager');
    if (!body) return;
    if (!data.items.length) {
      body.innerHTML = `<tr><td colspan="6" class="cell-muted" style="padding:32px;text-align:center">
        No channels match this filter.${monitor.status === 'attention' ? ' Nothing needs attention right now.' : ''}</td></tr>`;
      pager.innerHTML = '';
      return;
    }
    monitor.items = data.items;
    monitor.total = data.total;
    body.innerHTML = data.items.map((channel) => `
      <tr>
        <td><span class="cell-strong">${esc(channel.name)}</span>
          <span class="cell-sub">${esc(channel.category || 'Uncategorized')}</span></td>
        <td class="cell-muted col-hide-sm">${esc(channel.playlist_name || '—')}</td>
        <td>${statusInfo(channel.status, channel.status_note, channel.last_checked_at)}${channel.last_error ? `<span class="cell-sub">${esc(channel.last_error)}</span>` : ''}</td>
        <td class="num col-hide-md">${fmtMs(channel.latency_ms)}</td>
        <td class="cell-muted col-hide-md">${channel.last_checked_at ? fmtAgo(channel.last_checked_at) : '—'}</td>
        <td class="actions"><button class="icon-btn" data-menu="monitor-channel" data-id="${esc(channel.id)}" aria-label="Channel actions">${ICONS.dots}</button></td>
      </tr>`).join('');
    pager.innerHTML = pagination(data.total, monitor.page, 50, 'monitor-page');
  }

  function showJobLine(regionId, textId, text) {
    const region = $('#' + regionId);
    if (!region) return;
    region.innerHTML = `<div class="job-line"><span class="spinner"></span><span id="${textId}">${esc(text)}</span></div>`;
  }

  async function checkAllChannels(button) {
    busy(button, true, 'Starting');
    try {
      const result = await api('/api/admin/check-all', { method: 'POST' });
      busy(button, false);
      showJobLine('monitor-job', 'monitor-job-text', 'Checking channels…');
      const job = await pollJob(result.job_id, (update) => {
        const text = $('#monitor-job-text');
        if (text) text.textContent = `Checking ${update.done} of ${update.total} · ${update.online} online · ${update.offline} offline`;
      });
      const region = $('#monitor-job');
      if (region) region.innerHTML = '';
      toast(`Check finished: ${job.online} online, ${job.offline} offline, ${job.unknown} unknown.`);
      await Promise.all([loadMonitor(), loadMonitorSummary()]);
    } catch (error) {
      busy(button, false);
      const region = $('#monitor-job');
      if (region) region.innerHTML = '';
      toast(error.message, 'error');
    }
  }

  async function checkPlaylist(playlistId, button) {
    busy(button, true, 'Starting');
    try {
      const result = await api('/api/playlists/' + encodeURIComponent(playlistId) + '/check', { method: 'POST' });
      busy(button, false);
      showJobLine('job-region', 'job-text', 'Checking channels…');
      const job = await pollJob(result.job_id, (update) => {
        const text = $('#job-text');
        if (text) text.textContent = `Checking ${update.done} of ${update.total} · ${update.online} online · ${update.offline} offline`;
      });
      const region = $('#job-region');
      if (region) region.innerHTML = '';
      toast(`Check finished: ${job.online} online, ${job.offline} offline, ${job.unknown} unknown.`);
      await refreshDetail(playlistId);
    } catch (error) {
      busy(button, false);
      const region = $('#job-region');
      if (region) region.innerHTML = '';
      toast(error.message, 'error');
    }
  }

  async function checkOneChannel(channelId, button) {
    if (button) busy(button, true, 'Checking');
    try {
      const result = await api('/api/channels/' + encodeURIComponent(channelId) + '/check', { method: 'POST' });
      const job = await pollJob(result.job_id);
      toast(`Check finished: ${job.online ? 'online' : job.offline ? 'offline' : 'unknown'}.`);
      if (state.page === 'monitor') await Promise.all([loadMonitor(), loadMonitorSummary()]);
      else if (state.detail) { await loadChannels(); drawChannelRows(); }
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      if (button) busy(button, false);
    }
  }

  async function pollJob(jobId, onUpdate) {
    for (;;) {
      const data = await api('/api/jobs/' + encodeURIComponent(jobId));
      const job = data.job;
      if (onUpdate) onUpdate(job);
      if (job.status !== 'running') {
        if (job.status === 'error') throw new Error(job.error || 'The check failed.');
        return job;
      }
      await sleep(1000);
    }
  }

  // ---------------------------------------------------------------------
  // Settings
  // ---------------------------------------------------------------------

  async function renderSettings(seq) {
    pageEl.innerHTML = pageHead('Settings', 'Account, server and subscription link security.') + loadingPage();
    const data = await api('/api/settings');
    if (seq !== routeSeq) return;
    pageEl.innerHTML = pageHead('Settings', 'Account, server and subscription link security.') + `
      <section class="section">
        <div class="section-head"><h2>Account</h2></div>
        <div class="section-body">
          <dl class="kv">
            <dt>Email</dt><dd>${esc(data.user.email)}</dd>
            <dt>Role</dt><dd style="text-transform:capitalize">${esc(data.user.role)}</dd>
            <dt>Session expires</dt><dd>${fmtDate(data.expires_at)}</dd>
            <dt>Auth service</dt><dd>${data.auth_enabled ? 'Neon Auth' : 'Not configured'}</dd>
          </dl>
        </div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Server</h2></div>
        <div class="section-body">
          <dl class="kv">
            <dt>Application URL</dt><dd class="mono">${esc(data.base_url || 'Not configured')}</dd>
            <dt>Version</dt><dd>${esc(data.version)}</dd>
            <dt>Database</dt><dd>${esc(data.storage.storage)}${data.storage.database ? ' · ' + esc(data.storage.database) : ''}</dd>
            <dt>Scheduled checks</dt><dd>${esc(data.scheduler.health)}</dd>
            <dt>Scheduled source refresh</dt><dd>${esc(data.scheduler.sources)}</dd>
          </dl>
          <p class="hint">Set PUBLIC_BASE_URL on the host so subscription links show the public address.</p>
        </div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Subscription link security</h2></div>
        <div class="section-body">
          <p class="hint" style="margin-top:0">Rotating all links revokes every shared playlist URL. Existing players stop working until you give them the new links.</p>
          ${state.user.role === 'owner'
            ? '<button class="btn btn-danger" data-act="rotate-all" style="margin-top:12px">Rotate all subscription links</button>'
            : '<p class="hint">Only the owner can rotate every link.</p>'}
        </div>
      </section>`;
  }

  // ---------------------------------------------------------------------
  // Administration
  // ---------------------------------------------------------------------

  async function renderAdmin(seq) {
    pageEl.innerHTML = pageHead('Administration', 'Access control, audit trail and scheduled check history.') + loadingPage();
    const [overview, admins, audit, health] = await Promise.all([
      api('/api/admin/overview'), api('/api/admin/admins'), api('/api/admin/audit'), api('/api/admin/health-logs')
    ]);
    if (seq !== routeSeq) return;
    const last = overview.last_health;
    const owner = state.user.role === 'owner';
    const adminRows = admins.items.map((item) => `
      <tr>
        <td><span class="cell-strong">${esc(item.email)}</span>${item.name ? `<span class="cell-sub">${esc(item.name)}</span>` : ''}</td>
        <td style="text-transform:capitalize">${esc(item.role)}</td>
        <td class="cell-muted col-hide-sm">${item.last_seen_at ? fmtAgo(item.last_seen_at) : 'Never'}</td>
        <td class="cell-muted col-hide-md">${fmtShortDate(item.created_at)}</td>
        <td class="actions">${owner && item.email !== state.user.email ? `<button class="link-btn danger" data-act="revoke-admin" data-id="${esc(item.user_id)}" data-email="${esc(item.email)}">Revoke</button>` : ''}</td>
      </tr>`).join('');
    const auditRows = audit.items.map((event) => `
      <tr><td class="cell-muted" style="white-space:nowrap">${fmtDate(event.at)}</td>
        <td class="col-hide-sm">${esc(event.actor_email || '—')}</td>
        <td><span class="cell-mono">${esc(event.action)}</span></td>
        <td class="cell-muted"><span class="truncate">${esc(event.detail)}</span></td></tr>`).join('');
    const healthRows = health.items.map((run) => `
      <tr><td>${fmtDate(run.ran_at)}</td><td class="cell-muted col-hide-sm">${esc(run.trigger_type)}</td>
        <td class="num">${run.total_checked}</td><td class="num" style="color:var(--success)">${run.online_count}</td>
        <td class="num" style="color:var(--error)">${run.offline_count}</td></tr>`).join('');
    pageEl.innerHTML = pageHead('Administration', 'Access control, audit trail and scheduled check history.') + `
      <div class="meta">
        <div class="meta-cell"><div class="meta-label">Playlists</div><div class="meta-value">${fmtCount(overview.playlists)}</div></div>
        <div class="meta-cell"><div class="meta-label">Channels</div><div class="meta-value">${fmtCount(overview.channels)}</div>
          <div class="meta-note">${fmtCount(overview.channels_enabled)} enabled</div></div>
        <div class="meta-cell"><div class="meta-label">Sources</div><div class="meta-value">${fmtCount(overview.sources)}</div></div>
        <div class="meta-cell"><div class="meta-label">Active sessions</div><div class="meta-value">${fmtCount(overview.sessions)}</div></div>
        <div class="meta-cell"><div class="meta-label">Last health check</div><div class="meta-value small">${last ? fmtAgo(last.ran_at) : 'Never'}</div>
          <div class="meta-note">${last ? last.online_count + ' online · ' + last.offline_count + ' offline' : 'No runs yet'}</div></div>
      </div>
      <section class="section">
        <div class="section-head">
          <h2>Administrators</h2>
          ${owner ? `<button class="btn btn-sm" data-act="grant-admin">${ICONS.plus}Grant access</button>` : ''}
        </div>
        <div class="panel"><div class="table-wrap"><table>
          <thead><tr><th>Email</th><th>Role</th><th class="col-hide-sm">Last seen</th><th class="col-hide-md">Added</th><th class="actions"></th></tr></thead>
          <tbody>${adminRows || '<tr><td colspan="5" class="cell-muted" style="padding:24px;text-align:center">No administrators.</td></tr>'}</tbody>
        </table></div></div>
        <p class="hint" style="padding:0 16px 12px">Only existing Neon Auth accounts can be granted access.</p>
      </section>
      <section class="section">
        <div class="section-head"><h2>Scheduled health checks</h2></div>
        <div class="panel"><div class="table-wrap"><table>
          <thead><tr><th>Run</th><th class="col-hide-sm">Trigger</th><th class="num">Checked</th><th class="num">Online</th><th class="num">Offline</th></tr></thead>
          <tbody>${healthRows || '<tr><td colspan="5" class="cell-muted" style="padding:24px;text-align:center">No checks have run yet.</td></tr>'}</tbody>
        </table></div></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Audit log</h2></div>
        <div class="panel scroll"><div class="table-wrap"><table>
          <thead><tr><th>Time</th><th class="col-hide-sm">Actor</th><th>Action</th><th>Detail</th></tr></thead>
          <tbody>${auditRows || '<tr><td colspan="4" class="cell-muted" style="padding:24px;text-align:center">No events yet.</td></tr>'}</tbody>
        </table></div></div>
      </section>`;
  }

  function openGrantDialog() {
    openDialog({
      title: 'Grant admin access',
      submitLabel: 'Grant access',
      body: `
        <div class="field"><label for="grant-email">Email address</label>
          <input id="grant-email" name="email" type="email" required placeholder="person@example.com"></div>
        <div class="field"><label for="grant-role">Role</label>
          <select id="grant-role" name="role"><option value="admin">Admin</option><option value="owner">Owner</option></select></div>
        <p class="hint">The account must already exist in Neon Auth.</p>`,
      onSubmit: async (form) => {
        await api('/api/admin/admins/grant', { method: 'POST', body: { email: form.elements.email.value.trim(), role: form.elements.role.value } });
        toast('Admin access granted.');
        await renderAdmin(routeSeq);
      }
    });
  }

  async function revokeAdmin(userId, email) {
    const ok = await confirmDialog({
      title: 'Revoke admin access',
      message: 'Revoke admin access for ' + email + '? Their sessions end immediately.',
      confirmLabel: 'Revoke access'
    });
    if (!ok) return;
    await api('/api/admin/admins/revoke', { method: 'POST', body: { user_id: userId } });
    toast('Admin access revoked.');
    await renderAdmin(routeSeq);
  }

  // ---------------------------------------------------------------------
  // Global actions
  // ---------------------------------------------------------------------

  document.addEventListener('change', (event) => {
    if (!state.detail) return;
    const row = event.target.closest('#channel-body input[data-select]');
    if (row) { toggleRowSelection(row.dataset.select, row.checked); return; }
    const all = event.target.closest('#check-all');
    if (all) {
      $$('#channel-body input[data-select]').forEach((box) => {
        box.checked = all.checked;
        if (all.checked) state.detail.selected.add(box.dataset.select);
        else state.detail.selected.delete(box.dataset.select);
        box.closest('tr').classList.toggle('selected', all.checked);
      });
      syncSelection();
    }
  });

  document.addEventListener('click', async (event) => {
    const target = event.target.closest('[data-act]');
    if (!target) return;
    const action = target.dataset.act;
    const id = target.dataset.id;
    if (action === 'copy') {
      event.preventDefault();
      const ok = await async_copy(target.dataset.copy || '');
      toast(ok ? 'Copied to clipboard.' : 'Copy failed. Select the text and copy it manually.', ok ? '' : 'error');
      return;
    }
    if (action === 'tab') {
      event.preventDefault();
      location.hash = '#/playlists/' + state.detail.playlist.id + '/' + target.dataset.tab;
      return;
    }
    try {
      if (action === 'retry') { await route(); }
      else if (action === 'new-playlist') { openPlaylistDialog(null); }
      else if (action === 'delete-playlist') {
        const playlist = state.detail && state.detail.playlist.id === id ? state.detail.playlist : null;
        if (playlist) await deletePlaylist(playlist);
      }
      else if (action === 'rotate-share') {
        const playlist = state.detail && state.detail.playlist.id === id ? state.detail.playlist : null;
        if (playlist) await rotateShare(playlist);
      }
      else if (action === 'playlist-menu') {
        const playlist = state.detail && state.detail.playlist.id === id ? state.detail.playlist
          : state.playlists.find((item) => item.id === id);
        if (playlist) openRowMenu(target, openPlaylistMenu(playlist));
      }
      else if (action === 'new-channel') { openChannelPanel(null, id); }
      else if (action === 'edit-channel') {
        event.preventDefault();
        const channel = (state.detail && state.detail.channels.items.find((item) => item.id === id)) || null;
        if (channel) openChannelPanel(channel, channel.playlist_id);
      }
      else if (action === 'import') { openImportDialog(id); }
      else if (action === 'check-playlist') { await checkPlaylist(id, target); }
      else if (action === 'bulk-check') { await runBulk('check', target); }
      else if (action === 'bulk-enable') { await runBulk('enable', target); }
      else if (action === 'bulk-disable') { await runBulk('disable', target); }
      else if (action === 'bulk-delete') { await runBulk('delete', target); }
      else if (action === 'bulk-clear') {
        state.detail.selected.clear();
        $$('#channel-body input[data-select]').forEach((box) => { box.checked = false; box.closest('tr').classList.remove('selected'); });
        syncSelection();
      }
      else if (action === 'new-source') { openSourceDialog(null); }
      else if (action === 'finder-tab') {
        state.finder.tab = target.dataset.tab;
        $$('[data-act="finder-tab"]').forEach((tab) => tab.classList.toggle('active', tab === target));
        $$('#page [data-pane]').forEach((pane) => { pane.hidden = pane.dataset.pane !== state.finder.tab; });
      }
      else if (action === 'finder-add') {
        const item = state.finder.sources[target.dataset.key][Number(target.dataset.idx)];
        if (item) await addFoundSource(item);
      }
      else if (action === 'gh-inspect') {
        const { repo, file } = githubFile(target.dataset.idx, target.dataset.file);
        inspectGithubFile(repo, file);
      }
      else if (action === 'gh-import') {
        const { repo, file } = githubFile(target.dataset.idx, target.dataset.file);
        busy(target, true, 'Importing');
        try { await importGithubFile(repo, file); } finally { busy(target, false); }
      }
      else if (action === 'gh-source') {
        const { repo, file } = githubFile(target.dataset.idx, target.dataset.file);
        busy(target, true, 'Working');
        try { await connectGithubSource(repo, file); } finally { busy(target, false); }
      }
      else if (action === 'monitor-check-all') { await checkAllChannels(target); }
      else if (action === 'monitor-refresh') { await Promise.all([loadMonitor(), loadMonitorSummary()]); }
      else if (action === 'grant-admin') { openGrantDialog(); }
      else if (action === 'revoke-admin') { await revokeAdmin(id, target.dataset.email); }
      else if (action === 'rotate-all') {
        const ok = await confirmDialog({
          title: 'Rotate every subscription link',
          message: 'All shared playlist URLs stop working immediately. Continue?',
          confirmLabel: 'Rotate all links'
        });
        if (ok) {
          const result = await api('/api/admin/share/rotate-all', { method: 'POST' });
          toast(`Rotated ${result.rotated} playlist links.`);
          await renderSettings(routeSeq);
        }
      }
      else if (action === 'pl-page' || action === 'monitor-page') {
        const page = Math.max(1, Number(target.dataset.page) || 1);
        if (action === 'pl-page' && state.detail) { state.detail.filters.page = page; await loadChannels(); }
        if (action === 'monitor-page') { state.monitor.page = page; await loadMonitor(); }
      }
    } catch (error) {
      toast(error.message, 'error');
    }
  });

  document.addEventListener('click', (event) => {
    const menuButton = event.target.closest('[data-menu]');
    if (!menuButton) return;
    event.preventDefault();
    const id = menuButton.dataset.id;
    if (menuButton.dataset.menu === 'playlist') {
      const playlist = state.detail && state.detail.playlist.id === id ? state.detail.playlist
        : state.playlists.find((item) => item.id === id);
      if (playlist) openRowMenu(menuButton, openPlaylistMenu(playlist));
      return;
    }
    if (menuButton.dataset.menu === 'category') {
      const name = menuButton.dataset.name;
      openRowMenu(menuButton, [
        { label: 'Rename category', onSelect: () => renameCategory(name) },
        'sep',
        { label: 'Delete category', danger: true, onSelect: () => deleteCategory(name).catch((error) => toast(error.message, 'error')) }
      ]);
      return;
    }
    if (menuButton.dataset.menu === 'channel') {
      const channel = state.detail && state.detail.channels.items.find((item) => item.id === id);
      if (!channel) return;
      openRowMenu(menuButton, [
        { label: 'Preview stream', onSelect: async () => { try { await loadHls(); openPlayer(channel); } catch (error) { toast(error.message, 'error'); } } },
        { label: 'Check now', onSelect: () => checkOneChannel(channel.id) },
        { label: 'Edit channel', onSelect: () => openChannelPanel(channel, channel.playlist_id) },
        { label: channel.enabled ? 'Disable channel' : 'Enable channel', onSelect: async () => {
          try {
            await api('/api/channels/' + encodeURIComponent(channel.id) + '/toggle', { method: 'POST', body: { enabled: !channel.enabled } });
            toast(channel.enabled ? 'Channel disabled.' : 'Channel enabled.');
            await refreshDetail(channel.playlist_id);
          } catch (error) { toast(error.message, 'error'); }
        } },
        'sep',
        { label: 'Delete channel', danger: true, onSelect: async () => {
          const ok = await confirmDialog({ title: 'Delete channel', message: 'Delete "' + channel.name + '"?', confirmLabel: 'Delete channel' });
          if (!ok) return;
          try {
            await api('/api/channels/' + encodeURIComponent(channel.id), { method: 'DELETE' });
            toast('Channel deleted.');
            await refreshDetail(channel.playlist_id);
          } catch (error) { toast(error.message, 'error'); }
        } }
      ]);
      return;
    }
    if (menuButton.dataset.menu === 'monitor-channel') {
      const channel = (state.monitor.items || []).find((item) => item.id === id);
      const items = [{ label: 'Check now', onSelect: () => checkOneChannel(id) }];
      if (channel) {
        items.unshift({ label: 'Preview stream', onSelect: async () => {
          try { await loadHls(); openPlayer(channel); } catch (error) { toast(error.message, 'error'); }
        } });
        items.push({ label: 'Open playlist', onSelect: () => { if (channel.playlist_id) location.hash = '#/playlists/' + channel.playlist_id; } });
      }
      openRowMenu(menuButton, items);
      return;
    }
    if (menuButton.dataset.menu === 'source') {
      const source = state.sources.find((item) => item.id === id);
      if (!source) return;
      openRowMenu(menuButton, [
        { label: 'Sync into playlist', onSelect: async () => { await ensurePlaylists(); openSyncDialog(source); } },
        { label: 'Edit source', onSelect: () => openSourceDialog(source) },
        { label: source.enabled ? 'Disable source' : 'Enable source', onSelect: async () => {
          try {
            await api('/api/sources/' + encodeURIComponent(source.id), { method: 'PATCH', body: { enabled: !source.enabled } });
            toast(source.enabled ? 'Source disabled.' : 'Source enabled.');
            await renderSources(routeSeq);
          } catch (error) { toast(error.message, 'error'); }
        } },
        'sep',
        { label: 'Delete source', danger: true, onSelect: () => deleteSource(source).catch((error) => toast(error.message, 'error')) }
      ]);
    }
  });

  async function ensurePlaylists() {
    if (!state.playlists.length) state.playlists = (await api('/api/playlists')).items;
  }

  boot();
})();
