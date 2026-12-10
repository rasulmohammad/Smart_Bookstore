# Section 1 notes (paste-ready)

The structure follows Group E's Phase 2 report (College0):
- a short introduction paragraph under "1. Introduction",
- 1.1 with MVC bullets,
- 1.2 with the class diagram,
- 1.3 to 1.7 each with three numbered parts (Bryant's format): Subsystem Overview, Core Responsibilities and Functionalities, and Key Classes and Their Relationships. The content follows Group E's outline (purpose, tools, duties, shared classes and data, class relationships), but the wording follows our Phase 1 SRS.

Each section below has:
- **Image**: the PNG to insert (Insert > Image > Upload from computer).
- **Text to paste**: goes under the heading in the Google Doc.
- **For the team**: items to settle before you submit. Do not paste these.

The class diagrams are generated from one list in `gen_class_diagrams.py`, so class and method names are the same in every image. To change a class, edit that file, run `python3 gen_class_diagrams.py`, and render the `.puml` files again.

---

## 1. Introduction (paragraph above 1.1)

**Text to paste:**

The AI-Enabled Multimodal Smart Bookstore is a standalone desktop application that combines everyday bookstore operations with local AI features. Implemented in Python, it keeps all data in a structured local JSON store and runs every model on the host machine: YOLOv8 for face recognition, a librosa and PyTorch classifier for voice verification, and Ollama for the RAG chat assistant. Access is governed by four roles, Visitor (VS), Registered Customer (RC), VIP Customer (VC), and Super-User (SU), each with its own privileges.

Development is split across five subsystems, one per team member. All five share the same JSON store and two common entities, User and Book, and exchange requests only through the class interfaces defined in the collaboration class diagram (Section 1.2).

---

## 1.1 Overall System Architecture

**Image:** `1.1a-high-level-architecture.png`

**Text to paste:**

The architecture is organized in three layers based on the Model-View-Controller (MVC) design:

- Model: Local JSON files hold all persistent data (users, books, orders, ledger, reviews, censored words, order lists, and the browse log), along with the document folder used by the RAG assistant. A shared JsonStore class manages every read and write. It saves changes to a temporary file before replacing the original, so a crash cannot corrupt stored data.
- View: A single desktop GUI window presents the login, home, catalog, book detail, chat, and SU administration screens. Screens are shown or hidden according to the active user's role.
- Controller: The classes of the five subsystems (Section 1.2) contain all business rules and call the local AI services (YOLOv8, the voice classifier, the image matcher, and Ollama) when a feature requires them.

The entire system operates offline. No component depends on a cloud service or a remote database server.

**For the team:**
- Name the GUI library (Tkinter, PyQt, etc.) in the first sentence of the Introduction when the team decides.
- `1.1-overall-architecture.png` (the detailed version) is no longer recommended. It uses older class names, and Section 1.2 now shows the detail. Group E used text only in 1.1.

---

## 1.2 Collaboration Class Diagram: Full System

**Images (in this order):**
1. `1.2a-accounts-payments.png`: Subsystems 1 and 3
2. `1.2b-catalog-inventory.png`: Subsystems 2 and 5
3. `1.2c-reviews-moderation.png`: Subsystem 4

**Text to paste:**

Because of its size, the collaboration class diagram is presented in three parts, each grouping the subsystems that exchange the most requests. Every class lists its primary methods, and its header color identifies the owning subsystem, as shown in each part's legend. Gray classes belong to a subsystem detailed in a different part and display only the method being invoked. User and Book are shared entities read or updated by several subsystems. Solid arrows represent calls within a subsystem, and dashed arrows represent calls across subsystems.

- Part 1 (Accounts & Payments): Subsystems 1 and 3. Every purchase, deposit, and penalty alters a customer's account, which makes these the most tightly coupled subsystems.
- Part 2 (Catalog, Chat & Inventory): Subsystems 2 and 5. Both operate on the book catalog, and inventory pruning depends on browsing data.
- Part 3 (Reviews & Moderation): Subsystem 4, together with the classes it invokes in Subsystems 1 and 3.

Cross-subsystem interactions:
- Purchase: TransactionService (S3) asks AccountManager (S1) to suspend accounts that fall below zero, and has TierPolicy (S1) evaluate VIP promotion.
- Moderation: ConductEnforcer (S4) directs AccountManager (S1) to record a warning. ReviewService (S4) checks OrderHistory (S3) to determine the weight of a review.
- Recommendation: RecommendationEngine (S2) draws purchase history from OrderHistory (S3).
- RAG chat: RagAssistant (S5) queries FinanceReport (S3), restricted to SU users.
- Inventory: InventoryManager (S5) relies on BrowseTracker (S2) to identify rarely viewed books, and reads the to-order and no-order lists from OrderListPolicy (S4).

---

## 1.3 Biometric Authentication & User Management (Rasul)

**Image:** `1.3-subsystem1-auth.png`

**Text to paste:**

1. Subsystem Overview
The Biometric Authentication & User Management subsystem is the entry point to the Smart Bookstore and the single owner of account state. Implemented in Python, it performs face detection and recognition through the YOLOv8 deep learning framework (ultralytics). Voice verification relies on MFCC features extracted with librosa and passed to a lightweight PyTorch audio classifier. User records persist in the local JSON store, and the trained face and voice models are saved locally, so no biometric data leaves the machine.

2. Core Responsibilities and Functionalities
Its duties cover biometric enrollment for new customers, multimodal login, account suspension and reinstatement, warning tracking, VC demotion, and automatic promotion of an RC to VC.
Other subsystems depend on it for account changes. TransactionService requests suspensions and tier checks after purchases, and ConductEnforcer reports moderation violations. All account information is read from and written to the shared User records.

3. Key Classes and Their Relationships
The subsystem consists of the following classes:
- BiometricAuth: Coordinates login and enrollment. Delegates identification to FaceRecognizer and VoiceClassifier, then confirms through AccountManager that the account is in good standing before opening a session.
- FaceRecognizer: Locates the face in a webcam frame and matches it to an enrolled user. Its model is trained on the samples captured during enrollment. Invoked by BiometricAuth.
- VoiceClassifier: Converts a recorded voice clip into audio features and predicts the speaker. Trained on enrollment samples. Invoked by BiometricAuth.
- AccountManager: Enforces account state rules, including status checks, suspension, reinstatement, warning counts, and VC demotion. Serves requests from BiometricAuth, TransactionService, and ConductEnforcer.
- TierPolicy: Applies the VIP promotion rule (more than 3 purchases or more than $200 in total spending). Evaluated by TransactionService after every completed purchase.

**For the team:**
- The project description says log in with face **and/or** voice. UC-01 requires **both**. The design supports either. Pick one rule and state it.
- UC-03 allows reinstatement at balance ≥ $0. The project description says the account must have **positive** money. Decide if $0 is enough.

---

## 1.4 Catalog Search & Recommendation (Thierno)

**Image:** `1.4-subsystem2-catalog.png`

**Text to paste:**

1. Subsystem Overview
The Catalog Search & Recommendation subsystem governs how customers discover books in the Smart Bookstore. Implemented in Python, it supports text-based filtering over the book catalog as well as image-based search, where a local vision model converts an uploaded picture into a feature vector for comparison against cover art and internal figures. Book metadata and browsing activity persist in the local JSON store.

2. Core Responsibilities and Functionalities
Its duties cover the role-aware top-3 display on the home page, filtering by category, author, and publication year, keyword search, and image search. Every book view is logged, so recommendations and inventory decisions reflect real browsing behavior.
Purchase records come from OrderHistory in the transaction subsystem, and the browsing log is supplied to InventoryManager for pruning decisions. Book data is read from the shared Book records.

3. Key Classes and Their Relationships
The subsystem consists of the following classes:
- RecommendationEngine: Generates the top-3 list. Visitors and the SU see site-wide popular titles, while RC and VC users receive picks based on their own purchase and browsing history. Draws on BrowseTracker and OrderHistory, and reverts to the site-wide list for users with no history.
- SearchService: Processes catalog filtering by category, author, or year, along with keyword queries. Forwards image queries to ImageMatcher.
- ImageMatcher: Encodes an image as a feature vector and ranks books by visual similarity. Serves SearchService.
- BrowseTracker: Logs each book view and reports per-user history and the least-viewed titles. Supplies data to RecommendationEngine and InventoryManager.

**For the team:**
- The project description says image search works on the cover **or internal figures**. UC-06 mentions only covers. The image index can hold both.
- Name the vision model ImageMatcher uses (for example a CLIP model or a pretrained CNN) in the paragraph.

---

## 1.5 Transaction, Deposit & Financial Processing (Dair)

**Image:** `1.5-subsystem3-transactions.png`

**Text to paste:**

1. Subsystem Overview
The Transaction, Deposit & Financial Processing subsystem manages every movement of money within the Smart Bookstore. Implemented in Python, it records each order and each balance change in the local JSON store, which gives the system a complete record for financial reporting.

2. Core Responsibilities and Functionalities
Its duties cover book purchases with balance deduction, the 10% VC discount, the $1 overdraft penalty, fund deposits, and the SU-only financial summary.
After a purchase, it notifies the account subsystem through AccountManager and TierPolicy. Its order records feed RecommendationEngine and ReviewService, and its financial totals are available to RagAssistant for SU queries. Account balances and book stock are updated in the shared User and Book records.

3. Key Classes and Their Relationships
The subsystem consists of the following classes:
- TransactionService: Carries out the full purchase flow. Applies the VC discount, assesses the $1 penalty when the price exceeds the balance, adjusts balance and stock, and records the order. Requests a suspension from AccountManager when the balance goes negative, and asks TierPolicy to evaluate a VIP upgrade.
- DepositService: Validates that a deposit is a positive amount, credits it to the customer's balance, and logs it in the Ledger.
- OrderHistory: Maintains the record of all completed orders and confirms whether a customer purchased a given book. Written by TransactionService and queried by FinanceReport, RecommendationEngine, and ReviewService.
- Ledger: Keeps an entry for every purchase, deposit, and penalty. Written by TransactionService and DepositService, and read by FinanceReport.
- FinanceReport: Compiles revenue and penalty totals from the Ledger and OrderHistory. Queried by RagAssistant when the SU asks a financial question.

**For the team:**
- The project description says a purchase that costs more than the balance gets a $1 fine. It does not say if the purchase still goes through. UC-07 completes the purchase and makes the balance negative. Confirm this, because it decides whether TransactionService saves the order.

---

## 1.6 Content Moderation & Community Reviews (Bryant)

**Image:** `1.6-subsystem4-moderation.png`

**Text to paste:**

1. Subsystem Overview
The Content Moderation & Community Reviews subsystem oversees book reviews and customer conduct in the Smart Bookstore. Implemented in Python, it stores reviews, the censored word glossary, and the book order lists in the local JSON store.

2. Core Responsibilities and Functionalities
Its duties cover review submission with 1 to 5 star ratings, real-time scanning of comments against the censored word glossary, masking of flagged words with asterisks (*), and placement of books on the to-order or no-order list based on their ratings.
Purchase verification comes from OrderHistory, violations are reported to AccountManager, and the order lists are made available to InventoryManager. Book, account, and glossary data are read from the shared records.

3. Key Classes and Their Relationships
The subsystem consists of the following classes:
- ReviewService: Accepts and validates reviews, then recalculates each book's weighted average rating, giving more weight to verified buyers. Passes comment text to ModerationFilter, confirms purchases through OrderHistory, and notifies ConductEnforcer and OrderListPolicy.
- ModerationFilter: Detects, counts, and masks censored words in review text. Pulls the current glossary from TabooWordManager.
- TabooWordManager: Gives the SU control over the censored word glossary, including adding and removing words. Supplies the glossary to ModerationFilter.
- ConductEnforcer: Reacts to blocked reviews by instructing AccountManager to record a warning against the author.
- OrderListPolicy: Applies the rating thresholds that decide whether a book belongs on the to-order list or the no-order list. Refreshed by ReviewService after each new review, and consulted by InventoryManager.

**For the team (the SRS and the project description disagree here):**
- **Block limit:** the description blocks a comment with **more than 3** taboo words (4 or more). UC-10 blocks at **3 or more**.
- **Who gets a warning:** the description warns only the author of a **blocked** comment. UC-10 also warns for 0 to 2 masked words.
- **VC penalty:** the description says an RC with more than 2 warnings is suspended and "a VC will be demoted". UC-10 demotes a VC after one blocked comment.
- **Who can review:** the description says **any user** can comment, and buyers get a higher weight. UC-09 allows only buyers.
- The to-order and no-order lists are in the project description but not in the SRS. OrderListPolicy covers them.

---

## 1.7 RAG Intelligence & Inventory Administration (Rosina)

**Image:** `1.7-subsystem5-rag-inventory.png`

**Text to paste:**

1. Subsystem Overview
The RAG Intelligence & Inventory Administration subsystem powers the in-app chat assistant and the SU's catalog management tools. Implemented in Python, the assistant uses retrieval-augmented generation (RAG). Store and team documents are embedded through a locally hosted Ollama model and kept in a local vector index, so every query is answered without cloud API dependencies. Book and account data persist in the local JSON store.

2. Core Responsibilities and Functionalities
Its duties cover answering customer questions with role-based context, labeling each response as "answered via RAG" when it comes from local documents or "answered via LLM" when the local model answers on its own, and restricting financial data to the SU. On the inventory side, it lets the SU add and remove books and automatically prunes titles that see little interest.
Financial answers are sourced from FinanceReport, browsing data from BrowseTracker, and order list status from OrderListPolicy. User roles are read from the shared User records, and catalog changes are written to the shared Book records.

3. Key Classes and Their Relationships
The subsystem consists of the following classes:
- RagAssistant: Accepts the user's question, verifies permissions through AccessPolicy, retrieves supporting passages from VectorIndex, and has OllamaClient compose the response. Tags each response with its source, and consults FinanceReport only for SU financial queries.
- AccessPolicy: Maps the user's role to the information the assistant may reveal, reserving financial reports for the SU. Consulted by RagAssistant before any retrieval.
- VectorIndex: Holds document embeddings and returns the most relevant passages with a similarity score. Relies on OllamaClient to generate embeddings.
- OllamaClient: Provides the connection to the local Ollama server for embedding and text generation. Shared by RagAssistant and VectorIndex.
- InventoryManager: Validates required fields and a positive price before adding a book, removes books on SU request, and prunes rarely viewed titles. Draws on BrowseTracker for view counts and on OrderListPolicy for list status.

**For the team:**
- The project description says answers get **more** detail from VS to RC to VC to SU. UC-12 only separates SU from the others. Define what each of the four roles can see.

---

## 1.8 Achievement Badges (creative feature)

**Image:** `1.8-badges.png`

**Text to paste:**

1. Subsystem Overview
Achievement Badges is the creative feature of the store. Members and VIP customers collect 14 badges for the way they buy, browse and review books. A Badges tab shows earned badges in color and locked badges in grey with their progress, and a short pop-up announces each new badge.

2. Core Responsibilities and Functionalities
The feature computes progress from data the store already keeps: orders, books, reviews, browsing history and the user's role. It saves only the award and the date it was earned, so an earned badge stays earned. A command line tool removes a badge for testing and demonstrations.

3. Key Classes and Their Relationships
- BadgeController: Takes the user from the signed-in session and serves the badge list and images to the window.
- BadgeService: Checks each badge rule, using OrderHistory and BrowseTracker, and records new awards in badge_awards.json.

---

## 2.1 Subsystem 1 Use Cases (Rasul)

**Text to paste:** see the chat reply of 2026-11-24 (UC-01 to UC-04, in Bryant's Actor / Normal Scenario / Exceptional Scenario format).

**For the team:**
- Decided 2026-11-24: a demotion (VC to RC) blocks re-promotion for now. The User record needs a `demoted` flag. This may be made less strict later.
- UC-03 uses a positive balance (> $0) to match the project description. The Phase 1 SRS said >= $0.

---

# Corrections to the Google Doc ("Jie Wei Report 2")

Found by reading the doc and comparing it with Group E's report:

1. **Stray "T" characters** under the 1.2, 1.5, 1.6, and 1.7 headings. Delete them.
2. **Heading 1.3** says "Biometric **Authorization**". The TOC and SRS say "Authentication". Change the heading.
3. **Revision history** date "11/17" has no year. Use "11/17/2026", the same as the first row.
4. **Heading 4** says "psuedo-code". Change to "pseudo-code".
5. **Placeholders still in the doc:** "[include E/R Diagram for the whole system]", "[explain the E/R diagram for this system]" (3.1), and "[INPUT FEATURE CHOSEN TOO]" (5.7). Group E submitted their PDF with "[TEAM: Insert the overall collaboration/class diagram here ...]" still in 1.2. Search for "[" before you export.
6. **"1. Introduction"** has no text before 1.1. Group E has a paragraph there. Use the Introduction text above.
7. **Library names per subsystem:** Group E names the libraries each subsystem uses (Flask, sqlite3, APScheduler, pandas, ChromaDB). The paragraphs above name YOLOv8, librosa, PyTorch, and Ollama. Add the GUI library and the image search model when the team decides.
