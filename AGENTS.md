# Smart Bookstore: Agent & Team Context

Single source of truth for anyone, human or AI, working on this project. Read this first.
It lists what is decided, the cross-subsystem rules everyone shares, and where the rest of
the detail lives. If your code or report text disagrees with this file, one of them is wrong.
The project is complete: every use case (UC-01 to UC-14) is built and runs in one window.
Setup and run commands are in `README.md`.

- Report: "Jie Wei Report 2" (Google Doc, owned by Rasul)
- Repository: https://github.com/rasulmohammad/Smart_Bookstore
- Team: GMI (Bryant Chen, Rasul Mohammad, Thierno Diallo, Rosina Zhou, Dair)

## Where the detail lives

To keep this file small, per-subsystem detail sits next to the code it describes and loads
only when an agent works in that folder. The map:

| You need | Read |
|---|---|
| A subsystem's exact class and method names, its method contracts, its open questions | the `AGENTS.md` in that subsystem's folder (see Section 2) |
| Subsystem 1 method returns and the full Section 4.1 pseudo-code | `src/smart_bookstore/auth/AGENTS.md` |
| Report section formats (Sections 1 to 4) | `docs/REPORT-STYLE.md` |
| Use case to source `.puml` map | `docs/design/USE-CASES.md` |
| The shape of every `data/*.json` file | `docs/data-schemas.md` |

---

## 1. The system in short

- A standalone **desktop app in Python**. Everything runs offline on the local machine.
  No cloud service and no database server.
- **MVC design:**
  - Model: local JSON files (users, books, orders, ledger, reviews, taboo words, order
    lists, browse log) plus a documents folder for the RAG assistant. All reads and writes
    go through the shared `JsonStore` class (`src/smart_bookstore/storage/json_store.py`,
    methods `read(name, default)` and `write(name, data)`). It writes to a temp file first,
    so a crash cannot corrupt data.
  - View: one desktop window rendered by **pywebview**. The UI is HTML, CSS, and
    JavaScript shown in a local webview; the Python side holds the logic. Screens show or
    hide by role. No browser and no web server; the window runs on the local machine.
  - Controller: the classes of the five subsystems below.
- **Local AI:** MTCNN + facenet (face), Resemblyzer speaker encoder (voice), OpenCLIP
  ViT-B-32 (image search), Ollama with `llama3.2:3b` and `nomic-embed-text` (RAG chat and
  embeddings). All are pretrained; nothing is trained.
- **Roles:** Visitor (VS), Registered Customer (RC), VIP Customer (VC), Super-User (SU).

## 2. Who owns what

| # | Subsystem | Owner | Code folder (holds its own `AGENTS.md`) |
|---|---|---|---|
| S1 | Biometric Auth & User Management | Rasul | `src/smart_bookstore/auth` |
| S2 | Catalog Search & Recommendation | Thierno | `src/smart_bookstore/catalog` |
| S3 | Transaction, Deposit & Financial Processing | Dair | `src/smart_bookstore/transactions` |
| S4 | Content Moderation & Community Reviews | Bryant | `src/smart_bookstore/moderation` |
| S5 | RAG Intelligence & Inventory Administration | Rosina | `src/smart_bookstore/rag_inventory` |

| C | Achievement Badges (creative feature, UC-14) | Rasul | `src/smart_bookstore/badges` |

Shared code: `app_api.py` (the one JS bridge), `__main__.py` (mounts every screen),
`seed.py` (demo data) and `storage/json_store.py`.

Class and method names come from `docs/design/section1/gen_class_diagrams.py`, which draws
every class diagram in Sections 1.2 to 1.7. The exact signatures for each subsystem are in
that subsystem's `AGENTS.md`. If your pseudo-code or code uses a different name, either
change your text or change the generator and render again, so the report agrees with itself.

## 3. Shared entities and cross-subsystem calls

Shared entities used by several subsystems:
- **User:** user_id, name, role, status, balance, warnings, demoted, created_at
- **Book:** book_id, title, author, category, year, price_cents, stock, cover_path, avg_rating

Money is stored as integer cents everywhere (`price_cents`, `balance`, `amount_cents`,
`price_paid_cents`). IDs are integers. Times are ISO 8601 UTC strings.

A subsystem may call another **only** through the calls listed here, and only the owner
changes their own folder:

