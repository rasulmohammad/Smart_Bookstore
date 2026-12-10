"""Reviews inside the catalog's book details dialog (UC-09, UC-10).

Mount after the catalog and balance HTML (see `__main__.py`). Everyone, visitors included,
sees the book's published reviews. Only members and VIPs see the form to write one. The
reviewer is taken from the session by the backend.
"""

REVIEW_FORM_HTML = r"""
<template id="review-form-template">
  <style>
    /* The dialog styles every form as a flex row, so match its specificity. */
    #catalog-details #review-form {
      display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; margin: 0 0 18px;
    }
    #catalog-details #review-form.hidden { display: none; }
    #review-form label {
      display: grid; gap: 6px; color: var(--ink-700); font-size: 13px; font-weight: 600;
    }
    #review-form select, #review-form textarea {
      width: 100%; padding: 10px 12px; font: inherit; font-size: 15px; font-weight: 400;
      color: var(--ink-900); background: var(--card);
      border: 1px solid var(--line); border-radius: var(--radius-sm);
    }
    #review-form textarea { resize: vertical; }
    #catalog-details #review-form .btn { width: auto; justify-self: end; }
    #review-status { font-size: 14px; color: var(--ok); font-weight: 600; }
    #review-status.error { color: var(--bad); }
    #review-status:empty { display: none; }
    #review-section { margin: 4px 0 18px; }
    #review-section h3 { font-size: 15px; margin-bottom: 8px; }
    #review-list { display: flex; flex-direction: column; gap: 10px; max-height: 240px; overflow-y: auto; }
    .review-item { padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
    .review-head {
      display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px;
      color: var(--ink-500);
    }
    .review-head strong { color: var(--ink-900); }
    .review-text { margin-top: 4px; font-size: 14px; overflow-wrap: anywhere; }
    .review-tag {
      padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700;
      background: #ecfdf5; color: var(--ok);
    }
    .review-empty { font-size: 13.5px; color: var(--ink-500); }
  </style>
  <section id="review-section" aria-labelledby="review-heading">
    <h3 id="review-heading">Reviews</h3>
    <div id="review-list"></div>
  </section>
  <form id="review-form" class="hidden" novalidate>
    <label>
      Your rating
      <select id="review-rating">
        <option value="5">5 stars</option>
        <option value="4">4 stars</option>
        <option value="3">3 stars</option>
        <option value="2">2 stars</option>
        <option value="1">1 star</option>
      </select>
    </label>
    <label>
      Your review
      <textarea id="review-text" rows="3" maxlength="1000"></textarea>
    </label>
    <p id="review-status" role="status"></p>
    <button type="submit" class="btn btn-soft">Post review</button>
  </form>
</template>
<script>
  (() => {
    const details = el('catalog-details');
    if (!details) return;
    const template = el('review-form-template').content.cloneNode(true);
    document.head.append(template.querySelector('style'));
    const closeForm = details.querySelector('form[method="dialog"]');
    closeForm.before(template.querySelector('#review-section'));
    closeForm.before(template.querySelector('form'));

    const form = el('review-form');
    const text = el('review-text');
    const status = el('review-status');
    const list = el('review-list');
    const heading = el('review-heading');
    const submit = form.querySelector('button');
    let who = null;
    let signOutAfterClose = false;

    function setStatus(message, isError) {
      status.textContent = message;
      status.className = isError ? 'error' : '';
    }
    function node(tag, className, value) {
      const n = document.createElement(tag);
      if (className) n.className = className;
      if (value != null) n.textContent = value;
      return n;
    }
    function stars(rating) {
      const full = Math.max(0, Math.min(5, Math.round(rating)));
      return '★'.repeat(full) + '☆'.repeat(5 - full);
    }
    function showRating(avg) {
      const box = el('catalog-detail-rating');
      if (box) box.textContent = avg == null ? 'No ratings yet' : stars(avg) + ' ' + Number(avg).toFixed(1);
    }

    async function loadReviews(bookId) {
      const api = window.pywebview && window.pywebview.api && window.pywebview.api.moderation;
      let result = { ok: false };
      try { if (api) result = await api.get_reviews(Number(bookId)); } catch (e) { /* shown below */ }
      if (details.dataset.bookId !== bookId) return;
      list.replaceChildren();
      if (!result.ok) {
        heading.textContent = 'Reviews';
        list.append(node('p', 'review-empty', 'Reviews could not be loaded.'));
        return;
      }
      heading.textContent = 'Reviews (' + result.reviews.length + ')';
      showRating(result.avg_rating);
      if (!result.reviews.length) {
        list.append(node('p', 'review-empty', 'No reviews yet.'));
        return;
      }
      for (const review of result.reviews) {
        const item = node('div', 'review-item');
        const head = node('div', 'review-head');
        head.append(node('strong', null, review.reviewer));
        head.append(node('span', 'book-rating', stars(review.rating)));
        if (review.is_verified_purchase) head.append(node('span', 'review-tag', 'Verified purchase'));
        if (review.created_at) head.append(node('span', null, new Date(review.created_at).toLocaleDateString()));
        item.append(head);
        item.append(node('div', 'review-text', review.comment));
        list.append(item);
      }
    }

    async function onDetailsOpen() {
      form.reset();
      form.classList.add('hidden');
      setStatus('', false);
      const bookId = details.dataset.bookId;
      loadReviews(bookId);
      const session = await callAuth('whoami');
      if (!details.open || details.dataset.bookId !== bookId) return;
      if (!(session?.ok && session.authenticated && ['RC', 'VC'].includes(session.role))) return;
      who = session;
      form.classList.remove('hidden');
    }

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!who || submit.disabled) return;
      if (!text.value.trim()) {
        setStatus('Write a few words before you post.', true);
        text.focus();
        return;
      }
      const bookId = details.dataset.bookId;
      submit.disabled = true;
      let result;
      try {
        result = await window.pywebview.api.moderation.submit_review(
          who.user_id, Number(bookId), Number(el('review-rating').value), text.value.trim());
      } catch (e) {
        result = {ok: false, error: 'The review could not be posted. Please try again.'};
      }
      submit.disabled = false;
      // A blocked review adds a warning, which can suspend the account.
      const session = await callAuth('whoami');
      signOutAfterClose = Boolean(session?.ok && !session.authenticated);
      document.dispatchEvent(new Event('bookhub:activity'));
      if (details.dataset.bookId !== bookId) return;
      if (result?.ok) {
        text.value = '';
        setStatus(result.masked
          ? 'Review posted. Some words were masked.' : 'Review posted.', false);
        loadReviews(bookId);
      } else {
        setStatus((result?.error || 'The review could not be posted.')
          + (signOutAfterClose ? ' You will be signed out when you close this window.' : ''), true);
      }
    });

    new MutationObserver(() => { if (details.open) onDetailsOpen(); })
      .observe(details, {attributes: true, attributeFilter: ['open']});
    details.addEventListener('close', () => {
      if (signOutAfterClose) {
        signOutAfterClose = false;
        enterHome();
      }
    });
  })();
</script>
"""
