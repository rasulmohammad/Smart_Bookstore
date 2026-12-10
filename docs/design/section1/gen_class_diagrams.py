"""Generate the section 1.2-1.7 class diagrams (.puml) from one class list.

Style follows Group E's Phase 2 report: colored header per subsystem,
"+ method()" lists, verb labels on arrows, shared <<entity>> boxes,
and classes owned by another subsystem shown as <<subsystem>>.

Run: python3 gen_class_diagrams.py   (writes the .puml files next to this script)
"""

from pathlib import Path

OUT = Path(__file__).parent

SUBSYSTEMS = {
    "S1": ("Biometric Auth & User Management (Rasul)", "#1E88E5", "#E3F2FD"),
    "S2": ("Catalog Search & Recommendation (Thierno)", "#43A047", "#E8F5E9"),
    "S3": ("Transaction, Deposit & Financial Processing (Dair)", "#F9A825", "#FFF8E1"),
    "S4": ("Content Moderation & Community Reviews (Bryant)", "#8E24AA", "#F3E5F5"),
    "S5": ("RAG Intelligence & Inventory Administration (Rosina)", "#00897B", "#E0F2F1"),
}

ENTITIES = {
    "User": ["user_id", "name", "role", "status", "balance", "warnings"],
    "Book": ["book_id", "title", "author", "category", "price", "stock", "avg_rating"],
}

CLASSES = {
    # ---- S1 Rasul ----
    "BiometricAuth": (
        "S1",
        ["login(face_image, voice_clip)", "enroll_user(user_id, samples)", "create_session(user)"],
    ),
    "FaceRecognizer": ("S1", ["detect_face(image)", "identify_face(face)", "train_model(samples)"]),
    "VoiceClassifier": (
        "S1",
        ["extract_features(audio)", "identify_speaker(audio)", "train_model(samples)"],
    ),
    "AccountManager": (
        "S1",
        [
            "check_status(user_id)",
            "suspend_user(user_id, reason)",
            "reinstate_user(user_id, by_user_id)",
            "add_warning(user_id)",
            "demote_user(user_id)",
        ],
    ),
    "TierPolicy": ("S1", ["check_upgrade(user_id)", "promote_to_vip(user_id)"]),
    # ---- S2 Thierno ----
    "CatalogController": (
        "S2",
        [
            "top_picks(user)",
            "categories()",
            "search(text, category, author, year, image_data)",
            "open_book(book_id)",
        ],
    ),
    "RecommendationEngine": ("S2", ["get_top3(user)", "global_top3()", "personal_top3(user_id)"]),
    "SearchService": (
        "S2",
        [
            "browse(category, author, year)",
            "search_keywords(text, category, author, year)",
            "search_image(image, text, category, author, year, k)",
        ],
    ),
    "ImageMatcher": ("S2", ["embed_image(image)", "find_similar(vector, k, books)"]),
    "BrowseTracker": (
        "S2",
        ["log_view(user_id, book_id)", "get_history(user_id)", "least_viewed(n)"],
    ),
    # ---- S3 Dair ----
    "TransactionService": (
        "S3",
        ["purchase_book(user, book)", "apply_discount(user, price)", "apply_overdraft_fine(user)"],
    ),
    "DepositService": ("S3", ["deposit(user, amount)", "validate_amount(amount)"]),
    "OrderHistory": (
        "S3",
        ["add_order(order)", "get_orders(user_id)", "has_purchased(user_id, book_id)"],
    ),
    "Ledger": ("S3", ["record_entry(user_id, type, amount)", "get_entries(period)"]),
    "FinanceReport": ("S3", ["build_summary(period)", "total_revenue()", "total_fines()"]),
    # ---- S4 Bryant ----
    "ReviewService": (
        "S4",
        [
            "submit_review(user, book, stars, text)",
            "get_reviews(book_id)",
            "weighted_average(book_id)",
        ],
    ),
    "ModerationFilter": ("S4", ["scan_text(text)", "count_taboo(text)", "mask_words(text)"]),
    "TabooWordManager": ("S4", ["get_taboo_words()", "add_word(word)", "remove_word(word)"]),
    "ConductEnforcer": ("S4", ["on_blocked(user)"]),
    "OrderListPolicy": ("S4", ["evaluate_book(book_id)", "get_to_order()", "get_no_order()"]),
    # ---- S5 Rosina ----
    "RagAssistant": (
        "S5",
        ["handle_query(user, text)", "is_local_question(text)", "label_source(answer)"],
    ),
    "AccessPolicy": ("S5", ["get_access_level(role)", "is_allowed(role, topic)"]),
    "VectorIndex": ("S5", ["build_index(docs)", "search(query, k)"]),
    "OllamaClient": ("S5", ["embed(text)", "generate(prompt)"]),
    "InventoryManager": (
        "S5",
        ["add_book(fields)", "remove_book(book_id)", "auto_prune(n)", "validate_fields(fields)"],
    ),
}

