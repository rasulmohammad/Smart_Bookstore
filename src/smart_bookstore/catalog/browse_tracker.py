"""Persist catalog views and report browsing activity."""

from collections import Counter
from datetime import UTC, datetime
from threading import Lock
from typing import TypedDict

from smart_bookstore.catalog.search_service import SearchService
from smart_bookstore.storage import JsonStore

_browse_log_lock = Lock()


class BrowseView(TypedDict):
    """A record in browse_log.json."""

    view_id: int
    book_id: int
    user_id: int | None
    viewed_at: str


class BrowseTracker:
    """Record book visits and provide browsing statistics.

    The browse-log lock coordinates tracker instances within one process.
    """

    def __init__(self, store: JsonStore, *, catalog: SearchService | None = None) -> None:
        """Use the supplied catalog if it reads from the same data directory."""
        self._store = store
        self._catalog = SearchService(store) if catalog is None else catalog

    def log_view(self, user_id: int | None, book_id: int) -> bool:
        """Record a visit if the book is in the catalog."""
        if not any(book["book_id"] == book_id for book in self._catalog.browse()):
            return False

        with _browse_log_lock:
            views = self.read_views()
            next_id = max((view["view_id"] for view in views), default=0) + 1
            views.append(
                {
                    "view_id": next_id,
                    "book_id": book_id,
                    "user_id": user_id,
                    "viewed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                }
            )
            self._store.write("browse_log", views)
        return True

    def get_history(self, user_id: int | None) -> list[BrowseView]:
        """Return one account's visits, newest first."""
        if user_id is None:
            return []

        visits = (view for view in self.read_views() if view["user_id"] == user_id)
        return sorted(
            visits,
            key=lambda view: (datetime.fromisoformat(view["viewed_at"]), view["view_id"]),
            reverse=True,
        )

    def view_counts(self) -> Counter[int]:
        """Count all recorded visits by book, including anonymous visits."""
        return Counter(view["book_id"] for view in self.read_views())

    def least_viewed(self, n: int) -> list[int]:
        """Return up to n current book IDs, ordered by fewest visits."""
        if n <= 0:
            return []

        book_ids = (book["book_id"] for book in self._catalog.browse())
        counts = self.view_counts()
        return sorted(book_ids, key=lambda book_id: (counts[book_id], book_id))[:n]

    def read_views(self) -> list[BrowseView]:
        """Read an unordered snapshot of all recorded views."""
        return self._store.read("browse_log", default=[])
