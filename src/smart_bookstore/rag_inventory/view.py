"""Assistant chat (UC-12) and Inventory (UC-13) screens for the desktop shell.

This file only holds HTML, CSS and JavaScript; the logic is in `controller.py`, reached
through `pywebview.api.rag.*`. It reuses the shell's design tokens and helpers from
auth/view.py (`el`, `show`, `enterHome`, `callAuth`, `formatMoney`, `roleLabel`) and hooks
into the shell without editing it:
  - the disabled "Assistant" link in `#home-nav` becomes a working button,
  - an "Inventory" link is added after `#nav-su-accounts` and shown whenever that one is
    (the shell shows it for the Super-User only),
  - an "Ask the assistant" link is added to `#screen-login` for visitors.
In developer mode (SMART_BOOKSTORE_DEV=1) the Assistant page also shows a "Test as" role
switch; see `controller.py`.
Mount `RAG_HTML` after the shell's HTML (see `__main__.py`).
"""

RAG_HTML = r"""
<template id="rag-screen-template">
  <style>
    .rag-top {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
      flex-wrap: wrap; margin-bottom: 6px;
    }
    .rag-heading { font-size: 30px; line-height: 1.2; }
    .rag-sub { color: var(--ink-600); margin-bottom: 18px; }
    .rag-card {
      background: var(--card); border: 1px solid var(--line);
      border-radius: var(--radius-md); box-shadow: var(--shadow-sm); padding: 22px;
    }
    .rag-card h2 { font-size: 18px; margin-bottom: 14px; }
    .rag-dev {
      display: flex; flex-wrap: wrap; align-items: center; gap: 10px 14px; margin-bottom: 14px;
      padding: 10px 14px; border: 1px dashed #c4b5fd; border-radius: var(--radius-sm);
      background: #f5f3ff; color: #5b21b6; font-size: 13px;
    }
    .rag-dev label { display: flex; align-items: center; gap: 8px; font-weight: 700; }
    .rag-dev select { width: auto; padding: 6px 10px; font: inherit; }
    .rag-banner {
      margin-bottom: 14px; padding: 10px 14px; border-radius: var(--radius-sm);
      background: #fffbeb; color: #92400e; font-size: 14px;
    }
    #rag-log {
      display: flex; flex-direction: column; gap: 12px; min-height: 260px; max-height: 52vh;
      overflow-y: auto; padding: 4px 2px 12px;
    }
    .rag-msg {
      max-width: 78%; padding: 12px 15px; border-radius: 14px; line-height: 1.5;
      white-space: pre-wrap; overflow-wrap: anywhere;
    }
    .rag-msg.user { align-self: flex-end; background: var(--brand-600); color: #fff; }
    .rag-msg.bot { align-self: flex-start; background: var(--bg); border: 1px solid var(--line); }
    .rag-msg.bot.pending { color: var(--ink-500); font-style: italic; }
    .rag-msg.bot.denied { background: #fef2f2; border-color: #fecaca; color: var(--bad); }
    .rag-meta {
      display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px;
      font-size: 12px; color: var(--ink-500); white-space: normal; font-style: normal;
    }
    .rag-label {
      padding: 2px 9px; border-radius: 999px; font-weight: 700; font-size: 11.5px;
      background: #eff4ff; color: var(--brand-700);
    }
    .rag-label.llm { background: #f1f5f9; color: var(--ink-700); }
    .rag-label.offline { background: #fffbeb; color: #92400e; }
    #rag-form { display: flex; gap: 10px; align-items: flex-end; margin-top: 8px; }
    #rag-input {
      flex: 1; min-height: 48px; max-height: 140px; resize: vertical; font: inherit;
      padding: 12px 14px; border: 1px solid var(--line); border-radius: var(--radius-sm);
    }
    #rag-form .btn { width: auto; min-width: 96px; min-height: 48px; }
    .rag-hint { margin-top: 8px; font-size: 12.5px; color: var(--ink-500); }
    .rag-error { min-height: 20px; margin-top: 8px; color: var(--bad); font-size: 14px; }
    .rag-ok { color: var(--ok); }
    body:has(#screen-assistant[data-guest]:not(.hidden)) #home-nav { display: none; }
    #home-nav .rag-nav-link { border: 0; background: transparent; font-family: inherit; }
    body:has(#screen-assistant:not(.hidden)) #rag-nav,
    body:has(#screen-inventory:not(.hidden)) #rag-inventory-nav {
      background: #eff4ff; color: var(--brand-700);
    }

    .inv-grid {
      display: grid; grid-template-columns: minmax(280px, 360px) minmax(0, 1fr); gap: 18px;
      align-items: start;
    }
    .inv-form label {
      display: grid; gap: 6px; margin-bottom: 12px;
      color: var(--ink-700); font-size: 13px; font-weight: 600;
    }
    .inv-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .inv-form .btn { margin-top: 4px; }
    .inv-dup { margin-top: 10px; }
    .inv-dup .btn-row { margin-top: 8px; }
    .inv-side { display: flex; flex-direction: column; gap: 18px; }
    .inv-prune-form { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; }
    .inv-prune-form label { display: grid; gap: 6px; font-size: 13px; font-weight: 600; }
    .inv-prune-form input { width: 110px; }
    .inv-prune-form .btn { width: auto; min-height: 47px; }
    .inv-table { width: 100%; border-collapse: collapse; font-size: 14px; }
    .inv-table th {
      text-align: left; font-size: 12px; color: var(--ink-500); font-weight: 600;
      padding: 0 8px 8px; border-bottom: 1px solid var(--line);
    }
    .inv-table td { padding: 10px 8px; border-bottom: 1px solid var(--line); vertical-align: middle; }
    .inv-table td.num { text-align: right; white-space: nowrap; }
    .inv-table .btn { width: auto; padding: 6px 12px; min-height: 0; font-size: 13px; }
    .inv-title { font-weight: 600; overflow-wrap: anywhere; }
    .inv-author { color: var(--ink-500); font-size: 13px; }
    .inv-scroll { max-height: 48vh; overflow-y: auto; }
    .inv-prune-list { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; }
    .inv-prune-list label { display: flex; gap: 10px; align-items: center; font-size: 14px; }
    .inv-prune-list input { width: auto; }
    @media (max-width: 760px) {
      .inv-grid { grid-template-columns: 1fr; }
      .rag-msg { max-width: 92%; }
    }
  </style>

  <section id="screen-assistant" class="screen hidden" aria-labelledby="rag-title">
    <main class="home-inner">
      <div class="rag-top">
        <h1 id="rag-title" class="rag-heading">Ask the assistant</h1>
        <button type="button" id="rag-back" class="link-btn">Back to Home</button>
      </div>
      <p class="rag-sub">Ask about the store, your account or books. Everything runs on this
        computer. Each answer says whether it came from the store's documents (RAG) or from
        the language model alone (LLM).</p>
      <div id="rag-dev" class="rag-dev hidden">
        <label>Test as
          <select id="rag-dev-role">
            <option value="">My real role</option>
            <option value="VS">Visitor</option>
            <option value="RC">Member</option>
            <option value="VC">VIP Customer</option>
            <option value="SU">Admin</option>
          </select>
        </label>
        <span>Developer mode: changes your role for the assistant and the Inventory page only.
          Nothing is saved.</span>
      </div>
      <div class="rag-card">
        <div id="rag-banner" class="rag-banner hidden" role="status"></div>
        <div id="rag-log" aria-live="polite"></div>
        <form id="rag-form" novalidate>
          <textarea id="rag-input" rows="1" maxlength="1000" aria-label="Your question"
                    placeholder="For example: How do I become a VIP?"></textarea>
          <button type="submit" id="rag-send" class="btn btn-primary">Send</button>
        </form>
        <p class="rag-hint">Press Enter to send, Shift+Enter for a new line.
          <button type="button" id="rag-clear" class="link-btn">Clear chat</button></p>
        <p id="rag-error" class="rag-error" role="alert"></p>
      </div>
    </main>
  </section>

  <section id="screen-inventory" class="screen hidden" aria-labelledby="inv-title">
    <main class="home-inner">
      <div class="rag-top">
        <h1 id="inv-title" class="rag-heading">Inventory</h1>
        <button type="button" id="inv-back" class="link-btn">Back to Home</button>
      </div>
      <p class="rag-sub">Add books, remove them, and prune titles nobody looks at. Removed books
        are hidden from the catalog but kept for old orders and reviews.</p>
      <div class="inv-grid">
        <form id="inv-form" class="rag-card inv-form" novalidate>
          <h2>Add a book</h2>
          <label>Title <input id="inv-title-input" type="text" autocomplete="off"></label>
          <label>Author <input id="inv-author" type="text" autocomplete="off"></label>
          <label>Category <input id="inv-category" type="text" autocomplete="off"></label>
          <div class="inv-pair">
            <label>Year <input id="inv-year" type="number" step="1" inputmode="numeric"></label>
            <label>Stock <input id="inv-stock" type="number" step="1" min="0" inputmode="numeric"></label>
          </div>
          <label>Price ($) <input id="inv-price" type="text" inputmode="decimal" placeholder="12.99"></label>
          <button type="submit" id="inv-add" class="btn btn-primary">Add book</button>
          <div id="inv-dup" class="inv-dup hidden">
            <p id="inv-dup-text"></p>
            <div class="btn-row">
              <button type="button" id="inv-dup-cancel" class="btn btn-ghost">Cancel</button>
              <button type="button" id="inv-dup-update" class="btn btn-primary">Add to stock</button>
            </div>
          </div>
          <p id="inv-form-status" class="rag-error" role="status"></p>
        </form>
        <div class="inv-side">
          <section class="rag-card" aria-labelledby="inv-prune-title">
            <h2 id="inv-prune-title">Auto-prune least viewed</h2>
            <form id="inv-prune-form" class="inv-prune-form" novalidate>
              <label>How many <input id="inv-prune-n" type="number" min="1" max="50" step="1" value="5"></label>
              <button type="submit" class="btn btn-soft">Suggest books</button>
            </form>
            <p class="rag-hint">Skips books on the to-order list and books added in the last 30
              days. Nothing is removed until you confirm.</p>
            <div id="inv-prune-list" class="inv-prune-list"></div>
            <button type="button" id="inv-prune-go" class="btn btn-primary hidden">Remove selected</button>
            <p id="inv-prune-status" class="rag-error" role="status"></p>
          </section>
          <section class="rag-card" aria-labelledby="inv-list-title">
            <h2 id="inv-list-title">Catalog</h2>
            <p id="inv-list-status" class="rag-error" role="status"></p>
            <div class="inv-scroll">
              <table class="inv-table">
                <thead><tr><th>Book</th><th>Category</th><th>Year</th><th>Price</th><th>Stock</th><th></th></tr></thead>
                <tbody id="inv-rows"></tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </main>
  </section>
</template>
<script>
  (() => {
    const template = el('rag-screen-template').content.cloneNode(true);
    document.head.append(template.querySelector('style'));
    el('home-view').append(template);

    function ragApi() {
      return (window.pywebview && window.pywebview.api && window.pywebview.api.rag) || null;
    }
    async function callRag(method, ...args) {
      const api = ragApi();
      if (!api) return { ok: false, error: 'The app is still starting. Please try again.' };
      try { return await api[method](...args); }
      catch (e) { return { ok: false, error: 'Something went wrong. Please try again.' }; }
    }
    function node(tag, className, text) {
      const n = document.createElement(tag);
      if (className) n.className = className;
      if (text != null) n.textContent = text;
      return n;
    }
    function showSignedIn(id) {
      show(id);
      document.body.dataset.view = 'home';
      window.scrollTo(0, 0);
    }

    // ================= Assistant (UC-12) =================
    const chat = el('screen-assistant');
    const log = el('rag-log');
    const input = el('rag-input');
    const send = el('rag-send');
    const chatError = el('rag-error');
    const banner = el('rag-banner');
    let asking = false;
    let chatOwner = null;  // who the visible conversation belongs to

    const LABELS = {
      'answered via RAG': ['Answered via RAG', ''],
      'answered via LLM': ['Answered via LLM', 'llm'],
      'offline: closest store document': ['Offline: store document', 'offline'],
    };

    function addMessage(kind, text) {
      const msg = node('div', 'rag-msg ' + kind, text);
      log.append(msg);
      log.scrollTop = log.scrollHeight;
      return msg;
    }
    function fillAnswer(msg, result) {
      msg.classList.remove('pending');
      msg.textContent = result.answer;
      if (!result.source) {
        if (result.answer.startsWith('Access Denied')) msg.classList.add('denied');
        return;
      }
      const [label, kind] = LABELS[result.source] || [result.source, ''];
      const meta = node('div', 'rag-meta');
      meta.append(node('span', 'rag-label ' + kind, label));
      if (result.sources && result.sources.length) {
        meta.append(node('span', '', 'From: ' + result.sources.join(', ')));
      }
      msg.append(meta);
      log.scrollTop = log.scrollHeight;
    }
    function greet() {
      log.replaceChildren();
      addMessage('bot', 'Hi! Ask me anything about Smart Bookstore, for example how deposits, ' +
        'reviews or VIP status work.');
    }

    async function checkStatus() {
      const status = await callRag('status');
      banner.classList.toggle('hidden', !!(status.ok && status.online));
      if (status.ok && !status.online) {
        banner.textContent = 'The assistant is offline: Ollama is not running on this computer. ' +
          'You will get the closest section of the store documents instead of a full answer.';
      }
    }

    async function openAssistant(guest) {
      const who = guest ? null : await callAuth('whoami');
      if (!guest && !(who?.ok && who.authenticated)) { enterHome(who); return; }
      const owner = guest ? 'visitor' : String(who.user_id);
      if (owner !== chatOwner) { chatOwner = owner; greet(); }
      if (guest) devBar.classList.add('hidden'); else refreshDev();
      chat.toggleAttribute('data-guest', guest);
      el('rag-back').textContent = guest ? 'Back to sign in' : 'Back to Home';
      chatError.textContent = '';
      showSignedIn('screen-assistant');
      input.focus();
      checkStatus();
    }

    async function ask() {
      const text = input.value.trim();
      if (asking || !text) return;
      asking = true;
      send.disabled = true;
      chatError.textContent = '';
      addMessage('user', text);
      input.value = '';
      const pending = addMessage('bot pending', 'Thinking…');
      const result = await callRag('ask', text);
      asking = false;
      send.disabled = false;
      if (!result.ok) {
        pending.remove();
        chatError.textContent = result.error || 'Could not get an answer. Please try again.';
        input.value = text;
      } else {
        fillAnswer(pending, result);
      }
      if (!chat.classList.contains('hidden')) input.focus();
    }

    el('rag-form').addEventListener('submit', (event) => { event.preventDefault(); ask(); });
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        ask();
      }
    });
    el('rag-clear').addEventListener('click', () => { greet(); input.focus(); });
    el('rag-back').addEventListener('click', () => {
      if (chat.hasAttribute('data-guest')) {
        chatOwner = null;  // a visitor's chat is not kept for the next person
        show('screen-login');
      } else {
        enterHome();
      }
    });

    // ================= Inventory (UC-13, Super-User) =================
    const rows = el('inv-rows');
    const listStatus = el('inv-list-status');
    const formStatus = el('inv-form-status');
    const pruneList = el('inv-prune-list');
    const pruneGo = el('inv-prune-go');
    const pruneStatus = el('inv-prune-status');
    const dup = el('inv-dup');
    let pendingFields = null;  // fields waiting for "Add to stock"
    let pruneN = 0;
    let busy = false;

    function setStatus(line, text, ok) {
      line.textContent = text || '';
      line.classList.toggle('rag-ok', !!ok);
    }
    // "12" or "12.5" -> cents, with no float math. null for anything else.
    function dollarsToCents(text) {
      const match = /^\s*\$?(\d{1,7})(?:\.(\d{1,2}))?\s*$/.exec(text);
      if (!match) return null;
      return Number(match[1]) * 100 + Number((match[2] || '').padEnd(2, '0'));
    }
    function wholeNumber(text) {
      return /^\s*-?\d+\s*$/.test(text) ? Number(text) : null;
    }

    async function loadBooks() {
      setStatus(listStatus, 'Loading…');
      const result = await callRag('list_books');
      rows.replaceChildren();
      if (!result.ok) { setStatus(listStatus, result.error); return; }
      setStatus(listStatus, result.books.length ? '' : 'The catalog is empty. Add a book to start.');
      for (const book of result.books) rows.append(bookRow(book));
    }

    function bookRow(book) {
      const tr = document.createElement('tr');
      const cell = node('td');
      cell.append(node('div', 'inv-title', book.title), node('div', 'inv-author', 'by ' + book.author));
      const remove = node('button', 'btn btn-ghost', 'Remove');
      remove.type = 'button';
      remove.addEventListener('click', async () => {
        if (remove.dataset.confirm !== 'yes') {
          remove.dataset.confirm = 'yes';
          remove.textContent = 'Confirm remove';
          remove.classList.replace('btn-ghost', 'btn-primary');
          return;
        }
        remove.disabled = true;
        const result = await callRag('remove_book', book.book_id);
        if (!result.ok) {
          remove.disabled = false;
          setStatus(listStatus, result.error);
          return;
        }
        setStatus(listStatus, 'Removed “' + book.title + '”.', true);
        tr.remove();
      });
      const action = node('td', 'num');
      action.append(remove);
      tr.append(cell, node('td', '', book.category), node('td', 'num', String(book.year)),
        node('td', 'num', formatMoney(book.price_cents)), node('td', 'num', String(book.stock)),
        action);
      return tr;
    }

    function readForm() {
      const price = dollarsToCents(el('inv-price').value);
      return {
        title: el('inv-title-input').value,
        author: el('inv-author').value,
        category: el('inv-category').value,
        year: wholeNumber(el('inv-year').value),
        stock: wholeNumber(el('inv-stock').value),
        price_cents: price,
      };
    }

    async function submitBook(fields) {
      if (busy) return;
      busy = true;
      el('inv-add').disabled = true;
      setStatus(formStatus, '');
      const result = await callRag('add_book', fields);
      busy = false;
      el('inv-add').disabled = false;
      if (result.ok) {
        dup.classList.add('hidden');
        pendingFields = null;
        el('inv-form').reset();
        const verb = fields.add_to_existing ? 'Updated stock for ' : 'Added ';
        setStatus(formStatus, verb + '“' + result.book.title + '”.', true);
        loadBooks();
        return;
      }
      if (result.duplicate_of) {
        pendingFields = fields;
        el('inv-dup-text').textContent = 'This book is already in the catalog. Add ' +
          fields.stock + ' to its stock instead? Its other details will not change.';
        dup.classList.remove('hidden');
        return;
      }
      setStatus(formStatus, result.error || 'Could not add the book.');
    }

    el('inv-form').addEventListener('submit', (event) => {
      event.preventDefault();
      dup.classList.add('hidden');
      if (el('inv-price').value.trim() && dollarsToCents(el('inv-price').value) === null) {
        setStatus(formStatus, 'Enter the price in dollars, for example 12.99.');
        return;
      }
      submitBook(readForm());
    });
    el('inv-dup-update').addEventListener('click', () => {
      if (pendingFields) submitBook({ ...pendingFields, add_to_existing: true });
    });
    el('inv-dup-cancel').addEventListener('click', () => {
      dup.classList.add('hidden');
      pendingFields = null;
    });

    el('inv-prune-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      pruneList.replaceChildren();
      pruneGo.classList.add('hidden');
      const n = wholeNumber(el('inv-prune-n').value);
      const result = await callRag('suggest_prune', n);
      if (!result.ok) { setStatus(pruneStatus, result.error); return; }
      if (!result.books.length) { setStatus(pruneStatus, 'No books meet the pruning criteria.'); return; }
      pruneN = n;
      setStatus(pruneStatus, 'Untick any book you want to keep, then confirm.');
      for (const book of result.books) {
        const label = node('label');
        const box = node('input');
        box.type = 'checkbox';
        box.checked = true;
        box.value = book.book_id;
        label.append(box, node('span', '', book.title + ' — ' + book.author));
        pruneList.append(label);
      }
      pruneGo.classList.remove('hidden');
    });
    pruneGo.addEventListener('click', async () => {
      const ids = [...pruneList.querySelectorAll('input:checked')].map((box) => Number(box.value));
      if (!ids.length) { setStatus(pruneStatus, 'Select at least one book to remove.'); return; }
      pruneGo.disabled = true;
      const result = await callRag('prune', pruneN, ids);
      pruneGo.disabled = false;
      if (!result.ok) { setStatus(pruneStatus, result.error); return; }
      pruneList.replaceChildren();
      pruneGo.classList.add('hidden');
      let text = 'Removed ' + result.removed.length + (result.removed.length === 1 ? ' book.' : ' books.');
      if (result.skipped) text += ' ' + result.skipped + ' skipped because the list changed; suggest again.';
      setStatus(pruneStatus, text, true);
      loadBooks();
    });

    async function openInventory() {
      const who = await callAuth('whoami');
      if (!(who?.ok && who.authenticated)) { enterHome(who); return; }
      // The controller decides, so a developer "Test as Admin" role counts too.
      if (!(await callRag('list_books')).ok) { enterHome(who); return; }
      showSignedIn('screen-inventory');
      setStatus(formStatus, '');
      setStatus(pruneStatus, '');
      pruneList.replaceChildren();
      pruneGo.classList.add('hidden');
      dup.classList.add('hidden');
      loadBooks();
    }
    el('inv-back').addEventListener('click', () => enterHome());

    // ================= Developer "Test as" role switch =================
    const devBar = el('rag-dev');
    const devSelect = el('rag-dev-role');
    let devRole = null;  // the role the controller is using for this subsystem
    let syncInventoryNav = () => {};

    function applyDev(result) {
      const on = !!(result?.ok && result.enabled);
      devRole = on ? result.role : null;
      if (on) {
        devSelect.options[0].textContent = 'My real role (' + roleLabel(result.real_role) + ')';
        devSelect.value = result.role === result.real_role ? '' : result.role;
      }
      if (!chat.hasAttribute('data-guest')) devBar.classList.toggle('hidden', !on);
      syncInventoryNav();
    }
    async function refreshDev() { applyDev(await callRag('dev_options')); }

    devSelect.addEventListener('change', async () => {
      const result = await callRag('set_test_role', devSelect.value || null);
      if (!result.ok) { chatError.textContent = result.error; await refreshDev(); return; }
      applyDev(result);
      greet();
      addMessage('bot', 'Now answering as ' + roleLabel(result.role) + '.');
      input.focus();
    });

    // ================= Shell hooks =================
    function navButton(id, label, action) {
      const button = node('button', 'nav-link rag-nav-link', label);
      button.id = id;
      button.type = 'button';
      button.addEventListener('click', action);
      return button;
    }
    const oldNav = [...document.querySelectorAll('#home-nav .nav-link')]
      .find((link) => link.textContent.trim() === 'Assistant');
    if (oldNav) oldNav.replaceWith(navButton('rag-nav', 'Assistant', () => openAssistant(false)));

    const accountsNav = el('nav-su-accounts');
    if (accountsNav) {
      const inventoryNav = navButton('rag-inventory-nav', 'Inventory', openInventory);
      accountsNav.after(inventoryNav);
      // In developer mode the test role decides; otherwise the shell's Admin-only Accounts link.
      syncInventoryNav = () => inventoryNav.classList.toggle('hidden',
        devRole ? devRole !== 'SU' : accountsNav.classList.contains('hidden'));
      syncInventoryNav();
      // The shell toggles the Accounts link on every sign-in, so check the test role again too.
      new MutationObserver(refreshDev).observe(accountsNav, { attributes: true, attributeFilter: ['class'] });
    }

    const guestLink = node('button', 'link-btn', 'Ask the assistant as a visitor');
    guestLink.id = 'rag-guest';
    guestLink.type = 'button';
    guestLink.addEventListener('click', () => openAssistant(true));
    el('screen-login').append(guestLink);
  })();
</script>
"""
