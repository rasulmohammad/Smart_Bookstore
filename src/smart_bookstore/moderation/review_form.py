"""Review form inside the catalog's book details dialog (UC-09).

Mount after the catalog and balance HTML (see `__main__.py`). Only members and VIPs see it.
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
  </style>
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
    details.querySelector('form[method="dialog"]').before(template.querySelector('form'));

    const form = el('review-form');
    const text = el('review-text');
    const status = el('review-status');
    const submit = form.querySelector('button');
    let who = null;
    let signOutAfterClose = false;

    function setStatus(message, isError) {
      status.textContent = message;
      status.className = isError ? 'error' : '';
    }

    async function onDetailsOpen() {
      form.reset();
      form.classList.add('hidden');
      setStatus('', false);
      const session = await callAuth('whoami');
      if (!details.open) return;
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
        setStatus('Review posted.', false);
      } else {
        setStatus(result?.error || 'The review could not be posted.', true);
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
