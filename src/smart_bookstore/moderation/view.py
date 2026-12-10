"""Moderation screen for the Super-User (UC-10, UC-11) in the desktop shell.

Mount after the auth shell (see `__main__.py`). It adds:
  - a "Moderation" link after `#nav-su-accounts`, shown only when that link is (Super-User),
  - `#screen-moderation`: the taboo word list (add and remove), the to-order and no-order
    lists, the latest published reviews, and the latest blocked reviews.
The page talks to `pywebview.api.moderation.*`. The backend checks the Super-User role itself.
"""

MODERATION_HTML = r"""
<template id="moderation-screen-template">
  <style>
    #screen-moderation .mod-top {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
      flex-wrap: wrap; margin-bottom: 6px;
    }
    #screen-moderation .mod-heading { font-size: 30px; line-height: 1.2; }
    #screen-moderation .mod-sub { color: var(--ink-600); margin-bottom: 18px; }
    .mod-grid {
      display: grid; grid-template-columns: minmax(280px, 380px) minmax(0, 1fr); gap: 18px;
      align-items: start;
    }
    .mod-col { display: flex; flex-direction: column; gap: 18px; }
    .mod-card {
      background: var(--card); border: 1px solid var(--line);
      border-radius: var(--radius-md); box-shadow: var(--shadow-sm); padding: 22px;
    }
    .mod-card h2 { font-size: 18px; margin-bottom: 6px; }
    .mod-hint { font-size: 13px; color: var(--ink-500); margin-bottom: 14px; }
    #mod-word-form { display: flex; gap: 10px; }
    #mod-word-form .btn { width: auto; }
    .mod-words { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
    .mod-word {
      display: inline-flex; align-items: center; gap: 6px; padding: 6px 8px 6px 14px;
      border-radius: 999px; background: #fef2f2; color: var(--bad);
      font-size: 13.5px; font-weight: 600;
    }
    .mod-word button {
      border: 0; background: transparent; color: inherit; cursor: pointer;
      font: inherit; font-size: 16px; line-height: 1; padding: 0 4px;
    }
    .mod-status { min-height: 20px; margin-top: 10px; font-size: 14px; color: var(--ok); }
    .mod-status.error { color: var(--bad); }
    .mod-list { display: flex; flex-direction: column; gap: 8px; }
    .mod-list-item {
      display: flex; justify-content: space-between; gap: 12px; font-size: 14px;
      padding: 8px 0; border-bottom: 1px solid var(--line);
    }
    .mod-list-item:last-child { border-bottom: 0; }
    .mod-empty { font-size: 13.5px; color: var(--ink-500); }
    .mod-review { padding: 12px 0; border-bottom: 1px solid var(--line); }
    .mod-review:last-child { border-bottom: 0; }
    .mod-review-head {
      display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px;
      color: var(--ink-500);
    }
    .mod-review-head strong { color: var(--ink-900); font-size: 14px; }
    .mod-review-text { margin-top: 6px; font-size: 14px; overflow-wrap: anywhere; }
    .mod-tag {
      padding: 2px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700;
      background: #f1f5f9; color: var(--ink-700);
    }
    .mod-tag.ok { background: #ecfdf5; color: var(--ok); }
    .mod-tag.warn { background: #fffbeb; color: #92400e; }
    .mod-tag.bad { background: #fef2f2; color: var(--bad); }
    .mod-scroll { max-height: 46vh; overflow-y: auto; }
    #home-nav .mod-nav-link { border: 0; background: transparent; font-family: inherit; }
    body:has(#screen-moderation:not(.hidden)) #mod-nav { background: #eff4ff; color: var(--brand-700); }
    @media (max-width: 760px) { .mod-grid { grid-template-columns: 1fr; } }
  </style>

  <section id="screen-moderation" class="screen hidden" aria-labelledby="mod-title">
    <main class="home-inner">
      <div class="mod-top">
        <h1 id="mod-title" class="mod-heading">Moderation</h1>
        <button type="button" id="mod-back" class="link-btn">Back to Home</button>
      </div>
      <p class="mod-sub">Reviews with 1 to 3 taboo words are posted with the words masked.
        Reviews with more than 3 are blocked, and the writer gets a warning.</p>
      <p id="mod-error" class="mod-status error" role="alert"></p>
      <div class="mod-grid">
        <div class="mod-col">
          <section class="mod-card" aria-labelledby="mod-words-title">
            <h2 id="mod-words-title">Taboo words</h2>
            <p class="mod-hint">Changes apply to the next review at once.</p>
            <form id="mod-word-form" novalidate>
              <input id="mod-word" type="text" autocomplete="off" maxlength="40"
                     placeholder="Add a word" aria-label="New taboo word">
              <button type="submit" class="btn btn-primary">Add</button>
            </form>
            <p id="mod-word-status" class="mod-status" role="status"></p>
            <div id="mod-words" class="mod-words"></div>
          </section>
          <section class="mod-card" aria-labelledby="mod-order-title">
            <h2 id="mod-order-title">Order lists</h2>
            <p class="mod-hint">A book with more than 3 reviews goes on the to-order list when
              its average is above 4, or on the no-order list when it is below 2.</p>
            <h3 class="section-title" style="font-size:14px;margin-bottom:6px">To order</h3>
            <div id="mod-to-order" class="mod-list"></div>
            <h3 class="section-title" style="font-size:14px;margin:16px 0 6px">Do not order</h3>
            <div id="mod-no-order" class="mod-list"></div>
          </section>
        </div>
        <div class="mod-col">
          <section class="mod-card" aria-labelledby="mod-blocked-title">
            <h2 id="mod-blocked-title">Blocked reviews</h2>
            <p class="mod-hint">Never shown to customers. Each one added a warning to its writer.</p>
            <div id="mod-blocked" class="mod-scroll"></div>
          </section>
          <section class="mod-card" aria-labelledby="mod-recent-title">
            <h2 id="mod-recent-title">Latest reviews</h2>
            <div id="mod-recent" class="mod-scroll"></div>
          </section>
        </div>
      </div>
    </main>
  </section>
</template>
<script>
  (() => {
    const template = el('moderation-screen-template').content.cloneNode(true);
    document.head.append(template.querySelector('style'));
    el('home-view').append(template);

    const wordForm = el('mod-word-form');
    const wordInput = el('mod-word');
    const wordStatus = el('mod-word-status');
    const errorBox = el('mod-error');

    async function callModeration(method, ...args) {
      const api = window.pywebview && window.pywebview.api && window.pywebview.api.moderation;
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
    function stars(rating) {
      const full = Math.max(0, Math.min(5, Math.round(rating)));
      return '★'.repeat(full) + '☆'.repeat(5 - full);
    }
    function setWordStatus(message, isError) {
      wordStatus.textContent = message;
      wordStatus.classList.toggle('error', Boolean(isError));
    }

    function renderWords(words) {
      const box = el('mod-words');
      box.replaceChildren();
      if (!words.length) { box.append(node('p', 'mod-empty', 'No taboo words yet.')); return; }
      for (const word of words) {
        const chip = node('span', 'mod-word', word);
        const remove = node('button', null, '×');
        remove.type = 'button';
        remove.title = 'Remove ' + word;
        remove.setAttribute('aria-label', 'Remove ' + word);
        remove.addEventListener('click', async () => {
          remove.disabled = true;
          const result = await callModeration('remove_taboo_word', word);
          if (!result.ok) { remove.disabled = false; setWordStatus(result.error, true); return; }
          setWordStatus('Removed “' + word + '”.', false);
          load();
        });
        chip.append(remove);
        box.append(chip);
      }
    }

    function renderBooks(id, books) {
      const box = el(id);
      box.replaceChildren();
      if (!books.length) { box.append(node('p', 'mod-empty', 'No books yet.')); return; }
      for (const book of books) {
        const row = node('div', 'mod-list-item');
        row.append(node('span', null, book.title));
        row.append(node('span', 'book-rating',
          book.avg_rating == null ? '' : '★ ' + Number(book.avg_rating).toFixed(1)));
        box.append(row);
      }
    }

    function renderReviews(id, reviews, emptyText) {
      const box = el(id);
      box.replaceChildren();
      if (!reviews.length) { box.append(node('p', 'mod-empty', emptyText)); return; }
      for (const review of reviews) {
        const item = node('div', 'mod-review');
        const head = node('div', 'mod-review-head');
        head.append(node('strong', null, review.reviewer));
        head.append(node('span', null, 'on ' + review.title));
        head.append(node('span', 'book-rating', stars(review.rating)));
        if (review.blocked) {
          head.append(node('span', 'mod-tag bad', review.taboo_word_count + ' taboo words'));
        } else if (review.taboo_word_count > 0) {
          head.append(node('span', 'mod-tag warn', review.taboo_word_count + ' masked'));
        }
        if (review.is_verified_purchase) head.append(node('span', 'mod-tag ok', 'Verified purchase'));
        item.append(head);
        item.append(node('div', 'mod-review-text',
          review.blocked ? 'Blocked. The text was not saved.' : review.comment));
        box.append(item);
      }
    }

    async function load() {
      const result = await callModeration('overview');
      errorBox.textContent = result.ok ? '' : (result.error || 'Could not load moderation.');
      if (!result.ok) return;
      renderWords(result.words);
      renderBooks('mod-to-order', result.to_order);
      renderBooks('mod-no-order', result.no_order);
      renderReviews('mod-blocked', result.blocked, 'No blocked reviews.');
      renderReviews('mod-recent', result.recent, 'No reviews yet.');
    }

    async function openModeration() {
      show('screen-moderation');
      document.body.dataset.view = 'home';
      window.scrollTo(0, 0);
      setWordStatus('', false);
      await load();
    }

    wordForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const word = wordInput.value.trim();
      if (!word) { setWordStatus('Type a word first.', true); wordInput.focus(); return; }
      const result = await callModeration('add_taboo_word', word);
      if (!result.ok) { setWordStatus(result.error, true); return; }
      wordInput.value = '';
      setWordStatus('Added “' + word + '”.', false);
      load();
    });
    el('mod-back').addEventListener('click', () => enterHome());

    // Shell hook: a Moderation link after the Super-User's Accounts link.
    const accountsNav = el('nav-su-accounts');
    if (accountsNav) {
      const nav = node('button', 'nav-link mod-nav-link hidden', 'Moderation');
      nav.id = 'mod-nav';
      nav.type = 'button';
      nav.addEventListener('click', openModeration);
      accountsNav.after(nav);
      const sync = () => nav.classList.toggle('hidden', accountsNav.classList.contains('hidden'));
      sync();
      new MutationObserver(sync).observe(accountsNav, { attributes: true, attributeFilter: ['class'] });
    }
  })();
</script>
"""
