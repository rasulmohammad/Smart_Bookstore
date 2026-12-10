# E2E Demo Readiness Checklist

Written 2026-12-09 against `main` at `88a108f`, plus open PRs #37 and #40 and issue #39.
Purpose: after the team pushes (7pm), an agent works through this list and closes every gap
so the app can be demoed end to end from one window (`uv run python -m smart_bookstore`).

How to use this file:
- Work top to bottom. Section 0 must be done first; later sections depend on it.
- Each item has a **Done when** check. Do not tick an item until that check passes.
- Before you fix an item, check whether a teammate's 7pm push already fixed it.
- Items marked **[DECISION]** need a human answer. Do not guess; list them in your final report.
- Items marked **[OWNER]** are in another member's folder (root `AGENTS.md` Section 2). The
  project lead plans to finish solo, but say in the PR which folders you changed.
- Run `uv run ruff check .` and `uv run pytest` after each section.

Baseline at time of writing: 273 tests pass, ruff clean on `main`.

---

## 0. Pre-flight: get all code onto `main`

- [ ] **0.1 Uncommitted changes on `main`.** 16 files were modified but not committed at
  `88a108f` (mostly ruff formatting in `moderation/` and `transactions/`, plus real edits in
  `docs/design/section1/gen_class_diagrams.py` and `auth/biometric_auth.py`). Find out whose
  work this is before you touch it. Do not discard it.
  **Done when:** `git status` on `main` is clean and the changes are on a branch or merged.
- [ ] **0.2 Merge PR #37** (`home-catalog-actions`: Home "View Details" and category chips).
  **Done when:** merged, CI green.
- [x] **0.3 Fix and merge PR #40** (`transactions`: Balance screen, deposit, history, purchase
  button). CI fails 2 tests in `tests/transactions/test_transactions.py`:
  - `test_view_shell_has_the_two_elements_the_balance_screen_replaces` wants
    `id="balance-nav"` and `id="home-deposit"` in `auth/view.py`. Today the Balance nav item
    is a `<span>` with no id (`auth/view.py:347`) and the Home Deposit button has no id
    (`auth/view.py:535`). Add the ids in `auth/view.py`.
  - `test_view_catalog_dialog_exposes_the_book_id_for_purchases` wants the catalog details
    dialog to set `details.dataset.bookId` in `catalog/view.py`. PR #37 does not add it.
    Add it in `openBook()` in `catalog/view.py` **[OWNER: Thierno]**.
  **Done when:** PR #40 CI green and merged.
- [ ] **0.4 Merge every other PR the team opens by 7pm.** `gh pr list --state open`.
  **Done when:** no open feature PRs, or each remaining one has a stated reason.
- [ ] **0.5 Remove stale worktrees** that point at merged branches (`git worktree list`;
  at time of writing: `wt-reinstated-by`, a detached `mod-wt`).
  **Done when:** `git worktree list` shows only the main checkout plus active work.

---

## 1. Demo data (nothing works without it)

`data/` is gitignored, so seed data must come from a committed script. Today `data/` holds
only one user (`test1`, RC, $0) and empty `reviews`, `taboo_words`, `order_list`. There is
**no `books.json`**, so Home picks, Browse, purchase, reviews and inventory all show nothing.

- [x] **1.1 Write a seed script**, for example `scripts/seed_demo_data.py` or
  `python -m smart_bookstore.seed`. It writes through `JsonStore` only (root `AGENTS.md`
  Section 8). It must not overwrite `users.json`, `face_index.json`, `voice_index.json`,
  `biometric_profiles.json` or the sample folders, because those hold real enrollments.
  Give it a `--reset` flag that clears only the non-biometric files.
  **Done when:** running it twice gives the same files, and enrolled users still log in.
- [x] **1.2 `books.json`: about 300 real books.** Every record has the `Book` fields from
  `catalog/search_service.py:9`: `book_id` (int), `title`, `author`, `category`, `year`
  (int), `price_cents` (int), `stock` (int), `cover_path` (relative to `data/`, or null),
  `avg_rating` (null at start), `is_active` (true).
  Cover the demo cases:
  - at least 5 categories, with 3+ books each (category chips, filters);
  - at least one author with 2+ books (author filter);
  - a spread of years (year filter);
  - one book with `stock: 0` (out-of-stock path in UC-07);
  - one book priced above a typical demo balance (overdraft path, UC-07 / UC-02);
  - enough books priced so that 4 purchases, or one total above $200, is easy (VIP, UC-04).
  **Done when:** Browse shows all books, every filter returns a non-empty result.