| Caller | Calls | Why |
|---|---|---|
| TransactionService (S3) | `AccountManager.suspend_user(user_id, reason)` (S1) | Balance went below $0 after a purchase |
| TransactionService (S3) | `TierPolicy.check_upgrade(user_id)` (S1) | Check VIP promotion after every purchase |
| ConductEnforcer (S4) | `AccountManager.add_warning(user_id)` (S1) | A review was blocked |
| ReviewService (S4) | `OrderHistory.has_purchased(user_id, book_id)` (S3) | Buyers' ratings get more weight |
| RecommendationEngine (S2) | `OrderHistory.get_orders(user_id)` (S3) | Personal top-3 picks |
| TierPolicy (S1) | `OrderHistory.get_orders(user_id)` (S3) | Count purchases and total spent |
| RagAssistant (S5) | `FinanceReport.build_summary(period)` (S3) | SU financial questions only |
| InventoryManager (S5) | `BrowseTracker.least_viewed(n)` (S2) | Find rarely viewed books to prune |
| InventoryManager (S5) | `OrderListPolicy.get_to_order()` (S4) | Do not prune books on the to-order list |
| AuthController (S1) | `TransactionController.deposit(user_id, amount_cents)` (S3), injected by `AppApi` | A suspended user deposits (UC-08) |
| BadgeService (Badges) | `OrderHistory.get_orders(user_id)` (S3) | Purchase badges |
| BadgeService (Badges) | `BrowseTracker.get_history(user_id)` (S2) | Window Shopper badge |
| TransactionController (S3) | writes `notifications.json`; AuthController (S1) reads and closes it | Event A: a suspended user deposited above $0 |

