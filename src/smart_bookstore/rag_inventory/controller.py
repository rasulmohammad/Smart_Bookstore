"""S5 controller: the chat assistant and the Super-User's Inventory page.

Mounted on the app-wide bridge as `pywebview.api.rag` (see `smart_bookstore.app_api`). Every
method returns a JSON-serializable dict with an `ok` boolean, plus `error` on failure.

The user is never taken from the page. `current_user_id` asks S1's session, and the role is
then read from users.json, so a page cannot claim to be the Super-User and a promotion or
demotion applies at once. No session means a visitor (VS).

Developer mode (start the app with the environment variable SMART_BOOKSTORE_DEV=1) adds a
"Test as" role switch for the signed-in user. It changes the role only for this subsystem
(the assistant and the Inventory page), only in memory, and never writes users.json. Without
the variable, `set_test_role` refuses, so a customer cannot make themselves Super-User.
"""

import os
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from smart_bookstore.catalog.browse_tracker import BrowseTracker
from smart_bookstore.rag_inventory.access_policy import AccessPolicy
from smart_bookstore.rag_inventory.inventory_manager import InventoryManager
from smart_bookstore.rag_inventory.ollama_client import OllamaClient, OllamaUnavailable
from smart_bookstore.rag_inventory.rag_assistant import RagAssistant
from smart_bookstore.rag_inventory.vector_index import VectorIndex, load_documents
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.finance_report import FinanceReport
from smart_bookstore.transactions.ledger import Ledger

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATA_DIR = _REPO_ROOT / "data"
_DOCUMENTS_DIR = _REPO_ROOT / "documents"
MAX_QUESTION_CHARS = 1000
MAX_PRUNE = 50
DEV_MODE_VARIABLE = "SMART_BOOKSTORE_DEV"
TEST_ROLES = ("VS", "RC", "VC", "SU")

Result = dict[str, Any]


def _fail(message: str) -> Result:
    return {"ok": False, "error": message}


def _read_to_order() -> list[int]:
    # Imported here: importing S4's package creates its data files, which tests must avoid.
    from smart_bookstore.moderation.order_list_policy import OrderListPolicy

    return OrderListPolicy().get_to_order()