- [x] **1.3 Cover images** in `data/covers/` for every book, matching `cover_path`. Use
  images you are allowed to use (public domain or self-made). Do not commit them if they are
  large; document where to get them, or generate simple placeholder covers in the seed script.
  **Done when:** every card in Home and Browse shows a cover, none broken.
- [ ] **1.4 OpenCLIP checkpoint** at `data/models/open_clip_model.safetensors` (README,
  "Set up local image search"), and `uv sync --extra image`. Not present today.
  **Done when:** uploading one of the cover images in Browse ranks that book first.
- [ ] **1.5 (Optional) `image_index.json`** with 2 or 3 internal figures, to show the
  "internal figures" half of UC-06.
- [x] **1.6 History so Home and Finance are not empty:** seed `orders.json`, `ledger.json`,
  and `browse_log.json` rows for the demo users (see 1.8). Use the exact field names
  `OrderHistory`, `Ledger` and `BrowseTracker` read; money in cents.
  **Done when:** Home "Top Picks" differs between a visitor and a customer with history,
  and the SU finance summary shows non-zero revenue.
- [x] **1.7 `taboo_words.json`:** seed 5 to 10 words in the `{"word_id", "word"}` shape
  (`moderation/taboo_word_manager.py`). Include one word with a symbol (for example `a$$`)
  only after item 5.5 is fixed.
- [ ] **1.8 Demo accounts.** Biometrics need real faces and voices, so the presenters enroll
  themselves through Register. Then:
  - one account made SU: `uv run python -m smart_bookstore.auth.admin <name> --make-su`;
  - one RC with a positive balance (for purchase and review);
  - one RC close to the VIP threshold (3 purchases, so the 4th promotes);
  - one account that is Suspended with balance <= $0 (for UC-08 and UC-03).
  The seed script may set balance, role, orders and status for named users after enrollment.
  **Done when:** each account signs in and lands on the right screen.
- [ ] **1.9 RAG documents** for the assistant in a folder such as `data/docs/` (store
  policies, VIP rules, shipping, FAQ, plus a few per-book notes). Mark each with an access
  level that `AccessPolicy` understands (`public`, `customer`, `vip`, `admin`).
  **Done when:** the folder exists and item 6 indexes it.

---

## 2. App shell and navigation (`auth/view.py`, S1)

The navbar today: Home (works), Browse (catalog JS enables it), **Assistant (disabled
`<span>`, `auth/view.py:346`)**, **Balance (disabled `<span>`, `auth/view.py:347`)**,
Accounts (SU only). Home's Deposit button is disabled (`auth/view.py:535`).

- [x] **2.1 Balance nav and Home Deposit** wired. Covered by PR #40 once item 0.3 adds the
  ids. **Done when:** clicking Balance opens the balance screen; Home Deposit opens it too.
- [ ] **2.2 Assistant nav** wired to the assistant screen from item 6.4. Give the `<span>`
  an id (for example `assistant-nav`) so S5's view can replace it, the same way #40 does.
  Visitors must reach it too (UC-12 allows VS).
  **Done when:** Assistant opens the chat screen for VS, RC, VC and SU.
