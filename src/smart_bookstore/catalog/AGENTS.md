# S2: Catalog Search & Recommendation (Thierno)

Owner: Thierno. Folder: `src/smart_bookstore/catalog`. See the repo root `AGENTS.md` for the
shared rules and the cross-subsystem calls. Use these exact class and method names.

## Classes and methods

| Class | Methods |
|---|---|
| CatalogController | `top_picks(user)`, `categories()`, `search(text, category, author, year, image_data)`, `open_book(book_id)` |
| RecommendationEngine | `get_top3(user)`, `global_top3()`, `personal_top3(user_id)` |
| SearchService | `browse(category, author, year)`, `search_keywords(text, category, author, year)`, `search_image(image, text, category, author, year, k)` |
| ImageMatcher | `embed_image(image)`, `find_similar(vector, k, books)` |
| BrowseTracker | `log_view(user_id, book_id)`, `get_history(user_id)`, `least_viewed(n)` |

## Image search

UC-06 covers book covers and internal figures. Use the book's `cover_path` and
the registered `image_index.json` rows. The matcher computes and caches vectors
in memory for the current files. See the README for the local checkpoint setup.
