"""Badges screen, navbar item and "badge earned" pop-up (UC-14).

Mount after the catalog and balance HTML (see `__main__.py`). The page asks for new badges
after the actions that can earn one, so no other subsystem has to call this one.
"""

BADGES_HTML = r"""
<template id="badges-screen-template">
  <style>
    #screen-badges .home-inner { width: 100%; }
    .badges-heading { font-size: 30px; line-height: 1.2; }
    #badges-summary { color: var(--ink-600); margin: 4px 0 20px; }
    #badges-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 14px;
    }
    .badge-card {
      display: grid; justify-items: center; align-content: start; gap: 6px; padding: 16px;
      text-align: center; background: var(--card); border: 1px solid var(--line);
      border-radius: var(--radius-md); box-shadow: var(--shadow-sm);
    }
    .badge-card img { width: 130px; height: 130px; }
    .badge-card.locked img { filter: grayscale(1); opacity: .4; }
    .badge-card h2 { font-size: 15px; }
    .badge-card p { font-size: 13px; color: var(--ink-600); }
    .badge-card .badge-state { font-weight: 700; color: var(--ink-500); }
    .badge-card:not(.locked) .badge-state { color: var(--ok); }
    #home-nav .badges-nav-link { border: 0; background: transparent; font-family: inherit; }
    #home-nav .badges-nav-link:hover { background: var(--bg); }
    body:has(#screen-badges:not(.hidden)) #badges-nav {
      background: var(--bg); color: var(--brand-700);
    }
    #badge-toast {
      position: fixed; inset: auto 20px 20px auto; margin: 0; padding: 14px 18px;
      width: min(320px, calc(100% - 40px)); color: var(--ink-900); background: var(--card);
      border: 1px solid var(--line); border-radius: var(--radius-md); box-shadow: var(--shadow-md);
    }
    #badge-toast:popover-open { display: flex; align-items: center; gap: 12px; }
    #badge-toast img { width: 64px; height: 64px; }
    #badge-toast strong { display: block; }
  </style>
  <section id="screen-badges" class="screen hidden" aria-labelledby="badges-title">
    <main class="home-inner">
      <h1 id="badges-title" class="badges-heading">Your badges</h1>
      <p id="badges-summary" role="status"></p>
      <div id="badges-grid"></div>
    </main>
  </section>
</template>
<div id="badge-toast" popover="manual" role="status"></div>
<script>
  (() => {
    const template = el('badges-screen-template').content.cloneNode(true);
    document.head.append(template.querySelector('style'));
    el('home-view').append(template);

    const screen = el('screen-badges');
    const grid = el('badges-grid');
    const toast = el('badge-toast');
    let images = null;
    let toastTimer = null;

    const nav = document.createElement('button');
    nav.id = 'badges-nav';
    nav.type = 'button';
    nav.className = 'nav-link badges-nav-link hidden';
    nav.textContent = 'Badges';
    el('nav-su-accounts').before(nav);

    async function callBadges(method) {
      try { return await window.pywebview.api.badges[method](); }
      catch (e) { return {ok: false, error: 'Could not load your badges. Please try again.'}; }
    }
    async function loadImages() {
      if (!images) images = (await callBadges('images')).images || null;
      return images || {};
    }
    function make(tag, text, className) {
      const node = document.createElement(tag);
      node.textContent = text;
      if (className) node.className = className;
      return node;
    }
    function art(slug, name) {
      const image = document.createElement('img');
      image.src = images?.[slug] || '';
      image.alt = name;
      return image;
    }

    function announce(badges) {
      const body = make('div', '');
      body.append(
        make('strong', badges.length === 1 ? 'Badge earned!' : badges.length + ' badges earned!'),
        make('span', badges.map((badge) => badge.name).join(', ')));
      toast.replaceChildren(art(badges[0].slug, ''), body);
      // A popover sits above the book dialog, where purchases and reviews happen.
      if (toast.matches(':popover-open')) toast.hidePopover();
      toast.showPopover();
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => toast.hidePopover(), 5000);
    }

    // Ask for the signed-in customer's badges, and announce any new ones.
    async function refresh() {
      const session = await callAuth('whoami');
      const customer = Boolean(session?.ok && session.authenticated
        && ['RC', 'VC'].includes(session.role));
      nav.classList.toggle('hidden', !customer);
      if (!customer) return null;
      const result = await callBadges('list_badges');
      if (result.ok && result.new.length) {
        await loadImages();
        announce(result.badges.filter((badge) => result.new.includes(badge.slug)));
      }
      return result;
    }

    function card(badge) {
      const earned = Boolean(badge.earned_at);
      const node = make('article', '', 'badge-card' + (earned ? '' : ' locked'));
      node.append(
        art(badge.slug, ''),
        make('h2', badge.name),
        make('p', badge.description),
        make('p', earned ? 'Earned ' + new Date(badge.earned_at).toLocaleDateString()
          : badge.current + ' of ' + badge.target, 'badge-state'));
      return node;
    }

    async function openBadges() {
      show('screen-badges');
      document.body.dataset.view = 'home';
      window.scrollTo(0, 0);
      el('badges-summary').textContent = 'Loading your badges…';
      grid.replaceChildren();
      await loadImages();
      const result = await refresh();
      if (screen.classList.contains('hidden')) return;
      if (!result?.ok) {
        el('badges-summary').textContent = result?.error || 'Sign in to see your badges.';
        return;
      }
      const count = result.badges.filter((badge) => badge.earned_at).length;
      el('badges-summary').textContent = count + ' of ' + result.badges.length + ' earned';
      grid.replaceChildren(...result.badges.map(card));
    }
    nav.addEventListener('click', openBadges);

    // When to check: Home appears, a book is opened (a view), a purchase or review finishes.
    const dashboard = el('screen-dashboard');
    new MutationObserver(() => { if (!dashboard.classList.contains('hidden')) refresh(); })
      .observe(dashboard, {attributes: true, attributeFilter: ['class']});
    const details = el('catalog-details');
    if (details) {
      new MutationObserver(() => { if (details.open) refresh(); })
        .observe(details, {attributes: true, attributeFilter: ['open']});
    }
    const purchase = el('txn-purchase-status');
    if (purchase) {
      new MutationObserver(() => { if (purchase.textContent) refresh(); })
        .observe(purchase, {childList: true});
    }
    document.addEventListener('bookhub:activity', refresh);
  })();
</script>
"""
