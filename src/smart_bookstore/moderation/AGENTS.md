# S4: Content Moderation & Community Reviews (Bryant)

Owner: Bryant. Folder: `src/smart_bookstore/moderation`. See the repo root `AGENTS.md` for
the shared rules and the cross-subsystem calls. Use these exact class and method names.

## Classes and methods

| Class | Methods |
|---|---|
| ReviewService | `submit_review(user, book, stars, text)`, `get_reviews(book_id)`, `weighted_average(book_id)` |
| ModerationFilter | `scan_text(text)`, `count_taboo(text)`, `mask_words(text)` |
| TabooWordManager | `get_taboo_words()`, `add_word(word)`, `remove_word(word)` |
| ConductEnforcer | `on_blocked(user)` |
| OrderListPolicy | `evaluate_book(book_id)`, `get_to_order()`, `get_no_order()` |

## Open decisions (issues labeled `decision`)

- **Moderation:** block limit (more than 3 taboo words vs 3 or more), who gets a warning,
  VC penalty timing, and whether any user or only buyers can review.
