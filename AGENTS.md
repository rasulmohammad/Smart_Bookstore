# Smart Bookstore: Agent & Team Context

Single source of truth for anyone, human or AI, working on this project. Read this first.
It lists what is decided, the cross-subsystem rules everyone shares, and where the rest of
the detail lives. If your code or report text disagrees with this file, one of them is wrong.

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
| Use case to source `.puml` map (all 13) | `docs/design/USE-CASES.md` |
| Open decisions, as a list | GitHub issues labeled `decision` |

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
- **Local AI:** YOLOv8 (face), librosa + PyTorch classifier (voice), OpenCLIP (image
  search), Ollama (RAG chat and embeddings).
- **Roles:** Visitor (VS), Registered Customer (RC), VIP Customer (VC), Super-User (SU).

## 2. Who owns what

| # | Subsystem | Owner | Code folder (holds its own `AGENTS.md`) |
|---|---|---|---|
| S1 | Biometric Auth & User Management | Rasul | `src/smart_bookstore/auth` |
| S2 | Catalog Search & Recommendation | Thierno | `src/smart_bookstore/catalog` |
| S3 | Transaction, Deposit & Financial Processing | Dair | `src/smart_bookstore/transactions` |
| S4 | Content Moderation & Community Reviews | Bryant | `src/smart_bookstore/moderation` |
| S5 | RAG Intelligence & Inventory Administration | Rosina | `src/smart_bookstore/rag_inventory` |

The creative feature, Achievement Badges (UC-14, owner: Rasul), lives in
`src/smart_bookstore/badges` and has its own `AGENTS.md`.

Class and method names come from `docs/design/section1/gen_class_diagrams.py`, which draws
every class diagram in Sections 1.2 to 1.7. The exact signatures for each subsystem are in
that subsystem's `AGENTS.md`. If your pseudo-code or code uses a different name, either
change your text or change the generator and render again, so the report agrees with itself.

## 3. Shared entities and cross-subsystem calls

Shared entities used by several subsystems:
- **User:** user_id, name, role, status, balance, warnings, demoted, created_at
- **Book:** book_id, title, author, category, year, price_cents, stock, cover_path, avg_rating

Money is stored as integer cents (`price_cents` on Book). Keep every money field in cents so
totals line up. (The Ledger `amount` unit is an open decision; see issues labeled `decision`.)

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
  reinstatement.
- **Suspended sign-in:** a suspended user can sign in, but only to a deposit-only screen
  (UC-08). The session has no browse, purchase or review rights.
- **Demotion:** a VC who is demoted to RC **cannot be promoted again automatically** (the
  `demoted` flag on User). May become less strict later.
- **VIP rule:** more than 3 purchases or more than $200 spent. VC gets 10% off.
- **Overdraft:** a purchase that costs more than the balance gets a $1 fine, the purchase
  still completes, the balance goes negative, and the account is suspended (UC-07, UC-02).
- **GUI:** **pywebview**. The view is HTML/CSS/JS in a local webview, logic in Python.

Open decisions are tracked as GitHub issues labeled `decision`. Each subsystem's `AGENTS.md`
repeats the ones that affect it. Settle an item before you build the part it touches.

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

The use case to source `.puml` map for all 13 use cases is in `docs/design/USE-CASES.md`.

## 6. Repo map

| Path | What it is |
|---|---|
| `AGENTS.md` | This file. The shared steering doc. |
| `src/smart_bookstore/<subsystem>/AGENTS.md` | Per-subsystem classes, contracts, open questions |
| `docs/REPORT-STYLE.md` | Report section formats (Sections 1 to 4) |
| `docs/design/USE-CASES.md` | Use case to `.puml` source map |
| `docs/design/section1/gen_class_diagrams.py` | Source of every class diagram. Edit, run `python3 gen_class_diagrams.py`, then render the `.puml` |
| `docs/design/section1/*.puml` | 1.1a architecture, 1.2a/b/c class diagram in three parts, 1.3 to 1.7 subsystem diagrams |
| `docs/design/section1/NOTES.md` | Paste-ready text for Sections 1.1 to 1.7 |
| `docs/design/section2/*.puml` | Use case diagrams, all 13 |
| `docs/design/section3/*.puml` | Full system E-R diagram |
| `docs/design/frontend_design_ref/` | Screen mockups (images) for GUI inspiration |
| `src/smart_bookstore/storage/json_store.py` | Shared JsonStore |

## 7. Build, run, and test

The project uses [uv](https://docs.astral.sh/uv/). Python 3.12 or newer.

```sh
uv sync                 # create .venv and install dev tools (pytest, ruff)
uv run pytest           # run all tests
uv run ruff check .     # lint
uv run ruff format .    # format
```

Without uv:

```sh
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest ruff
pytest
```

Run the app: **TODO.** The pywebview entry point is not built yet. When it exists it will be
`uv run python -m smart_bookstore`. Update this line when you add it. The standalone auth demo
runs today: `uv run python -m smart_bookstore.auth.app`.

Biometric login/registration needs the model and device extras:
`uv sync --extra face --extra voice`. The `voice` extra also installs `sounddevice` for mic
capture; on macOS its wheel bundles PortAudio, so no separate PortAudio install is needed
(Linux may need `libportaudio2` from the system package manager). Without a camera or mic,
login and registration degrade to whichever biometric is available (UC-01).

Add a runtime dependency (for example `pywebview`) to `pyproject.toml` only when your
subsystem needs it, then run `uv sync`.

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
- Check the open decisions (issues labeled `decision`) before you build an affected part.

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
- **Backend data for Home and Browse.** `auth.whoami` returns `balance` in cents.
  `catalog.top_picks(user)` and `catalog.categories()` feed the Home cards and category
  chips. `catalog.search(text, category, author, year, image_data)` applies the Browse filters
  and ranks matches by image similarity when supplied.
  `catalog.open_book(book_id)` returns book details and records a view using the app
  session, or an anonymous view for a visitor.
