# Smart Bookstore: Agent & Team Context

Single source of truth for anyone, human or AI, working on this project. Read this first.
It lists what is decided, the class and method names everyone must use, and how the repo
is laid out. If your code or report text disagrees with this file, one of them is wrong.

- Report: "Jie Wei Report 2" (Google Doc, owned by Rasul)
- Repository: https://github.com/rasulmohammad/Smart_Bookstore
- Team: GMI (Bryant Chen, Rasul Mohammad, Thierno Diallo, Rosina Zhou, Dair)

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

| # | Subsystem | Owner | Code folder |
|---|---|---|---|
| S1 | Biometric Auth & User Management | Rasul | `src/smart_bookstore/auth` |
| S2 | Catalog Search & Recommendation | Thierno | `src/smart_bookstore/catalog` |
| S3 | Transaction, Deposit & Financial Processing | Dair | `src/smart_bookstore/transactions` |
| S4 | Content Moderation & Community Reviews | Bryant | `src/smart_bookstore/moderation` |
| S5 | RAG Intelligence & Inventory Administration | Rosina | `src/smart_bookstore/rag_inventory` |

## 3. Classes and methods (use these exact names)

These names come from `docs/design/section1/gen_class_diagrams.py`, which draws every
class diagram in Sections 1.2 to 1.7. If your pseudo-code (Section 4) or code uses a
different name, either change your text or change the generator and render again, so the
report agrees with itself.

| Subsystem | Class | Methods |
|---|---|---|
| S1 | BiometricAuth | `login(face_image, voice_clip)`, `enroll_user(user_id, samples)`, `create_session(user)` |
| S1 | FaceRecognizer | `detect_face(image)`, `identify_face(face)`, `train_model(samples)` |
| S1 | VoiceClassifier | `extract_features(audio)`, `identify_speaker(audio)`, `train_model(samples)` |
| S1 | AccountManager | `check_status(user_id)`, `suspend_user(user_id, reason)`, `reinstate_user(user_id)`, `add_warning(user_id)`, `demote_user(user_id)` |
| S1 | TierPolicy | `check_upgrade(user_id)`, `promote_to_vip(user_id)` |
| S2 | RecommendationEngine | `get_top3(user)`, `global_top3()`, `personal_top3(user_id)` |
| S2 | SearchService | `browse(category, author, year)`, `search_keywords(text)`, `search_image(image)` |
| S2 | ImageMatcher | `embed_image(image)`, `find_similar(vector, k)` |
| S2 | BrowseTracker | `log_view(user_id, book_id)`, `get_history(user_id)`, `least_viewed(n)` |
| S3 | TransactionService | `purchase_book(user, book)`, `apply_discount(user, price)`, `apply_overdraft_fine(user)` |
| S3 | DepositService | `deposit(user, amount)`, `validate_amount(amount)` |
| S3 | OrderHistory | `add_order(order)`, `get_orders(user_id)`, `has_purchased(user_id, book_id)` |
| S3 | Ledger | `record_entry(user_id, type, amount)`, `get_entries(period)` |
| S3 | FinanceReport | `build_summary(period)`, `total_revenue()`, `total_fines()` |
| S4 | ReviewService | `submit_review(user, book, stars, text)`, `get_reviews(book_id)`, `weighted_average(book_id)` |
| S4 | ModerationFilter | `scan_text(text)`, `count_taboo(text)`, `mask_words(text)` |
| S4 | TabooWordManager | `get_taboo_words()`, `add_word(word)`, `remove_word(word)` |
| S4 | ConductEnforcer | `on_blocked(user)` |
| S4 | OrderListPolicy | `evaluate_book(book_id)`, `get_to_order()`, `get_no_order()` |
| S5 | RagAssistant | `handle_query(user, text)`, `is_local_question(text)`, `label_source(answer)` |
| S5 | AccessPolicy | `get_access_level(role)`, `is_allowed(role, topic)` |
| S5 | VectorIndex | `build_index(docs)`, `search(query, k)` |
| S5 | OllamaClient | `embed(text)`, `generate(prompt)` |
| S5 | InventoryManager | `add_book(fields)`, `remove_book(book_id)`, `auto_prune(n)`, `validate_fields(fields)` |

