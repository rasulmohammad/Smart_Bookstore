"""Catalog screen for the BookHub desktop shell."""

CATALOG_HTML = r"""
<template id="catalog-screen-template">
  <style>
    #screen-catalog .catalog-top {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
      margin-bottom: 20px;
    }
    .catalog-heading { font-size: 30px; line-height: 1.2; }
    .catalog-form {
      display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px;
      padding: 20px; background: var(--card); border: 1px solid var(--line);
      border-radius: var(--radius-md); box-shadow: var(--shadow-sm);
    }
    .catalog-form label {
      display: grid; gap: 6px; align-content: start;
      color: var(--ink-700); font-size: 13px; font-weight: 600;
    }
    .catalog-query, .catalog-image, .catalog-actions { grid-column: 1 / -1; }
    .catalog-image { min-width: 0; margin: 0; border: 0; padding: 0; }
    .catalog-image legend {
      padding: 0; color: var(--ink-700); font-size: 13px; font-weight: 600;
    }
    .catalog-image-help, #catalog-image-name { color: var(--ink-600); font-size: 13px; }
    #catalog-image-name { min-width: 0; overflow-wrap: anywhere; }
    .catalog-image-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
    .catalog-image-controls label { display: inline-flex; align-items: center; font-size: 14px; }
    #catalog-image {
      position: absolute; width: 1px; height: 1px; padding: 0; clip-path: inset(50%);
    }
    #catalog-image:focus-visible + label { outline: 2px solid var(--brand-500); outline-offset: 2px; }
    .catalog-form select {
      width: 100%; min-height: 47px; padding: 10px 12px; font: inherit; font-size: 15px;
      font-weight: 400; background: var(--card); color: var(--ink-900);
      border: 1px solid var(--line); border-radius: var(--radius-sm);
    }
    .catalog-actions { display: flex; justify-content: flex-end; gap: 10px; }
    .catalog-actions .btn-primary { width: auto; min-width: 100px; }
    #screen-catalog .section-head { margin-top: 26px; }
    #catalog-status { color: var(--ink-600); font-size: 14px; }
    #catalog-error { color: var(--bad); margin-top: 8px; }
    #catalog-error:empty { display: none; }
    #catalog-results {
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 230px), 1fr)); margin-top: 10px;
    }
    #catalog-results .book-card { border-left: 4px solid var(--brand-600); }
    #catalog-results .book-cover-img { height: 260px; }
    #catalog-results .book-title { overflow-wrap: anywhere; }
    #catalog-results .book-foot { flex-wrap: wrap; gap: 10px; }
    #catalog-details {
      width: min(560px, calc(100% - 32px));
      max-height: 85vh;
      overflow-y: auto;
      padding: 24px;
      color: var(--ink-900);
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      box-shadow: var(--shadow-md);
    }
    #catalog-details::backdrop { background: rgba(15, 23, 42, .52); }
    #catalog-details dl {
      display: grid; grid-template-columns: auto 1fr; gap: 9px 18px; margin: 18px 0 24px;
    }
    #catalog-details dt { color: var(--ink-600); }
    #catalog-details dd { margin: 0; font-weight: 600; overflow-wrap: anywhere; }
    #catalog-details > form {
      display: flex;
      justify-content: flex-end;
    }
    
    /* Review section */
    #catalog-review-section {
      margin-top: 24px;
      padding-top: 20px;
      border-top: 1px solid var(--line);
    }
    
    #catalog-review-section h3 {
      margin-top: 0;
      margin-bottom: 14px;
    }
    
    .catalog-review-form {
      display: grid;
      gap: 10px;
    }
    
    .catalog-review-form label {
      display: grid;
      gap: 6px;
      font-size: 13px;
      font-weight: 600;
    }
    
    .catalog-review-form input,
    .catalog-review-form select,
    .catalog-review-form textarea {
      width: 100%;
      box-sizing: border-box;
      padding: 10px;
      border: 1px solid var(--line);
      border-radius: var(--radius-sm);
      background: var(--card);
      color: var(--ink-900);
      font: inherit;
      font-size: 14px;
    }
    
    .catalog-review-form textarea {
      min-height: 90px;
      resize: vertical;
    }
    
    .catalog-review-form button {
      justify-self: start;
    }
    
    #catalog-review-status {
      min-height: 20px;
      margin: 8px 0;
      color: var(--ink-600);
      font-size: 13px;
    }
    
    #catalog-detail-reviews {
      margin-top: 12px;
    }
    
    #catalog-detail-reviews .review {
      padding: 14px 0;
      border-bottom: 1px solid var(--line);
    }
    
    #catalog-detail-reviews .review p {
      margin-bottom: 0;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }
    
    #catalog-detail-reviews .empty {
      color: var(--ink-600);
      font-size: 14px;
    }
    #catalog-detail-cover {
      height: 220px; object-fit: contain; object-position: center; margin-bottom: 16px;
    }
    #catalog-details h2 { overflow-wrap: anywhere; }
    #catalog-guest { display: block; margin: 10px auto 0; }
    #home-nav .catalog-nav-link { border: 0; background: transparent; font-family: inherit; }
    #home-nav .catalog-nav-link:hover { background: var(--bg); }
    body:has(#screen-catalog[data-guest]:not(.hidden)) #home-nav { display: none; }
    body:has(#screen-catalog:not(.hidden)) #catalog-nav-browse,
    body:has(#screen-dashboard:not(.hidden)) #catalog-nav-home {
      background: var(--bg); color: var(--brand-700);
    }
    @media (max-width: 560px) {
      .catalog-form { grid-template-columns: 1fr; padding: 16px; }
      #screen-catalog .catalog-top { align-items: flex-start; flex-direction: column-reverse; }
    }
  </style>
  <section id="screen-catalog" class="screen hidden" aria-labelledby="catalog-title">
    <main class="home-inner">
      <div class="catalog-top">
        <h1 id="catalog-title" class="catalog-heading">Browse books</h1>
        <button type="button" id="catalog-back" class="link-btn">Back to Home</button>
      </div>
      <form id="catalog-form" class="catalog-form" role="search" aria-label="Search the catalog">
        <label class="catalog-query">
          Keywords
          <input id="catalog-query" name="query" type="search"
                 placeholder="Title, author, or subject" autocomplete="off">
        </label>
        <label>
          Category
          <select id="catalog-category" name="category">
            <option value="">All categories</option>
          </select>
        </label>
        <label>
          Author
          <input id="catalog-author" name="author" type="text" autocomplete="off">
        </label>
        <label>
          Publication year
          <input id="catalog-year" name="year" type="number" step="1" inputmode="numeric">
        </label>
        <fieldset class="catalog-image">
          <legend>Image (optional)</legend>
          <p id="catalog-image-help" class="catalog-image-help">
            Choose a book cover or illustration up to 10 MB.
          </p>
          <div class="catalog-image-controls">
            <input id="catalog-image" type="file" accept="image/*"
                   aria-describedby="catalog-image-help">
            <label for="catalog-image" class="btn btn-ghost">Choose image</label>
            <span id="catalog-image-name" role="status">No image selected</span>
            <button type="button" id="catalog-remove-image" class="link-btn hidden">
              Remove image
            </button>
          </div>
        </fieldset>
        <div class="catalog-actions">
          <button type="button" id="catalog-clear" class="btn btn-ghost">Clear filters</button>
          <button type="submit" class="btn btn-primary">Search</button>
        </div>
      </form>
      <div class="section-head">
        <h2 class="section-title">Results</h2>
        <p id="catalog-status" role="status"></p>
      </div>
      <p id="catalog-error" role="alert"></p>
      <div id="catalog-results" class="recs-grid"></div>
    </main>
    <dialog id="catalog-details" aria-labelledby="catalog-detail-title">
    
      <!-- Book information -->
      <img id="catalog-detail-cover" class="book-cover-img" alt="" hidden>
    
      <h2 id="catalog-detail-title"></h2>
      <p id="catalog-detail-author" class="book-author"></p>
    
      <dl>
        <dt>Category</dt><dd id="catalog-detail-category"></dd>
        <dt>Publication year</dt><dd id="catalog-detail-year"></dd>
        <dt>Price</dt><dd id="catalog-detail-price"></dd>
        <dt>Availability</dt><dd id="catalog-detail-stock"></dd>
        <dt>Rating</dt><dd id="catalog-detail-rating" class="book-rating"></dd>
      </dl>
    
      <!-- Write a Review -->
      <section id="catalog-review-section">
    
        <h3>Write a Review</h3>
    
        <div class="catalog-review-form">
    
          <label>
            Rating
            <select id="catalog-review-rating">
              <option value="5">5 Stars</option>
              <option value="4">4 Stars</option>
              <option value="3">3 Stars</option>
              <option value="2">2 Stars</option>
              <option value="1">1 Star</option>
            </select>
          </label>
    
          <label>
            Comment
            <textarea
              id="catalog-review-comment"
              placeholder="Write your review here..."
            ></textarea>
          </label>
    
          <button
            type="button"
            class="btn btn-primary"
            id="catalog-submit-review"
          >
            Submit Review
          </button>
    
        </div>
    
        <p id="catalog-review-status" role="status"></p>
    
        <!-- Existing Reviews -->
        <h3>Existing Reviews</h3>
    
        <div id="catalog-detail-reviews">
          <p class="empty">Loading reviews...</p>
        </div>
    
      </section>
    
      <form method="dialog">
        <button class="btn btn-primary">Close details</button>
      </form>
    
    </dialog>
  </section>
</template>
<template id="catalog-card-template">
  <article class="book-card">
    <img class="book-cover-img" alt="" loading="lazy" hidden>
    <div class="book-body">
      <h3 class="book-title"></h3>
      <p class="book-author"></p>
      <div class="book-meta">
        <span class="book-tag"></span>
        <span class="book-year book-author"></span>
        <span class="book-rating"></span>
      </div>
      <div class="book-foot">
        <span class="book-price"></span>
        <button type="button" class="btn btn-soft">View details</button>
      </div>
    </div>
  </article>
</template>
<script>
  (() => {
    const screenTemplate = el('catalog-screen-template').content.cloneNode(true);
    document.head.append(screenTemplate.querySelector('style'));
    el('home-view').append(screenTemplate);
    const screen = el('screen-catalog');
    const form = el('catalog-form');
    const query = el('catalog-query');
    const category = el('catalog-category');
    const author = el('catalog-author');
    const year = el('catalog-year');
    const image = el('catalog-image');
    const imageName = el('catalog-image-name');
    const removeImage = el('catalog-remove-image');
    const status = el('catalog-status');
    const error = el('catalog-error');
    const results = el('catalog-results');
    const back = el('catalog-back');
    const details = el('catalog-details');
    const cardTemplate = el('catalog-card-template');
    let searchRevision = 0;
    let screenRevision = 0;
    let opening = false;
    let detailTrigger = null;

    let reviewRequest = 0;

    // Load reviews for the currently opened book
    async function loadBookReviews(bookId) {
      const container = el('catalog-detail-reviews');
      const request = ++reviewRequest;
    
      container.replaceChildren();
    
      const loading = document.createElement('p');
      loading.className = 'empty';
      loading.textContent = 'Loading reviews...';
      container.append(loading);
    
      try {
        const result = await pywebview.api.moderation.get_reviews(
          Number(bookId)
        );
    
        // Prevent an older request from overwriting newer book reviews
        if (
          request !== reviewRequest ||
          details.dataset.bookId !== String(bookId)
        ) return;
    
        container.replaceChildren();
    
        if (!result?.ok) {
          container.textContent = result?.error || 'Could not load reviews.';
          return;
        }
    
        const reviews = result.reviews || [];
    
        if (reviews.length === 0) {
          const empty = document.createElement('p');
          empty.className = 'empty';
          empty.textContent = 'No reviews yet.';
          container.append(empty);
          return;
        }
    
        for (const review of reviews) {
          const item = document.createElement('div');
          item.className = 'review';
    
          const heading = document.createElement('strong');
          heading.textContent =
            'User ' + review.user_id + ' · ' +
            review.rating + '/5 Stars';
    
          const comment = document.createElement('p');
          comment.textContent = review.comment;
    
          item.append(heading, comment);
          container.append(item);
        }
    
      } catch (err) {
        if (request !== reviewRequest) return;
        container.textContent = 'Could not load reviews.';
      }
    }
    
    // Submit a review for the currently opened book
    async function submitCatalogReview() {
        const details = document.getElementById("catalog-details");
    
        const bookId = Number(details.dataset.bookId);
        const rating = Number(
            document.getElementById("catalog-review-rating").value
        );
        const comment = document.getElementById("catalog-review-comment").value;
    
        try {
            // Get the currently logged-in user
            const session = await pywebview.api.auth.whoami();
    
            if (!session.ok || !session.authenticated) {
                alert("Please sign in before submitting a review.");
                return;
            }
    
            const userId = session.user_id;
    
            // Submit the review
            const result = await pywebview.api.moderation.submit_review(
                userId,
                bookId,
                rating,
                comment
            );
    
            if (!result.ok) {
                alert(result.error);
                return;
            }
    
            alert("Review submitted successfully!");
    
            document.getElementById("catalog-review-comment").value = "";
    
            await loadBookReviews(bookId);
    
        } catch (error) {
            console.error("Failed to submit review:", error);
            alert("Unable to submit review. Please try again.");
        }
    }
    
    function showCover(img, book) {
      img.hidden = !book.cover_url;
      if (book.cover_url) img.src = book.cover_url;
      else img.removeAttribute('src');
    }

    function stars(rating) {
      if (rating === null || rating === undefined) return '';
      const full = Math.round(rating);
      return '\u2605'.repeat(full) + '\u2606'.repeat(5 - full) + ' ' + Number(rating).toFixed(1);
    }

    async function openBook(bookId, button) {
      const origin = button.closest('.screen');
      if (opening || details.open || !origin || origin.classList.contains('hidden')) return;
      const revision = screenRevision;
      const notice = origin === screen ? error : el('home-catalog-error');
      opening = true;
      form.inert = true;
      button.disabled = true;
      notice.textContent = '';
      const result = await callCatalog('open_book', bookId);
      opening = false;
      form.inert = false;
      button.disabled = false;
      if (revision !== screenRevision || origin.classList.contains('hidden') || !button.isConnected) return;
      if (!result?.ok || !result.book) {
        notice.textContent = result?.error || 'Could not open this book. Please try again.';
        return;
      }
      const book = result.book;
      el('catalog-detail-title').textContent = book.title;
      el('catalog-detail-author').textContent = book.author;
      el('catalog-detail-category').textContent = book.category;
      el('catalog-detail-year').textContent = book.year;
      el('catalog-detail-price').textContent = formatMoney(book.price_cents);
      el('catalog-detail-stock').textContent = book.stock > 0
        ? book.stock + ' in stock' : 'Out of stock';
      showCover(el('catalog-detail-cover'), book);
      el('catalog-detail-rating').textContent = stars(book.avg_rating) || 'No ratings yet';
      detailTrigger = button;
    details.dataset.bookId = String(book.book_id);
    
    // Reset review form status
    el('catalog-review-status').textContent = '';
    el('catalog-review-comment').value = '';
    
    // Open book details
    details.showModal();
    
    // Automatically load reviews for this book
    loadBookReviews(book.book_id);
    }

    function bookCard(book) {
      const card = cardTemplate.content.cloneNode(true);
      showCover(card.querySelector('.book-cover-img'), book);
      card.querySelector('.book-rating').textContent = stars(book.avg_rating);
      card.querySelector('.book-title').textContent = book.title;
      card.querySelector('.book-author').textContent = book.author;
      card.querySelector('.book-tag').textContent = book.category;
      card.querySelector('.book-year').textContent = book.year;
      card.querySelector('.book-price').textContent = formatMoney(book.price_cents);
      const button = card.querySelector('button');
      button.setAttribute('aria-label', 'View details for ' + book.title);
      button.addEventListener('click', () => openBook(book.book_id, button));
      return card;
    }

    function updateImageSelection() {
      const file = image.files[0];
      imageName.textContent = file ? file.name : 'No image selected';
      removeImage.classList.toggle('hidden', !file);
    }

    function resetForm() {
      form.reset();
      updateImageSelection();
    }

    function readSearchImage(file) {
      return new Promise((resolve, reject) => {
        if (file.size > 10 * 1024 * 1024) {
          reject(new Error('Choose an image no larger than 10 MB.'));
          return;
        }
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error('Could not read the selected image.'));
        reader.readAsDataURL(file);
      });
    }

    function isCurrentSearch(revision) {
      return revision === searchRevision && !screen.classList.contains('hidden');
    }

    async function search() {
      if (opening || details.open) return;
      const revision = ++searchRevision;
      const keyword = query.value.trim();
      const selectedCategory = category.value || null;
      const selectedAuthor = author.value.trim() || null;
      const selectedYear = year.value === '' ? null : year.valueAsNumber;
      const file = image.files[0];
      status.textContent = file ? 'Matching image…' : 'Searching…';
      error.textContent = '';
      results.replaceChildren();
      results.setAttribute('aria-busy', 'true');
      let result;
      try {
        const args = [keyword, selectedCategory, selectedAuthor, selectedYear];
        if (file) {
          const imageData = await readSearchImage(file);
          if (!isCurrentSearch(revision)) return;
          args.push(imageData);
        }
        result = await callCatalog('search', ...args);
      } catch (readError) {
        result = {ok: false, error: readError.message};
      }
      if (!isCurrentSearch(revision)) return;
      results.removeAttribute('aria-busy');
      if (!result?.ok || !Array.isArray(result.books)) {
        status.textContent = '';
        error.textContent = result?.error || 'Could not load the catalog. Please try again.';
        return;
      }
      if (!result.books.length) {
        status.textContent = '0 books';
        const empty = document.createElement('p');
        empty.className = 'empty-state';
        if (file) {
          empty.textContent = 'No books match. Try a different image or adjust the filters.';
        } else if (keyword || selectedCategory || selectedAuthor || selectedYear !== null) {
          empty.textContent = 'No books match. Try different keywords or filters.';
        } else {
          empty.textContent = 'There are no books in the catalog yet.';
        }
        results.append(empty);
        return;
      }
      status.textContent = result.books.length + (result.books.length === 1 ? ' book' : ' books');
      for (const book of result.books) results.append(bookCard(book));
    }

    async function openCatalog(guest, initialCategory = '') {
      if (opening || details.open) return;
      const revision = ++screenRevision;
      resetForm();
      const selectedCategory = initialCategory.trim();
      category.options.length = 1;
      if (selectedCategory) category.add(new Option(selectedCategory, selectedCategory, false, true));
      screen.toggleAttribute('data-guest', guest);
      back.textContent = guest ? 'Back to sign in' : 'Back to Home';
      show('screen-catalog');
      document.body.dataset.view = 'home';
      window.scrollTo(0, 0);
      query.focus();
      search();
      const response = await callCatalog('categories');
      if (revision !== screenRevision || screen.classList.contains('hidden')) return;
      if (!response?.ok || !Array.isArray(response.categories)) return;
      const seen = new Set([selectedCategory.toLowerCase()]);
      for (const name of response.categories) {
        const value = name.trim();
        const key = value.toLowerCase();
        if (!value || seen.has(key)) continue;
        seen.add(key);
        category.add(new Option(value, value));
      }
    }

    function goHome() {
      screenRevision++;
      searchRevision++;
      enterHome();
    }

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      search();
    });
    image.addEventListener('change', updateImageSelection);
    removeImage.addEventListener('click', () => {
      image.value = '';
      updateImageSelection();
      image.focus();
      search();
    });
    el('catalog-clear').addEventListener('click', () => {
      resetForm();
      search();
    });
    details.addEventListener('close', () => {
      detailTrigger?.focus();
      detailTrigger = null;
    });
    el('catalog-submit-review').addEventListener(
      'click',
      submitCatalogReview
    );
    back.addEventListener('click', () => {
      if (screen.hasAttribute('data-guest')) {
        screenRevision++;
        searchRevision++;
        show('screen-login');
        el('catalog-guest').focus();
      } else {
        goHome();
      }
    });

    function makeButton(id, label, className, action) {
      const button = document.createElement('button');
      button.id = id;
      button.type = 'button';
      button.className = className;
      button.textContent = label;
      button.addEventListener('click', action);
      return button;
    }

    for (const [id, action] of [
      ['catalog-nav-home', goHome],
      ['catalog-nav-browse', () => openCatalog(false)],
    ]) {
      const link = el(id);
      link.replaceWith(makeButton(id, link.textContent.trim(), 'nav-link catalog-nav-link', action));
    }
    el('recs').addEventListener('click', (event) => {
      const button = event.target.closest('button[data-catalog-book-id]');
      if (button) openBook(Number(button.dataset.catalogBookId), button);
    });
    const homeCategories = el('categories');
    homeCategories.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-catalog-category]');
      if (button) openCatalog(false, button.dataset.catalogCategory);
    });
    homeCategories.before(makeButton('catalog-home-browse', 'Browse books', 'link-btn',
      () => openCatalog(false)));
    el('screen-login').append(makeButton('catalog-guest', 'Browse as a visitor', 'link-btn',
      () => openCatalog(true)));
  })();
</script>
"""
