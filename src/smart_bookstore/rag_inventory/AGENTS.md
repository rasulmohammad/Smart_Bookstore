# S5: RAG Intelligence & Inventory Administration (Rosina)

Owner: Rosina. Folder: `src/smart_bookstore/rag_inventory`. See the repo root `AGENTS.md`
for the shared rules and the cross-subsystem calls. Use these exact class and method names.

## Classes and methods

| Class | Methods |
|---|---|
| RagAssistant | `handle_query(user, text)`, `is_local_question(text)`, `label_source(answer)` |
| AccessPolicy | `get_access_level(role)`, `is_allowed(role, topic)` |
| VectorIndex | `build_index(docs)`, `search(query, k)` |
| OllamaClient | `embed(text)`, `generate(prompt)` |
| InventoryManager | `add_book(fields)`, `remove_book(book_id)`, `auto_prune(n)`, `validate_fields(fields)` |

Optional extras beyond the class diagram (keyword arguments and helpers, so the calls
above still work as written):
- `VectorIndex.search(query, k, *, max_level)` and `is_local_question(text, *, max_level)`
  limit results to documents the role may see. `VectorIndex.match_keywords` is the offline
  search; `document_count` feeds the status line.
- `InventoryManager(store, browse_tracker, get_to_order, performed_by, min_prune_age_days)`:
  the SU's ID is given once, when the manager is created. `remove_book(book_id, *, action)`
  logs "remove" or "prune".
- `OllamaClient.is_available()` checks the server and both models.

## Files

| File | What it is |
|---|---|
| `controller.py` | `RagController`, mounted as `pywebview.api.rag` in `app_api.py` |
| `view.py` | `RAG_HTML`: Assistant and Inventory screens, mounted in `__main__.py` |
| `rag_assistant.py`, `vector_index.py`, `ollama_client.py` | Chat assistant (UC-12) |
| `access_policy.py` | Role levels |
| `inventory_manager.py` | Inventory (UC-13) |

Data files (through `JsonStore`): `documents.json`, `vector_index.json`, `inventory_log.json`.
Source documents: `documents/<level>/*.md` at the repo root (see `documents/README.md`).

## Rules in the code

- **Roles:** VS sees `public` documents, RC adds `customer`, VC adds `vip`, SU sees all,
  including financial answers. A role comes from `users.json`, never from the page.
- **Labels:** "answered via RAG" (store documents or FinanceReport), "answered via LLM"
  (model alone), or "offline: closest store document" (Ollama not running).
- **Relevance:** a passage counts when its similarity is at least `MIN_SCORE` (0.55,
  measured on our documents) and the model does not reply `NO_ANSWER`.
- **Removing a book** sets `is_active` to false. Auto-prune skips to-order books and books
  added in the last 30 days, and removes nothing until the SU confirms.

## Local setup

Install [Ollama](https://ollama.com/download), then pull the two models once:

```sh
ollama pull nomic-embed-text
ollama pull llama3.2:3b
```

Tests use a fake Ollama and do not need it.

**Developer role switch.** Start the app with `SMART_BOOKSTORE_DEV=1` to get a "Test as"
dropdown on the Assistant page (PowerShell: `$env:SMART_BOOKSTORE_DEV=1` first). It changes
the signed-in user's role for this subsystem only, in memory: the rest of the app and
`users.json` keep the real role. Without the variable the switch is refused.

## Open decisions (issues labeled `decision`)

- **RAG roles:** the four levels above are implemented. The team still has to confirm them;
  the section 3 data table lists only `public` or `SU` for `Document.access_level`.
- **Book questions:** the assistant does not read the catalog, so "Do you have Dune?" is
  answered via LLM with a pointer to Browse. Reading the catalog would need a new
  cross-subsystem call to S2's `SearchService` in the root `AGENTS.md`.