Shared entities used by several subsystems:
- **User:** user_id, name, role, status, balance, warnings, demoted, created_at
- **Book:** book_id, title, author, category, year, price_cents, stock, cover_path, avg_rating

Money is stored as integer cents (`price_cents` on Book). Keep every money field in cents so
totals line up. See open question in Section 7 about the Ledger `amount` unit.

### Calls between subsystems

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

## 4. What Subsystem 1 (Rasul) gives you

If you call an S1 method, this is what it does and returns.

| Method | Returns | What it does |
|---|---|---|
| `AccountManager.check_status(user_id)` | `"Active"`, `"Suspended"`, or None | Reads the account status |
| `AccountManager.suspend_user(user_id, reason)` | bool | Sets status to Suspended and creates a Suspension record. If already suspended, adds the reason to the open record. Ends the user's session. |
| `AccountManager.reinstate_user(user_id)` | bool | SU only. Works only if the balance is **above $0**. Sets status to Active and resets warnings to 0. |
| `AccountManager.add_warning(user_id)` | bool | Adds 1 warning. A **VC is demoted** to RC. An **RC with more than 2 warnings is suspended**. S4 does not need to suspend or demote anyone itself. |
| `AccountManager.demote_user(user_id)` | bool | VC to RC, and sets `demoted = true` |
| `TierPolicy.check_upgrade(user_id)` | bool (true if promoted) | RC becomes VC if they have **more than 3 purchases or more than $200 spent**. Skips users with `demoted = true`. |

S1 data tables (Section 3.2): **User**, **Biometric Profile** (user_id, face_label,
voice_label, face_sample_dir, voice_sample_dir, enrolled_at), and **Suspension**
(suspension_id, user_id, reason, suspended_at, reinstated_at, reinstated_by).

## 5. Decisions already made

- **Login:** face **and** voice must both match the same user. If the camera or microphone
  is not available, the remaining method alone is used (UC-01).
- **Reinstatement:** balance must be **positive (> $0)**. Matches the project description.
  The Phase 1 SRS said >= $0.
- **Demotion:** a VC who is demoted to RC **cannot be promoted again automatically** (the
  `demoted` flag on User). May become less strict later.
- **VIP rule:** more than 3 purchases or more than $200 spent. VC gets 10% off.
- **Overdraft:** a purchase that costs more than the balance gets a $1 fine, the purchase
  still completes, the balance goes negative, and the account is suspended (UC-07, UC-02).
- **GUI:** **pywebview**. The view is HTML/CSS/JS in a local webview, logic in Python.

## 6. Diagrams and images: text first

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
  by the use cases and the class methods above.

Use case to source map (all 13 are text):

| UC | Source | UC | Source |
|---|---|---|---|
| UC-01 | `section2/petri-uc01-biometric-login.puml` | UC-08 | `section2/uc08-deposit-penalty.puml` |
| UC-02 | `section2/uc02-suspension-enforcement.puml` | UC-09 | `section2/uc09-submit-review.puml` |
| UC-03 | `section2/uc03-manage-suspended.puml` | UC-10 | `section2/petri-uc10-moderation.puml` |
| UC-04 | `section2/uc04-auto-upgrade.puml` | UC-11 | `section2/uc11-taboo-word-management.puml` |
| UC-05 | `section2/uc05-top3-recommendations.puml` | UC-12 | `section2/uc12-rag-chat.puml` |
| UC-06 | `section2/uc06-multimodal-search.puml` | UC-13 | `section2/uc13-inventory-management.puml` |
| UC-07 | `section2/petri-uc07-purchase.puml` | | |

## 7. Open questions (tracked as GitHub issues)

Settle these before you code the affected part. They are not repeated in the report; the
report shows the current wording. Each is a GitHub issue labeled `decision`.

- **Moderation (Bryant):** block limit (more than 3 taboo words vs 3 or more), who gets a
  warning, VC penalty timing, and whether any user or only buyers can review.