Every controller that needs the signed-in user gets a `current_user_id` callable from
`AppApi` (S1's session). A user id or role sent by the page is never trusted for access.

## 4. Decisions already made

- **Login:** face **and** voice must both match the same user. Both are **mandatory** in the
  GUI: registration and login both run photo -> voice -> processing, and a step the user
  cannot skip. If the camera or microphone is not available, the step blocks and the flow
  cannot complete (no face-only or voice-only fallback). This supersedes the earlier UC-01
  "use the remaining method alone" rule; UC-01's use-case text still needs the same update.
  `BiometricAuth.login` still accepts a single biometric; the controller/GUI enforce "both".
- **Reinstatement:** balance must be **positive (> $0)**. Matches the project description.
  The Phase 1 SRS said >= $0. Reinstatement is **manual**: an SU restores the account via
  `AccountManager.reinstate_user`. A deposit that lifts a suspended user above $0 does
  **not** auto-reinstate. Instead, when a deposit brings a suspended user above $0
  (**event A**), the system raises a **notification** so an SU can see it and act, rather
  than it being silent. The deposit flow (S3) raises the notification; S1 does the
  reinstatement. The SU sees it as a count on the **Notifications** nav item and a banner on
  Home, and reinstates from that screen.
- **Admin account:** a demo Super-User named `admin` signs in with the password `GMI` from
  "Sign in as Admin" on the login screen, without face or voice, so the SU screens can be
  shown on any computer. The account is created on first sign-in and the name is reserved.
  Every other account uses face and voice.
- **Suspended sign-in:** a suspended user can sign in, but only to a deposit-only screen
  (UC-08). The session has no browse, purchase or review rights.
- **Demotion:** a VC who is demoted to RC **cannot be promoted again automatically** (the
  `demoted` flag on User). May become less strict later.
- **VIP rule:** more than 3 purchases or more than $200 spent. VC gets 10% off.
- **Overdraft:** a purchase that costs more than the balance gets a $1 fine, the purchase
  still completes, the balance goes negative, and the account is suspended (UC-07, UC-02).
- **GUI:** **pywebview**. The view is HTML/CSS/JS in a local webview, logic in Python.
- **Reviews (UC-09, UC-10):** members and VIPs may review any book; visitors and the SU may
  not. 1 to 3 taboo words: posted with each word masked by one `*` per letter. More than 3:
  blocked, saved with `comment: null` for the SU only, and the writer gets one warning
  (S1 then demotes a VC, or suspends an RC past 2 warnings). A verified buyer's rating
  counts twice in the book's average. A book with more than 3 reviews goes on the to-order
  list above an average of 4 and on the no-order list below 2.
- **Taboo words:** SU only. Matching ignores letter case and works for words with symbols
  (`a$$`). A word already on the list, in any case, is refused.
- **Dates on screen** are in the computer's local time zone; storage stays UTC.
- **RAG roles:** VS sees public documents, RC adds customer, VC adds VIP, SU sees all and
  gets financial answers.

## 5. Diagrams and images: text first

The repo keeps design as **text**, so agents and reviewers read it exactly.

- Every diagram has a text source: the `.puml` files in `docs/design/section1`,
  `section2`, and `section3`, generated by PlantUML. The class diagrams come from
  `gen_class_diagrams.py`.
- **Do not commit rendered diagram images (`.png`).** Render them on demand from the
  `.puml` when you need a picture for the report, and share those through Google Drive.
  A `.gitignore` rule enforces this.
- Edit the `.puml` or the generator, never a `.png`.
- The one place for images is `docs/design/frontend_design_ref/`: screen mockups that
  show the look and feel of the GUI. They are inspiration, not a spec. Behavior is defined
  by the use cases and the class methods.

The use case to source `.puml` map is in `docs/design/USE-CASES.md`.

## 6. Repo map

| Path | What it is |
|---|---|
| `AGENTS.md` | This file. The shared steering doc. |
| `README.md` | One-time setup, the run command, sign-in and demo notes |
| `src/smart_bookstore/<subsystem>/AGENTS.md` | Per-subsystem classes, contracts and rules |
| `src/smart_bookstore/__main__.py`, `app_api.py` | The window and the one JS bridge (`pywebview.api.<subsystem>.*`) |
| `src/smart_bookstore/seed.py`, `seed/books_seed.json` | Demo data loader and the 300-book catalog snapshot |
| `documents/<level>/` | Source documents for the RAG assistant, by access level |
| `public/badges/` | Badge art |
| `docs/data-schemas.md` | Fields of every `data/*.json` file |
| `docs/REPORT-STYLE.md` | Report section formats (Sections 1 to 4) |
| `docs/design/USE-CASES.md` | Use case to `.puml` source map |
| `docs/design/section1/gen_class_diagrams.py` | Source of every class diagram. Edit, run `python3 gen_class_diagrams.py`, then render the `.puml` |
| `docs/design/section1/*.puml` | 1.1a architecture, 1.2a/b/c class diagram in three parts, 1.3 to 1.7 subsystem diagrams, 1.8 badges |
| `docs/design/section1/NOTES.md` | Paste-ready text for Sections 1.1 to 1.7 |
| `docs/design/section2/*.puml` | Use case diagrams, UC-01 to UC-14 |
| `docs/design/section3/*.puml` | Full system E-R diagram |
| `docs/design/frontend_design_ref/` | Screen mockups (images) for GUI inspiration |
| `src/smart_bookstore/storage/json_store.py` | Shared JsonStore |

## 7. Build, run, and test

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer. The full one-time
setup (model downloads, Ollama, demo data) and the run command are in `README.md`.

```sh
uv sync --extra face --extra voice --extra image
uv run python -m smart_bookstore
uv run pytest
uv run ruff check .
uv run ruff format .
```

Tests use fake face, voice, image and Ollama backends, so they need no extras, camera,
microphone or models. CI runs `uv sync`, `ruff check` and `pytest` on every pull request.

Face and voice are both required to register and sign in; without a camera or microphone
the step blocks (Section 4). Developer mode, `SMART_BOOKSTORE_DEV=1`, adds a "Test as" role
switch to the Assistant and Inventory pages.

Add a runtime dependency to `pyproject.toml` only when a subsystem needs it, then run
`uv sync`.

## 8. Conventions

- **Python:** 3.12+, `src/` layout. One package per subsystem under
  `src/smart_bookstore/` (see Section 2). Absolute imports from `smart_bookstore...`.
- **Frontend:** HTML, CSS, and vanilla JavaScript inside the pywebview window. No frontend
  framework unless the team agrees.
- **Lint and format:** ruff, line length 100, target `py312`. Code must pass
  `ruff check .` before it is pushed.
- **Naming:** `snake_case` for functions, methods, modules, and JSON fields. `PascalCase`
  for classes. Use the exact class and method names from each subsystem's `AGENTS.md`; do
  not invent variants.
- **Money:** always integer cents (`price_cents`, balances and ledger amounts in cents).
  Never store money as a float.
- **Storage:** all file reads and writes go through the shared `JsonStore`
  (`storage/json_store.py`). Do not open JSON files directly.
- **Tests:** pytest. Put tests under `tests/<package>/` mirroring the source folder. Write a
  test for each public method with a rule or a branch.
- **Diagrams:** edit the `.puml` files or `gen_class_diagrams.py`, then re-render. Never
  hand-edit a rendered image.

## 9. Do and don't

**Do**
- Read your subsystem's `AGENTS.md` and use the exact class and method names.
- Route every data access through `JsonStore`.
- Keep money in cents.
- Keep subsystems decoupled: call another subsystem only through the calls listed in
  Section 3, and only the owner changes their own folder (Section 2).
- Run `ruff check .` and `pytest` before you push.
- Check Section 4 before you change a rule; record a new decision there.

**Don't**
- Don't add a cloud service, a network call, or a database server. Everything is local.
- Don't commit rendered diagram PNGs (they are gitignored) or anything under `data/`.
- Don't commit secrets or large model or media files.
- Don't rename or change the signature of a class or method on your own. Change the
  generator and the subsystem `AGENTS.md` together, so the report and the code still agree.
- Don't change the `JsonStore` API without telling the team; all five subsystems depend on it.
- Don't edit another member's subsystem folder without asking the owner.

---

## 10. Frontend design system (shared look and feel)

The Login and Home screens use a shared visual language so every subsystem's screens
look like one app. Reuse these classes and tokens instead of writing new one-off styles;
new buttons, inputs, and cards then match automatically.

- **Where it lives.** The CSS and markup are in `src/smart_bookstore/auth/view.py`
  (`REGISTRATION_HTML`). The design tokens are CSS variables on `:root` at the top of the
  `<style>` block. There is no separate stylesheet yet; when a second subsystem needs these
  styles, lift the `<style>` block into a shared constant the team agrees on.
- **Design tokens** (CSS variables, use these, don't hard-code colors):
  `--brand-600`/`--brand-700` (blue), `--brand-grad` (hero/left-panel gradient), `--ink-900`
  to `--ink-400` (text greys), `--line` (borders), `--bg`/`--card`, `--ok`/`--bad`/`--warn`,
  `--radius`/`--radius-md`/`--radius-sm`, `--shadow-sm`/`--shadow-md`, `--font`.
- **Buttons.** Base class `btn`, plus one variant: `btn-primary` (blue, full width),
  `btn-ghost` (white outline, used for Back/secondary), `btn-soft` (light blue), `btn-white`
  (on dark hero). `link-btn` is an inline text button. Stack buttons inside
  `.auth-screen-buttons`; put two side by side with `.btn-row`. A disabled button means the
  action is not wired yet (keep a `title` saying so).
- **Inputs.** Style `<input>` directly (one shared rule, focus ring included).
- **Cards and surfaces.** `.book-card` (recommendation card: `.book-cover`, `.book-body`,
  `.book-title`, `.book-author`, `.book-meta` with `.book-rating`/`.book-tag`, `.book-foot`
  with `.book-price`). `.cat-chip` for category pills. `.empty-state` for honest empty
  sections. `.role-badge` (`.vip` modifier) for the role pill.
- **Screen switching.** Each full screen is a `<section class="screen">` with a unique id.
  `show(id)` hides every `.screen`, shows one, and sets `document.body.dataset.view` to
  `home` (the dashboard) or `auth` (everything else); CSS keys the navbar vs. the
  split-screen shell off `body[data-view=...]`. Add a new screen by giving it
  `class="screen"` and an id, then call `show('your-id')`. Keep `.hidden` for show/hide.
- **Layout shells.** `.home-nav` (top navbar) + `#home-view` for signed-in pages;
  `#auth-shell` = `.brand-panel` (blue left) + `.auth-main` > `.auth-card` for the auth flow.
- **Fonts.** System sans stack (`--font`), no web-font download, so the app stays offline.
  Keep it; don't add a CDN font.
- **Screens mounted after the shell.** Each subsystem's view adds its own screen and nav
  item from a `<template>`: Browse (catalog), Balance (transactions), reviews in the book
  details dialog and Moderation (moderation), Badges, Assistant and Inventory
  (rag_inventory). SU-only nav items follow the visibility of `#nav-su-accounts`.
- **Backend data for Home and Browse.** `auth.whoami` returns `balance` in cents.
  `catalog.top_picks(user)` and `catalog.categories()` feed the Home cards and category
  chips. `catalog.search(text, category, author, year, image_data)` applies the Browse filters
  and ranks matches by image similarity when supplied.
  `catalog.open_book(book_id)` returns book details and records a view using the app
  session, or an anonymous view for a visitor.
