(function () {
  'use strict';

  const BRAND = 'HX TradeOS';
  const SESSION_KEY = 'tradeos_session_v1';

  const ICONS = {
    // 与 ERP（HX TradeOS）favicon 同款徽标
    logo: '<svg viewBox="0 0 32 32" aria-hidden="true"><rect x="1" y="1" width="30" height="30" rx="8" fill="#12161d"/><path d="M9 10v12M9 16h7M16 10v12" fill="none" stroke="#34d399" stroke-width="2.5" stroke-linecap="round"/><path d="M23 10 18 22M18 10h5L18 22h5" fill="none" stroke="#e6e9ef" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    discover: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4M11 8v6M8 11h6"/></svg>',
    customers: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 20v-1.5A4.5 4.5 0 0 1 9.5 14h5a4.5 4.5 0 0 1 4.5 4.5V20"/><circle cx="12" cy="7" r="4"/></svg>',
    crm: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M8 2v4M16 2v4M3 9h18M7 13h4M7 16h7"/></svg>',
    tasks: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5h10M9 12h10M9 19h10"/><path d="m3.5 5 1.2 1.2L7 3.8M3.5 12l1.2 1.2L7 10.8M3.5 19l1.2 1.2L7 17.8"/></svg>',
    analytics: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-7M22 20V7"/></svg>',
    team: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3"/><path d="M3 20v-1.5A4.5 4.5 0 0 1 7.5 14h3A4.5 4.5 0 0 1 15 18.5V20"/><circle cx="17" cy="9" r="2.5"/><path d="M15.5 15.2A4 4 0 0 1 21 18.9V20"/></svg>',
    whatsapp: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a8 8 0 0 1-11.8 7L4 20l1.5-4.1A8 8 0 1 1 20 11.5Z"/><path d="M9 8.5c.5 2.3 2.2 4 4.5 4.7M8.7 8.2l1.4-.7 1 2-1.1.8M13.3 13.1l.8-1.1 2 1-.6 1.5"/></svg>',
    profile: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="12" cy="9" r="3"/><path d="M7 18a5 5 0 0 1 10 0"/></svg>',
    menu: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>',
    close: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>',
    logout: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M14 8l4 4-4 4M18 12H9"/></svg>',
    command: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 8.5h9M7.5 12h9M7.5 15.5H13"/><rect x="3" y="4" width="18" height="16" rx="4"/></svg>'
  };

  const NAV = [
    { key: 'discover', label: '客户发现', sub: '搜索与筛选海外买家', href: './index.html?stage=workspace&tab=agent', icon: 'discover' },
    { key: 'customers', label: '客户资产', sub: '查看已入库客户', href: './index.html?stage=workspace&tab=dashboard', icon: 'customers' },
    { key: 'crm', label: 'CRM 客户池', sub: '分配与跟进客户', href: './index.html?stage=workspace&tab=crm', icon: 'crm' },
    { key: 'tasks', label: '开发任务', sub: '草稿、审核与发送', href: './task-center.html', icon: 'tasks' },
    { key: 'analytics', label: '数据看板', sub: '转化与团队数据', href: './dashboard.html', icon: 'analytics' },
    { key: 'team', label: '团队协作', sub: '成员与贡献度', href: './team-dashboard.html', icon: 'team', admin: true },
    { key: 'whatsapp', label: 'WhatsApp', sub: '联系人与对话', href: './whatsapp/', icon: 'whatsapp' },
    { key: 'brain', label: '企业大脑', sub: '统一企业知识基座', href: './index.html?stage=workspace&tab=brain', icon: 'profile' }
  ];

  function getSession() {
    try {
      return JSON.parse(localStorage.getItem(SESSION_KEY) || 'null') || {};
    } catch (_) {
      return {};
    }
  }

  function getUser() {
    const session = getSession();
    return session.currentUser || {};
  }

  function isAdmin(user) {
    return String(user.role || '').toLowerCase() === 'admin';
  }

  function currentKey() {
    const bodyKey = document.body.dataset.tradeosPage;
    if (bodyKey) return bodyKey;
    const path = location.pathname.toLowerCase();
    const tab = new URLSearchParams(location.search).get('tab');
    if (path.endsWith('/index.html') || path.endsWith('/')) { if (tab === 'crm') return 'crm'; if (tab === 'brain') return 'brain'; return tab === 'dashboard' ? 'customers' : 'discover'; }
    if (path.includes('crm')) return 'crm';
    if (path.includes('task-center')) return 'tasks';
    if (path.includes('team-dashboard')) return 'team';
    if (path.includes('dashboard')) return 'analytics';
    if (path.includes('business-profile')) return 'brain';
    if (path.includes('/whatsapp')) return 'whatsapp';
    return 'discover';
  }

  function basePrefix() {
    return location.pathname.includes('/whatsapp/') ? '../' : './';
  }

  function normalizeHref(href) {
    if (!location.pathname.includes('/whatsapp/')) return href;
    return href.startsWith('./') ? '../' + href.slice(2) : href;
  }

  function createShell() {
    if (document.getElementById('tradeosShell')) return;
    const user = getUser();
    const active = currentKey();
    const navItems = NAV.filter(item => !item.admin || isAdmin(user)).map(item => `
      <a class="tradeos-nav__item ${item.key === active ? 'is-active' : ''}" href="${normalizeHref(item.href)}" data-nav-key="${item.key}">
        <span class="tradeos-nav__icon">${ICONS[item.icon]}</span>
        <span class="tradeos-nav__copy"><strong>${item.label}</strong><small>${item.sub}</small></span>
      </a>`).join('');

    const shell = document.createElement('div');
    shell.id = 'tradeosShell';
    shell.className = 'tradeos-shell';
    shell.innerHTML = `
      <div class="tradeos-mobilebar">
        <button type="button" class="tradeos-icon-button" data-tradeos-menu aria-label="打开导航">${ICONS.menu}</button>
        <a class="tradeos-mobilebar__brand" href="${normalizeHref('./index.html?stage=workspace&tab=agent')}">
          <span class="tradeos-brandmark">${ICONS.logo}</span><span>${BRAND}</span>
        </a>
        <span class="tradeos-mobilebar__spacer"></span>
      </div>
      <div class="tradeos-sidebar-backdrop" data-tradeos-close></div>
      <aside class="tradeos-sidebar" aria-label="主导航">
        <div class="tradeos-sidebar__header">
          <a class="tradeos-brand" href="${normalizeHref('./index.html?stage=workspace&tab=agent')}">
            <span class="tradeos-brandmark">${ICONS.logo}</span>
            <span class="tradeos-brand__copy"><strong>HX TradeOS</strong><small>宏翔 · ERP</small></span>
          </a>
          <button type="button" class="tradeos-icon-button tradeos-sidebar__close" data-tradeos-close aria-label="关闭导航">${ICONS.close}</button>
        </div>
        <nav class="tradeos-nav">${navItems}</nav>
        <div class="tradeos-sidebar__footer">
          <button class="tradeos-command-hint" type="button" data-tradeos-command>
            <span>${ICONS.command}</span><span>快速搜索</span><kbd>⌘ K</kbd>
          </button>
          <div class="tradeos-user">
            <span class="tradeos-user__avatar">${String(user.display_name || user.name || user.username || 'T').trim().slice(0, 1).toUpperCase()}</span>
            <span class="tradeos-user__copy"><strong>${user.display_name || user.name || user.username || '当前用户'}</strong><small>${isAdmin(user) ? '管理员' : '销售成员'}</small></span>
            <button type="button" class="tradeos-icon-button" data-tradeos-logout aria-label="退出登录">${ICONS.logout}</button>
          </div>
        </div>
      </aside>`;
    document.body.prepend(shell);

    // TradeOS Phase 5: keep the first three modules inside one workspace.
    shell.querySelector('.tradeos-nav')?.addEventListener('click', event => {
      const link = event.target.closest('a.tradeos-nav__item');
      if (!link) return;
      const key = link.dataset.navKey;
      const tabMap = { discover: 'agent', customers: 'dashboard', crm: 'crm', brain: 'brain' };
      const tab = tabMap[key];
      const onWorkspace = location.pathname.endsWith('/index.html') || location.pathname.endsWith('/');
      if (!tab || !onWorkspace) return;
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      shell.querySelectorAll('.tradeos-nav__item').forEach(item => {
        item.classList.toggle('is-active', item.dataset.navKey === key);
      });
      document.body.classList.remove('tradeos-nav-open');
      window.dispatchEvent(new CustomEvent('tradeos:navigate-tab', { detail: { tab } }));
    }, true);

    shell.querySelector('[data-tradeos-menu]')?.addEventListener('click', () => document.body.classList.add('tradeos-nav-open'));
    shell.querySelectorAll('[data-tradeos-close]').forEach(el => el.addEventListener('click', () => document.body.classList.remove('tradeos-nav-open')));
    shell.querySelector('[data-tradeos-logout]')?.addEventListener('click', () => {
      localStorage.removeItem(SESSION_KEY);
      location.href = normalizeHref('./login.html');
    });
    shell.querySelector('[data-tradeos-command]')?.addEventListener('click', focusPrimaryInput);
  }

  function focusPrimaryInput() {
    const selectors = [
      '.agent-panel__input',
      '#keywordInput',
      '.task-toolbar__search input',
      'input[type="search"]',
      '.filter-search',
      'input:not([type="hidden"]):not([disabled])'
    ];
    for (const selector of selectors) {
      const input = document.querySelector(selector);
      if (input && input.offsetParent !== null) {
        input.focus();
        input.select?.();
        return;
      }
    }
  }

  function installShortcuts() {
    document.addEventListener('keydown', event => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        focusPrimaryInput();
      }
      if (event.key === 'Escape') document.body.classList.remove('tradeos-nav-open');
    });
  }

  function ensureToastHost() {
    if (document.getElementById('tradeosToastHost')) return;
    const host = document.createElement('div');
    host.id = 'tradeosToastHost';
    host.className = 'tradeos-toast-host';
    host.setAttribute('aria-live', 'polite');
    document.body.appendChild(host);
    window.TradeOSToast = function (message, type = 'info', timeout = 3200) {
      const toast = document.createElement('div');
      toast.className = `tradeos-toast is-${type}`;
      toast.innerHTML = `<span class="tradeos-toast__dot"></span><span>${String(message || '')}</span>`;
      host.appendChild(toast);
      requestAnimationFrame(() => toast.classList.add('is-visible'));
      setTimeout(() => {
        toast.classList.remove('is-visible');
        setTimeout(() => toast.remove(), 220);
      }, timeout);
    };
  }

  function installNetworkStatus() {
    window.addEventListener('offline', () => window.TradeOSToast?.('网络连接已中断，请检查网络后重试。', 'danger', 5000));
    window.addEventListener('online', () => window.TradeOSToast?.('网络连接已恢复。', 'success'));
  }

  function updateShellVisibility() {
    if (document.body.dataset.tradeosShell === 'always') {
      document.body.classList.add('tradeos-shell-visible');
      return;
    }
    const workspace = document.querySelector('.workspace-shell');
    const visible = workspace && workspace.offsetParent !== null;
    document.body.classList.toggle('tradeos-shell-visible', !!visible);
  }

  function isEmbedded() {
    try {
      if (document.documentElement.classList.contains('tradeos-embedded')) return true;
      if (document.body && document.body.classList.contains('tradeos-embedded')) return true;
      const q = new URLSearchParams(location.search || '');
      return q.get('embedded') === '1' || !!(q.get('erp_ticket') || '').trim();
    } catch (_) {
      return false;
    }
  }

  function init() {
    document.body.classList.add('tradeos-ui');
    // ERP 系统菜单已挂各功能入口：嵌入态不再渲染 TradeOS 自带侧栏
    if (!isEmbedded()) {
      createShell();
      updateShellVisibility();
      window.setInterval(updateShellVisibility, 1500);
    } else {
      document.documentElement.classList.add('tradeos-embedded');
      document.body.classList.add('tradeos-embedded');
      document.body.classList.remove('tradeos-shell-visible');
      document.body.removeAttribute('data-tradeos-shell');
    }
    ensureToastHost();
    installShortcuts();
    installNetworkStatus();
    window.__tradeosNativeAlert = window.alert;
    window.alert = function(message) {
      window.TradeOSToast?.(message, 'info', 4200);
    };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