# (source, target, label[, source method, target method]).
# The two methods are given only for links between subsystems; they are what
# the gray <<subsystem>> box shows in the other subsystem's diagram.
# Entities are targets only.
LINKS = [
    # S1
    ("BiometricAuth", "FaceRecognizer", "uses"),
    ("BiometricAuth", "VoiceClassifier", "uses"),
    ("BiometricAuth", "AccountManager", "calls"),
    ("BiometricAuth", "User", "reads"),
    ("AccountManager", "User", "updates"),
    ("TierPolicy", "User", "updates"),
    # S2
    ("CatalogController", "SearchService", "searches"),
    ("CatalogController", "BrowseTracker", "records views"),
    ("CatalogController", "RecommendationEngine", "gets top picks"),
    ("RecommendationEngine", "BrowseTracker", "uses"),
    (
        "RecommendationEngine",
        "OrderHistory",
        "reads",
        "personal_top3(user_id)",
        "get_orders(user_id)",
    ),
    ("RecommendationEngine", "Book", "reads"),
    ("SearchService", "ImageMatcher", "calls"),
    ("SearchService", "Book", "reads"),
    # S3
    ("TransactionService", "OrderHistory", "uses"),
    ("TransactionService", "Ledger", "uses"),
    ("TransactionService", "User", "updates"),
    ("TransactionService", "Book", "updates"),
    (
        "TransactionService",
        "AccountManager",
        "calls",
        "purchase_book(user, book)",
        "suspend_user(user_id, reason)",
    ),
    (
        "TransactionService",
        "TierPolicy",
        "triggers",
        "purchase_book(user, book)",
        "check_upgrade(user_id)",
    ),
    ("DepositService", "Ledger", "uses"),
    ("DepositService", "User", "updates"),
    ("FinanceReport", "Ledger", "reads"),
    ("FinanceReport", "OrderHistory", "reads"),
    # S4
    ("ReviewService", "ModerationFilter", "uses"),
    ("ReviewService", "ConductEnforcer", "triggers"),
    ("ReviewService", "OrderListPolicy", "triggers"),
    (
        "ReviewService",
        "OrderHistory",
        "calls",
        "submit_review(user, book, stars, text)",
        "has_purchased(user_id, book_id)",
    ),
    ("ReviewService", "Book", "updates"),
    ("ModerationFilter", "TabooWordManager", "reads"),
    ("ConductEnforcer", "AccountManager", "calls", "on_blocked(user)", "add_warning(user_id)"),
    # S5
    ("RagAssistant", "AccessPolicy", "depends on"),
    ("AccessPolicy", "User", "reads"),
    ("RagAssistant", "VectorIndex", "calls"),
    ("RagAssistant", "OllamaClient", "calls"),
    ("RagAssistant", "FinanceReport", "calls", "handle_query(user, text)", "build_summary(period)"),
    ("VectorIndex", "OllamaClient", "uses"),
    ("InventoryManager", "Book", "updates"),
    ("InventoryManager", "BrowseTracker", "uses", "auto_prune(n)", "least_viewed(n)"),
    ("InventoryManager", "OrderListPolicy", "reads", "auto_prune(n)", "get_to_order()"),
]


def header(dpi, extra=""):
    lines = [
        "@startuml",
        f"skinparam dpi {dpi}",
        "skinparam shadowing false",
        "skinparam classAttributeIconSize 0",
        "skinparam defaultFontName Arial",
        "skinparam defaultFontSize 12",
        "skinparam nodesep 50",
        "skinparam ranksep 65",
        "skinparam ArrowColor #2F4F8F",
        "skinparam ArrowFontColor #2F4F8F",
        "skinparam ArrowFontStyle italic",
        "skinparam ArrowFontSize 11",
        "skinparam class {",
        "  BorderColor #2F4F8F",
        "  StereotypeFontColor #FFFFFF",
        "}",
        "skinparam class<<entity>> {",
        "  BorderColor #A0522D",
        "  BackgroundColor #FDE9D9",
        "  HeaderBackgroundColor #B85C1E",
        "}",
        "skinparam class<<subsystem>> {",
        "  BorderColor #757575",
        "  BackgroundColor #F5F5F5",
        "  HeaderBackgroundColor #9E9E9E",
        "}",
    ]
    for key, (_, head, body) in SUBSYSTEMS.items():
        lines += [
            f"skinparam class<<{key}>> {{",
            f"  BackgroundColor {body}",
            f"  HeaderBackgroundColor {head}",
            "}",
        ]
    lines += ["hide circle", "hide empty members"]
    lines += [f"hide <<{k}>> stereotype" for k in SUBSYSTEMS]
    if extra:
        lines.append(extra)
    return lines


