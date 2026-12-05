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

## Open decisions (issues labeled `decision`)

- **RAG roles:** the description says answers get more detailed from VS to RC to VC to SU;
  UC-12 only separates SU from the rest. Define what each role sees.
