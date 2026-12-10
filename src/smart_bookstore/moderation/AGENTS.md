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

Controller (`pywebview.api.moderation`): `submit_review`, `get_reviews`, `get_taboo_words`,
`add_taboo_word`, `remove_taboo_word`, and `overview()` for the SU screen.

## Files

| File | What it is |
|---|---|
| `controller.py` | `ModerationController`. Takes the reviewer and the SU check from S1's session |
| `review_form.py` | `REVIEW_FORM_HTML`: the review list and form inside the book details dialog |
| `view.py` | `MODERATION_HTML`: the SU Moderation screen (taboo words, order lists, latest and blocked reviews) |

Data files: `reviews.json`, `taboo_words.json`, `order_list.json`. Every class reads its file
on each call, so a change made elsewhere (a new taboo word, the seed script) applies at once.

## Rules in the code

- **Who reviews:** members (RC) and VIPs (VC), signed in. Not visitors, not the SU.
- **Masking:** 1 to 3 taboo words. Each word is replaced by one `*` per letter.
- **Blocking:** more than 3 taboo words (`BLOCK_LIMIT`). The review is saved with
  `comment: null` and `blocked: true`, shown only on the SU screen, and the writer gets one
  warning through `AccountManager.add_warning` (a VC is demoted, an RC past 2 warnings is
  suspended).
- **Average:** a verified buyer's rating counts twice (`BUYER_WEIGHT`). Blocked reviews do
  not count.
- **Order lists:** a book with more than 3 published reviews goes on the to-order list above
  an average of 4, and on the no-order list below 2.
- **Taboo words:** SU only. Letter case is ignored when matching, adding and removing.
  Matching works for words that start or end with a symbol, such as `a$$`.