def class_block(name, stereo, methods):
    out = [f"class {name} <<{stereo}>> {{"]
    out += [f"  + {m}" for m in methods]
    out.append("}")
    return out


def entity_block(name):
    out = [f"class {name} <<entity>> {{"]
    out += [f"  - {a}" for a in ENTITIES[name]]
    out.append("}")
    return out


def subsystem_diagram(keys, title=None, ltr=False):
    """One image with the full classes of the given subsystems.

    Classes of other subsystems that are called appear as gray <<subsystem>>
    boxes with only the methods used here.
    """
    keys = [keys] if isinstance(keys, str) else keys
    own = {n for n, (s, _) in CLASSES.items() if s in keys}
    links = [l for l in LINKS if l[0] in own or l[1] in own]
    names = {n for l in links for n in l[:2]} | own
    # ltr puts callers in one column and callees in the next. Use it for
    # diagrams that are too wide to read at Google Docs page width.
    lines = header(140, "left to right direction" if ltr else "")
    if title:
        lines.append(f"title {title}")
    for n in CLASSES:
        if n in own:
            lines += class_block(n, CLASSES[n][0], CLASSES[n][1])
    used = {}
    for l in links:
        if len(l) == 5:
            used.setdefault(l[0], []).append(l[3])
            used.setdefault(l[1], []).append(l[4])
    for n in CLASSES:
        if n in names and n not in own:
            # other subsystem: show only the methods involved in this diagram
            lines += class_block(n, "subsystem", list(dict.fromkeys(used[n])))
    for e in ENTITIES:
        if e in names:
            lines += entity_block(e)
    for src, dst, label, *_ in links:
        same = dst in ENTITIES or CLASSES[src][0] == CLASSES[dst][0]
        lines.append(f"{src} {'-->' if same else '..>'} {dst} : {label}")
    if len(keys) > 1 or title:
        lines += ["legend bottom", "  |= Color |= Subsystem |"]
        for key in keys:
            name, head, _ = SUBSYSTEMS[key]
            lines.append(f"  |<{head}>        | {key} {name} |")
        lines += [
            "  |<#9E9E9E>        | Class from another subsystem |",
            "  |<#B85C1E>        | Shared entity |",
            "  Solid arrow: inside one subsystem.  Dashed arrow: between subsystems.",
            "endlegend",
        ]
    lines.append("@enduml")
    return "\n".join(lines) + "\n"


# Section 1.2 is split into three images. Each subsystem appears in full once.
GROUPS = {
    "1.2a-accounts-payments.puml": (["S1", "S3"], "1.2a  Accounts & Payments (S1 + S3)", True),
    "1.2b-catalog-inventory.puml": (
        ["S2", "S5"],
        "1.2b  Catalog, Chat & Inventory (S2 + S5)",
        True,
    ),
    "1.2c-reviews-moderation.puml": (["S4"], "1.2c  Reviews & Moderation (S4)", False),
}


# key: (file, left-to-right layout)
FILES = {
    "S1": ("1.3-subsystem1-auth.puml", False),
    "S2": ("1.4-subsystem2-catalog.puml", False),
    "S3": ("1.5-subsystem3-transactions.puml", True),
    "S4": ("1.6-subsystem4-moderation.puml", False),
    "S5": ("1.7-subsystem5-rag-inventory.puml", True),
}

if __name__ == "__main__":
    for key, (fname, ltr) in FILES.items():
        (OUT / fname).write_text(subsystem_diagram(key, ltr=ltr))
    for fname, (keys, title, ltr) in GROUPS.items():
        (OUT / fname).write_text(subsystem_diagram(keys, title, ltr))
    print("wrote", len(FILES) + len(GROUPS), "files")
