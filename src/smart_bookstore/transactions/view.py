"""Balance, deposit, history, finance and purchase UI (S3) for the BookHub desktop shell.

Customers (RC, VC) get the Balance Manager: balance, deposit form and transaction history.
The Super-User gets a finance summary instead. A Purchase button is added to the catalog's
book details dialog (UC-07).

This file only holds HTML, CSS and JavaScript. All money rules live in `controller.py`;
the page talks to it through `pywebview.api.txn.*`. Amounts are whole cents on the wire and
dollars on screen.

It depends on three things from other subsystems, each marked in their own view file:
  - `#balance-nav` and `#home-deposit` in the shell (auth/view.py)
  - `#catalog-details` and its `data-book-id` attribute (catalog/view.py)
So `BALANCE_HTML` must be mounted after the catalog's HTML (see `__main__.py`).
"""

BALANCE_HTML = r"""
<template id="balance-screen-template">
  <style>
    #screen-balance .balance-top {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
      flex-wrap: wrap; margin-bottom: 6px;
    }
    .balance-heading { font-size: 30px; line-height: 1.2; }
    #screen-balance .balance-sub { color: var(--ink-600); margin-bottom: 20px; }
    .balance-stats {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px;
      margin-bottom: 18px;
    }
    .balance-stat, .balance-card {
      background: var(--card); border: 1px solid var(--line);
      border-radius: var(--radius-md); box-shadow: var(--shadow-sm);
    }
    .balance-stat { padding: 18px 20px; }
    .balance-stat-label { color: var(--ink-500); font-size: 13px; font-weight: 600; }
    .balance-stat-value {
      margin-top: 4px; font-size: 28px; font-weight: 700; letter-spacing: -0.02em;
      overflow-wrap: anywhere;
    }
    .balance-stat-value.negative { color: var(--bad); }
    .balance-stat-value.small { font-size: 20px; }
    .status-pill {
      display: inline-flex; align-items: center; gap: 6px; padding: 3px 12px;
      border-radius: 999px; font-size: 16px; font-weight: 600;
    }
    .status-pill::before {
      content: ""; width: 8px; height: 8px; border-radius: 50%; background: currentColor;
    }
    .status-pill.ok { color: var(--ok); background: #f0fdf4; }
    .status-pill.bad { color: var(--bad); background: #fef2f2; }
    .balance-grid {
      display: grid; grid-template-columns: minmax(280px, 360px) minmax(0, 1fr); gap: 18px;
      align-items: start;
    }
    .balance-card { padding: 22px; }
    .balance-card h2 { font-size: 18px; margin-bottom: 14px; }
    .balance-card label {
      display: grid; gap: 6px; margin-bottom: 14px;
      color: var(--ink-700); font-size: 13px; font-weight: 600;
    }
    .balance-card select, .balance-card input[type="date"] {
      width: 100%; min-height: 47px; padding: 10px 12px; font: inherit; font-size: 15px;
      font-weight: 400; background: var(--card); color: var(--ink-900);
      border: 1px solid var(--line); border-radius: var(--radius-sm);
    }
    .amount-field { position: relative; }
    .amount-field .amount-prefix {
      position: absolute; left: 14px; top: 50%; transform: translateY(-50%);
      color: var(--ink-500); pointer-events: none;
    }
    .amount-field input { padding-left: 28px; }
    .amount-chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 16px; }
    .amount-chips button {
      padding: 6px 14px; font: inherit; font-size: 14px; font-weight: 600; cursor: pointer;
      color: var(--ink-700); background: #fff; border: 1px solid var(--line); border-radius: 999px;
    }
    .amount-chips button:hover { background: #f8fafc; border-color: #cbd5e1; }
    .balance-help { color: var(--ink-500); font-size: 12.5px; font-weight: 400; }
    #balance-error { margin-top: 12px; color: var(--bad); }
    #balance-notice { margin-top: 12px; color: var(--ok); font-weight: 600; }
    #balance-error:empty, #balance-notice:empty { display: none; }
    .history-head {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      flex-wrap: wrap; margin-bottom: 12px;
    }
    .history-head h2 { margin: 0; }
    .history-head label { margin: 0; display: flex; align-items: center; gap: 8px; }
    .history-head select { width: auto; min-height: 40px; }
    .history-wrap { overflow-x: auto; }
    .history-table { width: 100%; border-collapse: collapse; font-size: 14px; }
    .history-table th {
      padding: 10px 12px; text-align: left; color: var(--ink-500); font-size: 12.5px;
      font-weight: 600; background: #f8fafc; border-bottom: 1px solid var(--line);
    }
    .history-table td { padding: 12px; border-bottom: 1px solid var(--line-soft); }
    .history-table .num { text-align: right; font-variant-numeric: tabular-nums; }
    .type-pill {
      display: inline-block; padding: 2px 10px; border-radius: 999px;
      font-size: 12.5px; font-weight: 600;
    }
    .type-deposit { background: #f0fdf4; color: var(--ok); }
    .type-purchase { background: #eff4ff; color: var(--brand-700); }
    .type-fine { background: #fef2f2; color: var(--bad); }
    .amount-in { color: var(--ok); font-weight: 600; }
    .amount-out { font-weight: 600; }
    #screen-balance .empty-state { margin-top: 8px; }
    .finance-form { display: flex; flex-wrap: wrap; align-items: end; gap: 12px; }
    .finance-form label { margin: 0; min-width: 170px; }
    .finance-form .btn { width: auto; min-height: 47px; }
    #home-nav .balance-nav-link { border: 0; background: transparent; font-family: inherit; }
    #home-nav .balance-nav-link:hover { background: var(--bg); }
    body:has(#screen-balance:not(.hidden)) #balance-nav {
      background: var(--bg); color: var(--brand-700);
    }
    #txn-purchase { margin: 0 0 18px; }
    #txn-purchase .txn-purchase-row {
      display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px;
    }
    #txn-purchase .btn-primary { width: auto; min-width: 130px; }
    #txn-purchase-prompt { margin-bottom: 10px; color: var(--ink-700); }
    #txn-purchase-status { margin-top: 10px; font-size: 14px; color: var(--ink-700); }
    #txn-purchase-status.error { color: var(--bad); }
    #txn-purchase-status.success { color: var(--ok); font-weight: 600; }
    @media (max-width: 760px) {
      .balance-grid { grid-template-columns: 1fr; }
    }
  </style>
  <section id="screen-balance" class="screen hidden" aria-labelledby="balance-title">
    <main class="home-inner">
      <div class="balance-top">
        <h1 id="balance-title" class="balance-heading">Balance Manager</h1>
        <button type="button" id="balance-back" class="link-btn">Back to Home</button>
      </div>
      <p id="balance-sub" class="balance-sub"></p>
      <div id="balance-stats" class="balance-stats">
        <div class="balance-stat">
          <div class="balance-stat-label">Current balance</div>
          <div id="balance-value" class="balance-stat-value">&mdash;</div>
        </div>
        <div class="balance-stat">
          <div class="balance-stat-label">Account status</div>
          <div class="balance-stat-value small"><span id="balance-status">&mdash;</span></div>
        </div>
        <div class="balance-stat">
          <div class="balance-stat-label">Account type</div>
          <div id="balance-type" class="balance-stat-value small">&mdash;</div>
        </div>
      </div>

      <div id="balance-customer" class="balance-grid">
        <form id="deposit-form" class="balance-card" novalidate>
          <h2>Make a deposit</h2>
          <label for="deposit-amount">
            Amount
            <span class="amount-field">
              <span class="amount-prefix" aria-hidden="true">$</span>
              <input id="deposit-amount" name="amount" type="text" inputmode="decimal"
                     autocomplete="off" placeholder="0.00" aria-describedby="deposit-help">
            </span>
            <span id="deposit-help" class="balance-help">Whole cents only, for example 25 or 25.50.</span>
          </label>
          <div class="amount-chips" role="group" aria-label="Quick amounts">
            <button type="button" data-amount="25">$25</button>
            <button type="button" data-amount="50">$50</button>
            <button type="button" data-amount="100">$100</button>
            <button type="button" data-amount="250">$250</button>
          </div>
          <label for="deposit-method">
            Payment method
            <select id="deposit-method" aria-describedby="method-help">
              <option>Credit card</option>
              <option>Debit card</option>
              <option>Bank transfer</option>
            </select>
            <span id="method-help" class="balance-help">
              Simulated: no real payment is made and the method is not stored.
            </span>
          </label>
          <button id="deposit-submit" type="submit" class="btn btn-primary">Deposit</button>
          <p id="balance-error" role="alert"></p>
          <p id="balance-notice" role="status"></p>
        </form>
        <section class="balance-card" aria-labelledby="history-title">
          <div class="history-head">
            <h2 id="history-title">Transaction history</h2>
            <label for="history-filter">
              Show
              <select id="history-filter">
                <option value="">All types</option>
                <option value="deposit">Deposits</option>
                <option value="purchase">Purchases</option>
                <option value="fine">Fines</option>
              </select>
            </label>
          </div>
          <div class="history-wrap">
            <table class="history-table">
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Description</th>
                  <th scope="col">Type</th>
                  <th scope="col" class="num">Amount</th>
                </tr>
              </thead>
              <tbody id="history-rows"></tbody>
            </table>
          </div>
          <p id="history-empty" class="empty-state hidden"></p>
          <p id="history-count" class="balance-help" role="status"></p>
        </section>
      </div>

      <div id="balance-admin" class="hidden">
        <form id="finance-form" class="balance-card" novalidate>
          <h2>Choose a period</h2>
          <div class="finance-form">
            <label for="finance-from">
              From
              <input id="finance-from" type="date">
            </label>
            <label for="finance-to">
              To
              <input id="finance-to" type="date">
            </label>
            <button type="submit" class="btn btn-primary">Apply</button>
            <button type="button" id="finance-clear" class="btn btn-ghost">All time</button>
          </div>
          <p id="finance-error" role="alert" style="color:var(--bad);margin-top:12px"></p>
        </form>
        <div class="balance-stats" style="margin-top:18px">
          <div class="balance-stat">
            <div class="balance-stat-label">Total revenue</div>
            <div id="finance-revenue" class="balance-stat-value">&mdash;</div>
          </div>
          <div class="balance-stat">
            <div class="balance-stat-label">Overdraft fines</div>
            <div id="finance-fines" class="balance-stat-value">&mdash;</div>
          </div>
          <div class="balance-stat">
            <div class="balance-stat-label">Period</div>
            <div id="finance-range" class="balance-stat-value small" role="status">&mdash;</div>
          </div>
        </div>
      </div>
    </main>
  </section>
</template>
<script>
  (() => {
    const template = el('balance-screen-template').content.cloneNode(true);
    document.head.append(template.querySelector('style'));
    el('home-view').append(template);

    const screen = el('screen-balance');
    const form = el('deposit-form');
    const amount = el('deposit-amount');
    const submit = el('deposit-submit');
    const errorLine = el('balance-error');
    const noticeLine = el('balance-notice');
    const rows = el('history-rows');
    const filter = el('history-filter');
    const financeError = el('finance-error');
    let who = null;
    let revision = 0;
    let entries = [];
    let depositing = false;

    function txnApi() {
      return (window.pywebview && window.pywebview.api && window.pywebview.api.txn) || null;
    }
    async function callTxn(method, ...args) {
      const api = txnApi();
      if (!api) return { ok: false, error: 'The balance service is not ready yet. Please try again.' };
      try { return await api[method](...args); }
      catch (e) { return { ok: false, error: 'Something went wrong. Please try again.' }; }
    }

    // Negative balances read as "-$6.00", not "$-6.00".
    function money(cents) {
      return (cents < 0 ? '-' : '') + formatMoney(Math.abs(cents));
    }

    // "25" or "25.5" -> cents. Returns null for anything else (no float math involved).
    function dollarsToCents(text) {
      const match = /^\s*(\d{1,7})(?:\.(\d{1,2}))?\s*$/.exec(text);
      if (!match) return null;
      const cents = Number(match[1]) * 100 + Number((match[2] || '').padEnd(2, '0'));
      return cents > 0 ? cents : null;
    }

    function isCurrent(token) {
      return token === revision && !screen.classList.contains('hidden');
    }
    function clearMessages() {
      errorLine.textContent = '';
      noticeLine.textContent = '';
      financeError.textContent = '';
    }

    function setBalance(cents) {
      const value = el('balance-value');
      value.textContent = money(cents);
      value.classList.toggle('negative', cents < 0);
      el('home-balance').textContent = money(cents);
    }
    function setStatus(status) {
      const pill = el('balance-status');
      pill.textContent = status;
      pill.className = 'status-pill ' + (status === 'Active' ? 'ok' : 'bad');
    }

    function historyRow(entry) {
      const row = document.createElement('tr');
      const date = document.createElement('td');
      // Stored in UTC; shown as the local calendar day (YYYY-MM-DD).
      const when = new Date(entry.created_at);
      date.textContent = isNaN(when) ? '' : [when.getFullYear(),
        String(when.getMonth() + 1).padStart(2, '0'), String(when.getDate()).padStart(2, '0')].join('-');
      const description = document.createElement('td');
      description.textContent = entry.description || entry.type;
      const typeCell = document.createElement('td');
      const pill = document.createElement('span');
      pill.className = 'type-pill type-' + entry.type;
      pill.textContent = entry.type.charAt(0).toUpperCase() + entry.type.slice(1);
      typeCell.append(pill);
      const amountCell = document.createElement('td');
      amountCell.className = 'num ' + (entry.amount_cents >= 0 ? 'amount-in' : 'amount-out');
      amountCell.textContent = (entry.amount_cents >= 0 ? '+' : '-') + formatMoney(Math.abs(entry.amount_cents));
      row.append(date, description, typeCell, amountCell);
      return row;
    }

    function renderHistory() {
      const type = filter.value;
      const shown = entries.filter((entry) => !type || entry.type === type);
      rows.replaceChildren(...shown.map(historyRow));
      const empty = el('history-empty');
      empty.classList.toggle('hidden', shown.length > 0);
      if (!shown.length) {
        empty.textContent = entries.length
          ? 'No transactions of this type.'
          : 'No transactions yet. Your deposits and purchases will appear here.';
      }
      el('history-count').textContent = shown.length
        ? shown.length + (shown.length === 1 ? ' transaction' : ' transactions') : '';
    }

    async function loadBalance(token) {
      const result = await callTxn('get_balance', who.user_id);
      if (!isCurrent(token)) return;
      if (!result?.ok) { errorLine.textContent = result?.error || 'Could not load your balance.'; return; }
      setBalance(result.balance);
      setStatus(result.status);
      el('balance-type').textContent = roleLabel(result.role);
    }

    async function loadHistory(token) {
      const result = await callTxn('get_history', who.user_id);
      if (!isCurrent(token)) return;
      if (!result?.ok || !Array.isArray(result.entries)) {
        errorLine.textContent = result?.error || 'Could not load your transaction history.';
        return;
      }
      entries = result.entries;
      renderHistory();
    }

    async function loadSummary(token) {
      financeError.textContent = '';
      const from = el('finance-from').value;
      const to = el('finance-to').value;
      if (Boolean(from) !== Boolean(to)) {
        financeError.textContent = 'Choose both dates, or leave both empty for all time.';
        return;
      }
      if (from && to && from > to) {
        financeError.textContent = 'The start date must be on or before the end date.';
        return;
      }
      const result = await callTxn('finance_summary', who.user_id, from && to ? from + '/' + to : null);
      if (!isCurrent(token)) return;
      if (!result?.ok) { financeError.textContent = result?.error || 'Could not load the summary.'; return; }
      el('finance-revenue').textContent = money(result.revenue_cents);
      el('finance-fines').textContent = money(result.fines_cents);
      el('finance-range').textContent = from && to ? from + ' to ' + to : 'All time';
    }

    async function openBalance(focusAmount) {
      const token = ++revision;
      const session = await callAuth('whoami');
      if (token !== revision) return;
      if (!(session?.ok && session.authenticated)) { show('screen-login'); return; }
      who = session;
      show('screen-balance');
      document.body.dataset.view = 'home';
      window.scrollTo(0, 0);
      clearMessages();
      const admin = who.role === 'SU';
      el('balance-customer').classList.toggle('hidden', admin);
      el('balance-admin').classList.toggle('hidden', !admin);
      el('balance-stats').classList.toggle('hidden', admin);
      el('balance-title').textContent = admin ? 'Finance summary' : 'Balance Manager';
      el('balance-sub').textContent = admin
        ? 'Revenue and overdraft fines across all customers.'
        : 'Add money to your store balance and see your past transactions.';
      if (admin) {
        await loadSummary(token);
        return;
      }
      if (focusAmount) amount.focus();
      await Promise.all([loadBalance(token), loadHistory(token)]);
    }

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (depositing || !who) return;
      clearMessages();
      const cents = dollarsToCents(amount.value);
      if (cents === null) {
        errorLine.textContent = 'Enter a deposit amount greater than $0.00, for example 25 or 25.50.';
        amount.focus();
        return;
      }
      const token = revision;
      depositing = true;
      submit.disabled = true;
      const result = await callTxn('deposit', who.user_id, cents);
      depositing = false;
      submit.disabled = false;
      if (!isCurrent(token)) return;
      if (!result?.ok) {
        errorLine.textContent = result?.error || 'The deposit could not be completed.';
        return;
      }
      amount.value = '';
      setBalance(result.balance);
      setStatus(result.status);
      noticeLine.textContent = 'Deposited ' + money(cents) + '. New balance: ' + money(result.balance) + '.'
        + (result.status === 'Suspended'
          ? ' Your account stays suspended until an administrator reinstates it.' : '');
      loadHistory(token);
    });

    for (const chip of form.querySelectorAll('.amount-chips button')) {
      chip.addEventListener('click', () => {
        amount.value = chip.dataset.amount;
        amount.focus();
      });
    }
    filter.addEventListener('change', renderHistory);
    el('balance-back').addEventListener('click', () => { revision++; enterHome(); });
    el('finance-form').addEventListener('submit', (event) => {
      event.preventDefault();
      loadSummary(revision);
    });
    el('finance-clear').addEventListener('click', () => {
      el('finance-from').value = '';
      el('finance-to').value = '';
      loadSummary(revision);
    });

    // ---- shell hooks: the Balance nav link and the Deposit button on Home ----
    const navLink = el('balance-nav');
    if (navLink) {
      const button = document.createElement('button');
      button.id = 'balance-nav';
      button.type = 'button';
      button.className = 'nav-link balance-nav-link';
      button.textContent = navLink.textContent.trim();
      button.addEventListener('click', () => openBalance(false));
      navLink.replaceWith(button);
    }
    const homeDeposit = el('home-deposit');
    if (homeDeposit) {
      homeDeposit.disabled = false;
      homeDeposit.removeAttribute('title');
      homeDeposit.addEventListener('click', () => openBalance(true));
    }

    // ---- Purchase button inside the catalog's book details dialog (UC-07) ----
    const details = el('catalog-details');
    if (!details) return;
    const area = document.createElement('div');
    area.id = 'txn-purchase';
    area.className = 'hidden';
    area.innerHTML =
      '<p id="txn-purchase-prompt" class="hidden"></p>' +
      '<div class="txn-purchase-row">' +
        '<button type="button" id="txn-purchase-cancel" class="btn btn-ghost hidden">Cancel</button>' +
        '<button type="button" id="txn-purchase-go" class="btn btn-primary">Purchase</button>' +
      '</div>' +
      '<p id="txn-purchase-status" role="status"></p>';
    details.querySelector('form').before(area);
    const prompt = el('txn-purchase-prompt');
    const cancel = el('txn-purchase-cancel');
    const go = el('txn-purchase-go');
    const status = el('txn-purchase-status');
    let confirming = false;
    let purchasing = false;
    let signOutAfterClose = false;

    function setPurchaseStatus(text, kind) {
      status.textContent = text;
      status.className = kind || '';
    }
    function resetConfirm() {
      confirming = false;
      prompt.classList.add('hidden');
      cancel.classList.add('hidden');
      go.textContent = 'Purchase';
    }
    function resetPurchase() {
      resetConfirm();
      go.classList.remove('hidden');
      go.disabled = false;
      setPurchaseStatus('', '');
    }

    async function onDetailsOpen() {
      resetPurchase();
      area.classList.add('hidden');
      const session = await callAuth('whoami');
      if (!details.open) return;
      const bookId = Number(details.dataset.bookId);
      const canBuy = Boolean(session?.ok && session.authenticated)
        && ['RC', 'VC'].includes(session.role) && Number.isInteger(bookId);
      if (!canBuy) return;
      who = session;
      area.classList.remove('hidden');
      if (/out of stock/i.test(el('catalog-detail-stock').textContent)) {
        go.disabled = true;
        setPurchaseStatus('This book is out of stock.', 'error');
      }
    }

    go.addEventListener('click', async () => {
      if (purchasing || !who) return;
      if (!confirming) {
        confirming = true;
        prompt.textContent = 'Buy "' + el('catalog-detail-title').textContent + '" for '
          + el('catalog-detail-price').textContent + '?'
          + (who.role === 'VC' ? ' Your 10% VIP discount is applied at checkout.' : '');
        prompt.classList.remove('hidden');
        cancel.classList.remove('hidden');
        go.textContent = 'Confirm purchase';
        go.focus();
        return;
      }
      purchasing = true;
      go.disabled = true;
      cancel.disabled = true;
      setPurchaseStatus('Processing\u2026', '');
      const result = await callTxn('purchase', who.user_id, Number(details.dataset.bookId));
      purchasing = false;
      cancel.disabled = false;
      resetConfirm();
      if (!result?.ok) {
        go.disabled = false;
        setPurchaseStatus(result?.error || 'The purchase could not be completed.', 'error');
        return;
      }
      el('home-balance').textContent = money(result.balance);
      const stock = /^(\d+) in stock/.exec(el('catalog-detail-stock').textContent);
      if (stock) {
        const left = Number(stock[1]) - 1;
        el('catalog-detail-stock').textContent = left > 0 ? left + ' in stock' : 'Out of stock';
      }
      go.classList.add('hidden');
      signOutAfterClose = Boolean(result.suspended);
      setPurchaseStatus(
        result.message + (result.suspended ? ' You will be signed out when you close this window.' : ''),
        result.suspended ? 'error' : 'success');
    });
    cancel.addEventListener('click', () => { resetConfirm(); go.focus(); });
    new MutationObserver(() => { if (details.open) onDetailsOpen(); })
      .observe(details, { attributes: true, attributeFilter: ['open'] });
    details.addEventListener('close', () => {
      resetPurchase();
      if (signOutAfterClose) {
        signOutAfterClose = false;
        enterHome();  // whoami now reports the suspended account as signed out
      }
    });
  })();
</script>
"""