- **RAG roles (Rosina):** the description says answers get more detailed from VS to RC to
  VC to SU; UC-12 only separates SU from the rest. Define what each role sees.
- **Image search (Thierno):** confirm search covers both covers and internal figures.
- **Money unit (Dair):** Book uses `price_cents`. The Ledger `amount` and Order History
  need the same unit so `FinanceReport` and `TierPolicy` totals are correct. Order History
  also needs an `amount` column, or S1 totals the Ledger purchase entries instead.
- **Model versions:** pin the exact face, voice, OpenCLIP, and Ollama models.

## 8. Report section formats

- **Section 1.3 to 1.7 (per subsystem):** three numbered parts: 1. Subsystem Overview,
  2. Core Responsibilities and Functionalities, 3. Key Classes and Their Relationships.
- **Section 2 use cases:** UC title, Actor, Normal Scenario (numbered), Exceptional
  Scenario (bullets with a bold name). Use the class names from Section 3 in the steps.
- **Section 3 E-R tables:** columns Attribute | Type | Key | Description.
- **Section 4 pseudo-code:** one block per method, grouped by class:

```
method_name(param1, param2)
Input: param1 (type), param2 (type)
Output: return type and meaning
Function: one sentence on what the method does.
Pseudo-code:
Connect to database;
...
Close connection;
return result;
```

Call methods of other classes as `ClassName.method(...)` so readers can match them to the
class diagram.

## 9. Repo map

| Path | What it is |
|---|---|
| `AGENTS.md` | This file. The single steering doc. |
| `docs/design/section1/gen_class_diagrams.py` | Source of every class diagram. Edit, run `python3 gen_class_diagrams.py`, then render the `.puml` |
| `docs/design/section1/*.puml` | 1.1a architecture, 1.2a/b/c class diagram in three parts, 1.3 to 1.7 subsystem diagrams |
| `docs/design/section1/NOTES.md` | Paste-ready text for Sections 1.1 to 1.7 |
| `docs/design/section2/*.puml` | Use case diagrams, all 13 |
| `docs/design/section3/*.puml` | Full system E-R diagram |
| `docs/design/frontend_design_ref/` | Screen mockups (images) for GUI inspiration |
| `src/smart_bookstore/storage/json_store.py` | Shared JsonStore |

## 10. Build, run, and test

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
`uv run python -m smart_bookstore`. Update this line when you add it.

Add a runtime dependency (for example `pywebview`) to `pyproject.toml` only when your
subsystem needs it, then run `uv sync`.

## 11. Conventions

- **Python:** 3.12+, `src/` layout. One package per subsystem under
  `src/smart_bookstore/` (see Section 2). Absolute imports from `smart_bookstore...`.
- **Frontend:** HTML, CSS, and vanilla JavaScript inside the pywebview window. No frontend
  framework unless the team agrees.
- **Lint and format:** ruff, line length 100, target `py312`. Code must pass
  `ruff check .` before it is pushed.
- **Naming:** `snake_case` for functions, methods, modules, and JSON fields. `PascalCase`
  for classes. Use the exact class and method names from Section 3; do not invent variants.
- **Money:** always integer cents (`price_cents`, balances and ledger amounts in cents).
  Never store money as a float.
- **Storage:** all file reads and writes go through the shared `JsonStore`
  (`storage/json_store.py`). Do not open JSON files directly.
- **Tests:** pytest. Put tests under `tests/<package>/` mirroring the source folder. Write a
  test for each public method with a rule or a branch.
- **Diagrams:** edit the `.puml` files or `gen_class_diagrams.py`, then re-render. Never
  hand-edit a rendered image.

## 12. Do and don't

**Do**
- Read Section 3 and use the exact class and method names.
- Route every data access through `JsonStore`.
- Keep money in cents.
- Keep subsystems decoupled: call another subsystem only through the calls listed in
  Section 3, and only the owner changes their own folder (Section 2).
- Run `ruff check .` and `pytest` before you push.
- Check the open questions (Section 7) before you build an affected part.