- [ ] **2.3 SU-only nav entries:** Accounts (exists), Taboo words (item 5.1), Inventory
  (item 7.3), Finance (from #40, if it is not inside Balance). Hide them for non-SU.
  **Done when:** an RC sees none of them; an SU sees all of them.
- [ ] **2.4 `show()` treats every signed-in screen as the home view.** `show()` sets
  `body.dataset.view = 'home'` only for `screen-dashboard` and `screen-su-accounts`. Check
  that the Balance, Assistant, Reviews, Taboo and Inventory screens still show the navbar
  (some subsystems work around this with `body:has(...)` CSS).
  **Done when:** every signed-in screen shows the navbar, and the active nav item is highlighted.
- [ ] **2.5 Mid-session suspension.** An overdraft purchase or a 3rd warning suspends the
  user. `whoami` then drops the session (`auth/controller.py:494`). Make sure the screen that
  caused it calls `whoami` afterwards and sends the user to login with a clear message, or
  straight to the deposit-only screen.
  **Done when:** after an overdraft purchase the user cannot keep browsing or buying.
- [ ] **2.6 Role badge after VIP promotion.** `whoami` returns `session.role`, which is set
  at login, so after promotion the badge still says Member until the next login. Either
  re-read the role from `users.json` in `whoami`, or tell the user to sign in again.
  **Done when:** the 4th purchase shows "VIP Customer" in the navbar, or the demo script
  includes a sign-out and sign-in at that step.
- [ ] **2.7 Event A notification (root `AGENTS.md` Section 4).** When a deposit lifts a
  suspended user above $0, the SU must see a notification. Nothing implements this today
  (no "notif" anywhere in `src/`). Smallest fix: a count badge on the SU's Accounts nav for
  suspended accounts with balance > $0 (`list_suspended` already sorts these first), plus a
  banner on the SU Home. **[DECISION]** if the team wants a stored notification record instead.
  **Done when:** after a suspended user deposits, the SU sees the badge without searching.
- [ ] **2.8 Home balance refreshes** after a deposit or purchase on another screen.
  **Done when:** going back to Home shows the new balance.

---

## 3. Catalog (S2, Thierno)

- [ ] **3.1 Home "View Details"** is disabled today (`auth/view.py:1262`). Fixed by PR #37.
- [ ] **3.2 Category chips** open Browse with that category. Fixed by PR #37.
- [ ] **3.3 Book details dialog shows reviews and the average rating**, and gives RC/VC a
  "Write a review" action (item 5.2) and the Purchase button (PR #40).
  **Done when:** opening any book shows its reviews and, for a customer, both actions.
- [ ] **3.4 Removed books stay hidden.** After an SU removes a book (item 7), it is gone from
  Home, Browse and image search. `SearchService.browse` already filters `is_active`; check
  top picks and image results too.
- [ ] **3.5 Visitor flow.** "Browse as a visitor" on the login screen works, with no
  purchase or review buttons. **Done when:** a visitor can search but not buy or review.

---

## 4. Transactions (S3, Dair): mostly in PR #40

- [x] **4.1 PR #40 merged** (item 0.3).
- [ ] **4.2 Take the user from the session, not the page.** `TransactionController.purchase`,
  `deposit`, `get_balance`, `get_history` and `finance_summary` take `user_id` from
  JavaScript, so the page can act as any user, and a page can claim SU for the finance
  summary. Pass a `current_user_id` callable from `AppApi`, the way `CatalogController`
  does (`app_api.py`). **[OWNER: Dair]**
  **Done when:** a test calls `purchase` with another user's id and it is refused or ignored.
- [ ] **4.3 UC-07 paths all reachable in the GUI:** normal buy, VIP 10% discount, out of
  stock, overdraft ($1 fine, negative balance, suspended). Each shows a clear message.
- [ ] **4.4 VIP promotion after purchase** (UC-04). `TierPolicy.check_upgrade` runs after
  each purchase; confirm the 4th purchase or > $200 total promotes, and a `demoted` user is
  not promoted.
- [ ] **4.5 SU finance summary** visible to SU only, with revenue and fines in dollars.
- [ ] **4.6 Deposit validation** in the GUI: empty, zero, negative, non-numeric and
  "12.345" all give a clear error; "12.50" deposits 1250 cents.
- [ ] **4.7 Suspended deposit (UC-08)** still works after #40 changes `AppApi` (auth gets
  its own `TransactionController().deposit`).

---

## 5. Moderation and reviews (S4, Bryant): see issue #39

None of the moderation UI is in the app today. `view_review.py` and `view_taboo_word.py` are
separate HTML pages that `__main__.py` never loads.

- [ ] **5.1 Taboo word screen in the shell**, SU only (UC-11). Move it into a
  `<section class="screen">` mounted like `CATALOG_HTML` in `__main__.py`, with an SU nav
  entry (item 2.3). Remove its global `body`/`input`/`button` styles and use the shared
  tokens (root `AGENTS.md` Section 10).
- [ ] **5.2 Review form in the shell**, inside the book details dialog (item 3.3), not a
  separate page with typed User ID and Book ID fields. RC and VC only; hidden for VS and SU.
- [ ] **5.3 Reviewer comes from the session.** Today the page sends the user id
  (`view_review.py`), so anyone can post as anyone and give them the warning.
  `ModerationController` needs a `current_user_id` callable from `AppApi`.
- [ ] **5.4 SU check on taboo word changes.** `add_taboo_word` and `remove_taboo_word` do not
  check the role. Check the session role in the backend.
- [ ] **5.5 Word changes apply without a restart.** `ReviewService` keeps one
  `ModerationFilter`, and `TabooWordManager` and `ReviewService` read their files once in
  `__init__`. Re-read on each call.
- [ ] **5.6 No duplicate taboo words**, compared case-insensitively.
- [ ] **5.7 Words that start or end with a symbol match.** Replace `\b` with `(?<!\w)` and
  `(?!\w)` in `moderation_filter.py`.
- [ ] **5.8 ID type mismatch (not in #39).** `ModerationController.submit_review` and
  `get_reviews` pass `str(user)` and `str(book)`. `books.json` and `orders.json` use int ids,
  so `has_purchased` is always False, `get_reviews` never matches an int `book_id`, and
  `weighted_average` never updates `avg_rating` on the book. Convert ids to int.
  **Done when:** a test submits a review as a buyer and `is_verified_purchase` is True and
  the book's `avg_rating` changes.
- [ ] **5.9 Buyer weighting (not in #39).** Root `AGENTS.md` Section 3 says buyers' ratings
  get more weight. `weighted_average` is a plain mean. **[DECISION]** on the weight (for
  example 2x for verified buyers), then implement.
- [ ] **5.10 Rename `get_taboo_word` to `get_taboo_words`** to match `moderation/AGENTS.md`
  and the class diagram; update the controller and tests.
- [ ] **5.11 Warning path end to end.** A review with more than 3 taboo words is blocked and
  calls `AccountManager.add_warning`. Check in the GUI: RC suspended after the 3rd warning
  (item 2.5), VC demoted. Remove the `print("user get warning")` in `conduct_enforcer.py`.
- [ ] **5.12 Order list screen.** **[DECISION]** issue #39 asks whether one is needed. If
  not, the SU can still see it through the inventory prune result (item 7).
- [ ] **5.13 Block limit.** **[DECISION]** "more than 3" vs "3 or more" taboo words is open
  (`moderation/AGENTS.md`). Code uses more than 3. Confirm and state it in the demo.

---

## 6. RAG assistant (S5, Rosina): nothing built yet

`rag_inventory/` has only `AccessPolicy` and `InventoryManager`. `RagAssistant`,
`VectorIndex` and `OllamaClient` (from `rag_inventory/AGENTS.md`) do not exist. There is no
controller, no screen, and Ollama is not installed on the lead's machine (`which ollama`
finds nothing).

- [ ] **6.1 Install Ollama and pull one chat model and one embedding model.** Write the exact
  model names and the install steps in the README. Ollama serves on localhost only, which
  fits the offline rule. **[DECISION]** which models (small enough for the demo laptop).
  **Done when:** `ollama list` shows both and a test prompt answers offline.
- [ ] **6.2 `OllamaClient`** with `embed(text)` and `generate(prompt)`. Clear error result
  when Ollama is not running, so the GUI says so instead of hanging. Add a timeout.
- [ ] **6.3 `VectorIndex`** with `build_index(docs)` and `search(query, k)`, stored through
  `JsonStore` (for example `vector_index.json`). Build from the docs in item 1.9 and from
  `books.json` (title, author, category, description).
- [ ] **6.4 `RagAssistant`** with `handle_query(user, text)`, `is_local_question(text)`,
  `label_source(answer)`:
  - filter retrieved docs by `AccessPolicy.get_access_level(role)` before the prompt;
  - SU finance questions call `FinanceReport.build_summary(period)` (root `AGENTS.md`
    Section 3); every other role is refused for finance;
  - label each answer with its source (local docs vs general model knowledge).
  **[DECISION]** what each role may see (`rag_inventory/AGENTS.md`: VS < RC < VC < SU vs
  UC-12's SU-vs-rest).
- [ ] **6.5 `RagController`** registered in `AppApi` as `self.rag` (the commented line in
  `app_api.py`). Role comes from the auth session; a visitor counts as VS.
- [ ] **6.6 Assistant screen**: chat log, input, send, loading state, source label, error
  state when Ollama is down. Shared styles. Wired to the nav (item 2.2).
- [ ] **6.7 Tests** with a fake `OllamaClient`: role filtering, SU-only finance, source label,
  Ollama-down error. **Done when:** they pass without Ollama installed (CI has none).

---

## 7. Inventory admin (S5, Rosina)

`InventoryManager` exists with tests, but has no controller and no screen.

- [ ] **7.1 Controller methods** for SU only (check the session role in the backend):
  add book, remove book, auto-prune `n`. Inject `BrowseTracker.least_viewed` (S2) and a
  fresh `OrderListPolicy().get_to_order` (S4) per call, as the class docstring says.
- [ ] **7.2 Register it** in `AppApi` (under `rag` or its own namespace).
- [ ] **7.3 Inventory screen**: add-book form using `validate_fields` errors, the
  duplicate case (`duplicate_of`: offer a stock update), a book list with Remove, and an
  Auto-prune control that shows which books were pruned. SU nav entry (item 2.3).
- [ ] **7.4 Cover for a new book.** **[DECISION]** whether "Add book" accepts a cover
  upload (saved under `data/covers/`) or leaves `cover_path` null.
- [ ] **7.5 New books show up** in Browse and the image index without restarting the app.
- [ ] **7.6 Prune demo works with seed data.** Books with no `inventory_log` entry count as
  old, so seeded books are prune candidates; books on the to-order list are skipped.
  **Done when:** pruning 2 books removes the 2 least viewed that are not on the to-order list.

---

## 8. Creative feature (issue #7)

- [x] **8.1** The creative feature is achievement badges (UC-14,
  `src/smart_bookstore/badges`).

---

## 9. Docs that will mislead the demo

- [ ] **9.1 Root `AGENTS.md` Section 7** still says "Run the app: **TODO**" and that
  without a camera or mic login "degrades to whichever biometric is available". Both are
  out of date (the entry point exists; both biometrics are mandatory per Section 4).
- [ ] **9.2 README "Before you start coding"** points to closed issues #4 and #5. Add the
  seed, Ollama and checkpoint setup steps to README "Setup" instead.
- [ ] **9.3 UC-01 use-case text** still needs the "both biometrics mandatory" update (root
  `AGENTS.md` Section 4).
- [ ] **9.4 Class diagrams match the code** for any class or method added in sections 5 to 7
  (`docs/design/section1/gen_class_diagrams.py`, then re-render).

---

## 10. Final E2E run (do this last, in one session, in the real window)

Run `uv sync --extra face --extra voice --extra image`, start Ollama, run the seed script,
then `uv run python -m smart_bookstore`. Each step must work with no console errors.

1. [ ] Visitor: Browse as a visitor, keyword search, each filter, image search with a cover.
2. [ ] Visitor: open a book (details, reviews shown, no buy or review button).
3. [ ] Visitor: ask the Assistant a public question; ask a finance question and get refused.
4. [ ] Register a new user (face, then voice). Lands on Home as Member with $0.
5. [ ] Sign out, sign in with face and voice. Wrong person is rejected.
6. [ ] Deposit $50 from Home. Balance updates on Home and Balance screens.
7. [ ] Buy a book. Balance drops, stock drops, history shows the purchase.
8. [ ] Buy the out-of-stock book: clear refusal, no charge.
9. [ ] Write a clean review: appears in the details dialog as a verified purchase, average
   rating updates.
10. [ ] Write a review with 1 to 3 taboo words: posted with the words masked.
11. [ ] Write a review with more than 3 taboo words: blocked, warning added.
12. [ ] Make the 4th purchase (or pass $200): promoted to VIP, next purchase is 10% off.
13. [ ] Buy a book that costs more than the balance: $1 fine, negative balance, suspended,
    sent out of the full app.
14. [ ] Sign in as the suspended user: deposit-only screen; deposit to above $0.
15. [ ] Sign in as SU: notification for the account from step 14 (item 2.7); reinstate it.
16. [ ] SU: add a taboo word, then a review with that word is masked without a restart.
17. [ ] SU: add a book, see it in Browse; remove a book, it disappears; auto-prune 2.
18. [ ] SU: finance summary shows revenue and fines; Assistant answers a finance question
    with a source label.
19. [ ] Reinstated user signs in to the full app again.
20. [ ] Close the window: camera light goes off.

Final gate: `uv run ruff check .` clean, `uv run pytest` all pass, CI green on `main`.
