"""Add, remove and prune catalog books for the Super-User (design 1.7, UC-13).

Books are never deleted. Removing one sets `is_active` to False, so old orders, reviews and
logs that point to it stay valid (design section 3).
"""

from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any, Literal, Protocol, TypedDict

from smart_bookstore.storage import JsonStore

MIN_PRUNE_AGE_DAYS = 30  # newer books have not had a fair chance to be viewed

_inventory_lock = Lock()


class BrowseTrackerLike(Protocol):
    """The one S2 BrowseTracker method this class calls."""

    def least_viewed(self, n: int) -> list[int]: ...


class AddBookResult(TypedDict):
    """What the Inventory tab needs to show after "Add Book"."""

    ok: bool
    errors: list[str]
    book: dict[str, Any] | None
    duplicate_of: int | None  # set when the SU should be offered a stock update instead


class InventoryManager:
    """Change the catalog on behalf of one Super-User.

    The caller must check that `performed_by` is a Super-User. `get_to_order` should build a
    new S4 OrderListPolicy on each call, because that class only reads its file once.
    """

    def __init__(
        self,
        store: JsonStore,
        browse_tracker: BrowseTrackerLike,
        get_to_order: Callable[[], Iterable[int]],
        performed_by: int,
        min_prune_age_days: int = MIN_PRUNE_AGE_DAYS,
    ) -> None:
        self._store = store
        self._browse_tracker = browse_tracker
        self._get_to_order = get_to_order
        self._performed_by = performed_by
        self._min_prune_age = timedelta(days=min_prune_age_days)

    def validate_fields(self, fields: dict[str, Any]) -> list[str]:
        """Return one message per invalid field. An empty list means the fields are valid."""
        errors = [
            f"{name.capitalize()} is required."
            for name in ("title", "author", "category")
            if not isinstance(fields.get(name), str) or not fields[name].strip()
        ]
        # `type(...) is int` also rejects True and False, which isinstance would accept.
        if type(fields.get("year")) is not int:
            errors.append("Year must be a whole number.")
        if type(fields.get("price_cents")) is not int or fields["price_cents"] <= 0:
            errors.append("Price must be a whole number of cents greater than zero.")
        if type(fields.get("stock")) is not int or fields["stock"] < 0:
            errors.append("Stock must be a whole number, zero or more.")
        return errors

    def add_book(self, fields: dict[str, Any]) -> AddBookResult:
        """Add a book, or report why it was not added.

        If an active book has the same title and author, nothing is saved and `duplicate_of`
        holds its ID. To accept the stock update instead, call again with
        `fields["add_to_existing"]` set to True: `stock` is added to that book and its other
        fields stay the same.
        """
        errors = self.validate_fields(fields)
        if errors:
            return _not_added(errors)

        with _inventory_lock:
            books = self._store.read("books", default=[])
            book = next((b for b in books if _is_active(b) and _key(b) == _key(fields)), None)
            if book is None:
                book = {
                    "book_id": max((b["book_id"] for b in books), default=0) + 1,
                    "title": fields["title"].strip(),
                    "author": fields["author"].strip(),
                    "category": fields["category"].strip(),
                    "year": fields["year"],
                    "price_cents": fields["price_cents"],
                    "stock": fields["stock"],
                    "cover_path": fields.get("cover_path") or None,
                    "avg_rating": None,
                    "is_active": True,
                }
                books.append(book)
            elif fields.get("add_to_existing") is True:
                book["stock"] += fields["stock"]
            else:
                return _not_added(
                    ["This book is already in the catalog. Update its stock instead?"],
                    duplicate_of=book["book_id"],
                )
            self._save(books, book["book_id"], "add")
        return {"ok": True, "errors": [], "book": book, "duplicate_of": None}

    def remove_book(self, book_id: int, *, action: Literal["remove", "prune"] = "remove") -> bool:
        """Take a book out of the catalog. Return False if it is unknown or already removed.

        Pass `action="prune"` for a confirmed `auto_prune` candidate, so the log shows why.
        """
        with _inventory_lock:
            books = self._store.read("books", default=[])
            book = next((b for b in books if b["book_id"] == book_id and _is_active(b)), None)
            if book is None:
                return False
            book["is_active"] = False
            self._save(books, book_id, action)
        return True

    def auto_prune(self, n: int) -> list[int]:
        """Return the IDs of the `n` least viewed books, minus any on the to-order list.

        Removed books and books added in the last `min_prune_age_days` days are skipped.
        This only suggests books. After the SU confirms, call `remove_book` for each one.
        """
        if n <= 0:
            return []
        books = self._store.read("books", default=[])
        eligible = {b["book_id"] for b in books if _is_active(b)} - self._recently_added()
        # Rank the whole catalog, so skipped books do not use up the n places.
        ranked = self._browse_tracker.least_viewed(len(books))
        candidates = [book_id for book_id in ranked if book_id in eligible][:n]
        to_order = set(self._get_to_order())
        return [book_id for book_id in candidates if book_id not in to_order]

    def _recently_added(self) -> set[int]:
        """Return the IDs of books that are too new to prune.

        A book's first "add" log entry is its age; later ones are stock updates. A book with
        no entry was not added through this class and counts as old.
        """
        added_at: dict[int, datetime] = {}
        for entry in self._store.read("inventory_log", default=[]):
            if entry["action"] == "add":
                added_at.setdefault(entry["book_id"], datetime.fromisoformat(entry["timestamp"]))
        cutoff = datetime.now(UTC) - self._min_prune_age
        return {book_id for book_id, added in added_at.items() if added > cutoff}

    def _save(self, books: list[dict[str, Any]], book_id: int, action: str) -> None:
        """Write the log, then the catalog. If the catalog write fails, undo the log entry."""
        log = self._store.read("inventory_log", default=[])
        entry = {
            "log_id": max((e["log_id"] for e in log), default=0) + 1,
            "book_id": book_id,
            "action": action,
            "performed_by": self._performed_by,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        self._store.write("inventory_log", [*log, entry])
        try:
            self._store.write("books", books)
        except Exception:
            self._store.write("inventory_log", log)
            raise


def _is_active(book: dict[str, Any]) -> bool:
    return book.get("is_active", True) is not False


def _key(book: dict[str, Any]) -> tuple[str, str]:
    """Title and author without case or extra spaces, to spot duplicates."""
    return (
        " ".join(book["title"].casefold().split()),
        " ".join(book["author"].casefold().split()),
    )


def _not_added(errors: list[str], duplicate_of: int | None = None) -> AddBookResult:
    return {"ok": False, "errors": errors, "book": None, "duplicate_of": duplicate_of}