**Don't**
- Don't add a cloud service, a network call, or a database server. Everything is local.
- Don't commit rendered diagram PNGs (they are gitignored) or anything under `data/`.
- Don't commit secrets or large model or media files.
- Don't rename or change the signature of a Section 3 class or method on your own. Change
  the generator and this doc together, so the report and the code still agree.
- Don't change the `JsonStore` API without telling the team; all five subsystems depend on it.
- Don't edit another member's subsystem folder without asking the owner.

---

## Appendix: Section 4.1 pseudo-code (Subsystem 1, Rasul)

Full text as it goes in the report. Use it as an example of the Section 4 format and as the
exact behavior of the S1 methods you call.

```
BiometricAuth

login(face_image, voice_clip)
Input: face_image (image or None), voice_clip (audio or None)
Output: session object if login succeeds, otherwise an error message (string)
Function: logs a user in with face and voice, then checks that the account is active.
Pseudo-code:
if face_image is None and voice_clip is None:
    return "No camera or microphone found";
face_id = None;
voice_id = None;
if face_image is not None:
    face = FaceRecognizer.detect_face(face_image);
    if face is None:
        return "Biometric Verification Failed";
    face_id = FaceRecognizer.identify_face(face);
    if face_id is None:
        return "Biometric Verification Failed";
if voice_clip is not None:
    voice_id = VoiceClassifier.identify_speaker(voice_clip);
    if voice_id is None:
        return "Biometric Verification Failed";
if face_id is not None and voice_id is not None and face_id != voice_id:
    return "Identity mismatch, please try again";
user_id = face_id if face_id is not None else voice_id;
if AccountManager.check_status(user_id) == "Suspended":
    return suspension notice with the reason;
Connect to database;
user = get user with user_id;
Close connection;
return create_session(user);

enroll_user(user_id, samples)
Input: user_id (int), samples (list of face images and list of voice clips)
Output: boolean, true if enrollment succeeds
Function: saves a new customer's face and voice samples and retrains both models.
Pseudo-code:
if samples.faces is empty or samples.voices is empty:
    return false;
Connect to database;
if user_id not in User records:
    Close connection;
    return false;
save samples.faces to folder face_samples/user_id;
save samples.voices to folder voice_samples/user_id;
create Biometric Profile record (user_id, face_label = user_id, voice_label = user_id,
    face_sample_dir, voice_sample_dir, enrolled_at = now);
Close connection;
all_faces = face samples of every enrolled user;
all_voices = voice samples of every enrolled user;
if not FaceRecognizer.train_model(all_faces):
    return false;
if not VoiceClassifier.train_model(all_voices):
    return false;
return true;

create_session(user)
Input: user (entity)
Output: session object
Function: starts a session and opens the dashboard for the user's role.
Pseudo-code:
session = new session with user_id = user.user_id, role = user.role, login_time = now;
show dashboard for user.role (RC, VC, or SU);
return session;


FaceRecognizer

detect_face(image)
Input: image (webcam frame)
Output: cropped face image, or None if no face is found
Function: finds the face in a webcam frame with YOLOv8.
Pseudo-code:
boxes = YOLOv8 face detector finds faces in image;
if boxes is empty:
    return None;
best = box in boxes with the highest confidence;
if best.confidence < DETECT_THRESHOLD:
    return None;
return image cropped to best;

identify_face(face)
Input: face (cropped face image)
Output: user_id (int), or None if no enrolled user matches
Function: matches a face to an enrolled user.
Pseudo-code:
load trained face model from local file;
scores = model predicts a score for each enrolled user;
best = user_id with the highest score;
if scores[best] < FACE_MATCH_THRESHOLD:
    return None;
return best;

train_model(samples)
Input: samples (list of (user_id, face image) pairs)
Output: boolean, true if training succeeds
Function: trains the face model on the enrollment samples.
Pseudo-code:
faces = empty list;
for (user_id, image) in samples:
    face = detect_face(image);
    if face is not None:
        faces.append((face, user_id));
if faces is empty:
    return false;
train YOLOv8 classification model on faces, with user_id as the label;
save model to local file;
return true;


VoiceClassifier

extract_features(audio)
Input: audio (voice clip)
Output: feature vector (list of float)
Function: turns a voice clip into MFCC features with librosa.
Pseudo-code:
signal = load audio with librosa at a fixed sample rate;
signal = remove silence at the start and end of signal;
mfcc = librosa MFCC values of signal for each frame;
return average of mfcc over all frames;

identify_speaker(audio)
Input: audio (voice clip)
Output: user_id (int), or None if no enrolled user matches
Function: predicts which enrolled user is speaking.
Pseudo-code:
features = extract_features(audio);
load trained PyTorch classifier from local file;
probs = classifier predicts a probability for each enrolled user from features;
best = user_id with the highest probability;
if probs[best] < VOICE_MATCH_THRESHOLD:
    return None;
return best;

train_model(samples)
Input: samples (list of (user_id, voice clip) pairs)
Output: boolean, true if training succeeds
Function: trains the voice classifier on the enrollment samples.
Pseudo-code:
X = empty list;
y = empty list;
for (user_id, clip) in samples:
    X.append(extract_features(clip));
    y.append(user_id);
if X is empty:
    return false;
for epoch in 1 to EPOCHS:
    train classifier on X with labels y;
save classifier to local file;
return true;


AccountManager

check_status(user_id)
Input: user_id (int)
Output: string, "Active" or "Suspended", or None if the user does not exist
Function: tells other classes if an account is in good standing.
Pseudo-code:
Connect to database;
user = get user with user_id;
Close connection;
if user is None:
    return None;
return user.status;

suspend_user(user_id, reason)
Input: user_id (int), reason (string)
Output: boolean, true if the account is suspended
Function: suspends an account and records the reason.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None:
    Close connection;
    return false;
if user.status == "Suspended":
    add reason to the user's open Suspension record;
else:
    user.status = "Suspended";
    create Suspension record (next suspension_id, user_id, reason,
        suspended_at = now, reinstated_at = None, reinstated_by = None);
save user;
Close connection;
end the user's session if the user is logged in;
return true;

reinstate_user(user_id)
Input: user_id (int)
Output: boolean, true if the account is reinstated
Function: lets the SU restore a suspended account with a positive balance.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None or user.status != "Suspended":
    Close connection;
    return false;
if user.balance <= 0:
    Close connection;
    return false;
user.status = "Active";
user.warnings = 0;
suspension = user's open Suspension record;
suspension.reinstated_at = now;
suspension.reinstated_by = user_id of the logged-in SU;
save user and suspension;
Close connection;
return true;

add_warning(user_id)
Input: user_id (int)
Output: boolean, true if the warning is recorded
Function: adds a warning, then demotes a VC or suspends an RC with more than 2 warnings.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None:
    Close connection;
    return false;
user.warnings += 1;
save user;
Close connection;
if user.role == "VC":
    demote_user(user_id);
else if user.role == "RC" and user.warnings > 2:
    suspend_user(user_id, "More than 2 warnings");
return true;

demote_user(user_id)
Input: user_id (int)
Output: boolean, true if the user is demoted
Function: changes a VC back to RC and blocks automatic re-promotion.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None or user.role != "VC":
    Close connection;
    return false;
user.role = "RC";
user.demoted = true;
save user;
Close connection;
return true;


TierPolicy

check_upgrade(user_id)
Input: user_id (int)
Output: boolean, true if the user is promoted to VC
Function: checks the VIP rule after each purchase.
Pseudo-code:
Connect to database;
user = get user with user_id;
Close connection;
if user is None or user.role != "RC" or user.demoted == true:
    return false;
orders = OrderHistory.get_orders(user_id);
count = length of orders;
total = 0;
for order in orders:
    total += order.amount;
if count > 3 or total > 200:
    return promote_to_vip(user_id);
return false;

promote_to_vip(user_id)
Input: user_id (int)
Output: boolean, true if the role is changed
Function: changes an RC to VC and tells the user.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None:
    Close connection;
    return false;
user.role = "VC";
save user;
Close connection;
show upgrade notification on the user's dashboard;
return true;
```