class RagController:
    """Serve `pywebview.api.rag.*`."""

    def __init__(
        self,
        *,
        store: JsonStore | None = None,
        current_user_id: Callable[[], int | None] | None = None,
        ollama: OllamaClient | None = None,
        documents_dir: str | Path | None = None,
        get_to_order: Callable[[], Iterable[int]] = _read_to_order,
        dev_mode: bool | None = None,
    ) -> None:
        self._store = JsonStore(_DATA_DIR) if store is None else store
        self._current_user_id = current_user_id
        self._ollama = OllamaClient() if ollama is None else ollama
        self._documents_dir = _DOCUMENTS_DIR if documents_dir is None else Path(documents_dir)
        self._get_to_order = get_to_order
        self._index = VectorIndex(self._store, self._ollama)
        self._assistant = RagAssistant(
            AccessPolicy(),
            self._index,
            self._ollama,
            FinanceReport(Ledger(self._store)).build_summary,
        )
        # One question at a time: each one may rebuild the index and keep Ollama busy.
        self._ask_lock = threading.Lock()
        if dev_mode is None:
            dev_mode = os.environ.get(DEV_MODE_VARIABLE, "") not in ("", "0")
        self._dev_mode = dev_mode
        # (user_id, role): the "Test as" role, kept only for the user who chose it.
        self._test_role: tuple[int, str] | None = None

    # ---- chat assistant (UC-12) ----

    def status(self) -> Result:
        """Report whether Ollama is ready and how many documents are indexed."""
        return {
            "ok": True,
            "online": self._ollama.is_available(),
            "documents": self._index.document_count(),
        }

    def ask(self, text: str) -> Result:
        """Answer a question for the signed-in user, or for a visitor."""
        if not isinstance(text, str) or not text.strip():
            return _fail("Type a question first.")
        if len(text) > MAX_QUESTION_CHARS:
            return _fail(f"Keep your question under {MAX_QUESTION_CHARS} characters.")
        user = self._current_user() or {"role": "VS"}
        with self._ask_lock:
            try:
                # Picks up added, changed or deleted documents. Unchanged ones are not
                # embedded again, so this is quick when nothing changed.
                self._index.build_index(load_documents(self._documents_dir))
            except OllamaUnavailable:
                pass  # answer offline from the last index
            result = self._assistant.handle_query(user, text)
        return {"ok": True, **result}

    # ---- developer mode: "Test as" role switch ----

    def dev_options(self) -> Result:
        """Report whether the role switch is on, and the signed-in user's real and test roles."""
        if not self._dev_mode:
            return {"ok": True, "enabled": False}
        real = self._real_user()
        test = self._current_user()
        return {
            "ok": True,
            "enabled": real is not None,
            "real_role": real["role"] if real else None,
            "role": test["role"] if test else None,
        }

    def set_test_role(self, role: str | None) -> Result:
        """Use `role` for the signed-in user in this subsystem. None goes back to the real role."""
        if not self._dev_mode:
            return _fail("The role switch is only available in developer mode.")
        real = self._real_user()
        if real is None:
            return _fail("Sign in first.")
        if role is None or role == real["role"]:
            self._test_role = None
        elif role in TEST_ROLES:
            self._test_role = (real["user_id"], role)
        else:
            return _fail("Choose Visitor, Customer, VIP or Admin.")
        return self.dev_options()

    # ---- Inventory page (UC-13), Super-User only ----

    def list_books(self) -> Result:
        """Return the active books, newest first."""
        if self._super_user_id() is None:
            return _fail("Only the administrator can manage inventory.")
        books = [b for b in self._store.read("books", default=[]) if b.get("is_active", True)]
        return {"ok": True, "books": sorted(books, key=lambda b: -b["book_id"])}

    def add_book(self, fields: dict) -> Result:
        """Add a book, or add stock to an existing one when `add_to_existing` is True."""
        manager = self._manager()
        if manager is None:
            return _fail("Only the administrator can manage inventory.")
        if not isinstance(fields, dict):
            return _fail("Fill in the book details.")
        result = manager.add_book(fields)
        if not result["ok"]:
            return {"ok": False, "error": " ".join(result["errors"]), **result}
        return {**result}

    def remove_book(self, book_id: int) -> Result:
        """Hide a book from the catalog. Its record is kept."""
        manager = self._manager()
        if manager is None:
            return _fail("Only the administrator can manage inventory.")
        if type(book_id) is not int or not manager.remove_book(book_id):
            return _fail("That book is not in the catalog.")
        return {"ok": True}

    def suggest_prune(self, n: int) -> Result:
        """Return up to `n` books the SU could prune. Nothing is removed."""
        manager = self._manager()
        if manager is None:
            return _fail("Only the administrator can manage inventory.")
        if type(n) is not int or not 1 <= n <= MAX_PRUNE:
            return _fail(f"Choose between 1 and {MAX_PRUNE} books.")
        ids = manager.auto_prune(n)
        books = {b["book_id"]: b for b in self._store.read("books", default=[])}
        return {"ok": True, "books": [books[i] for i in ids if i in books]}

    def prune(self, n: int, book_ids: list[int]) -> Result:
        """Remove the confirmed books, if they are still among the `n` suggestions.

        Suggestions are checked again, so this cannot remove a book that was never
        suggested, or one that was added to the to-order list in the meantime.
        """
        manager = self._manager()
        if manager is None:
            return _fail("Only the administrator can manage inventory.")
        if type(n) is not int or not 1 <= n <= MAX_PRUNE:
            return _fail(f"Choose between 1 and {MAX_PRUNE} books.")
        if not isinstance(book_ids, list) or not book_ids:
            return _fail("Select at least one book to remove.")
        still_suggested = set(manager.auto_prune(n))
        removed = [
            book_id
            for book_id in dict.fromkeys(book_ids)
            if book_id in still_suggested and manager.remove_book(book_id, action="prune")
        ]
        return {"ok": True, "removed": removed, "skipped": len(set(book_ids)) - len(removed)}

    # ---- helpers ----

    def _current_user(self) -> dict | None:
        """The signed-in user, with the developer "Test as" role applied if one is set."""
        user = self._real_user()
        if user is not None and self._test_role and self._test_role[0] == user["user_id"]:
            return {**user, "role": self._test_role[1]}
        return user

    def _real_user(self) -> dict | None:
        user_id = self._current_user_id() if self._current_user_id is not None else None
        if user_id is None:
            return None
        users = self._store.read("users", default=[])
        return next(
            (u for u in users if u["user_id"] == user_id and u.get("status") == "Active"), None
        )

    def _super_user_id(self) -> int | None:
        user = self._current_user()
        return user["user_id"] if user is not None and user.get("role") == "SU" else None

    def _manager(self) -> InventoryManager | None:
        su_id = self._super_user_id()
        if su_id is None:
            return None
        return InventoryManager(self._store, BrowseTracker(self._store), self._get_to_order, su_id)
