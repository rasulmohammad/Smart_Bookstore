"""Catalog (S2) controller: read-only catalog data exposed to the frontend.

Mounted on the app-wide bridge under the `catalog` namespace (see
`smart_bookstore.app_api.AppApi`), so the Home screen can call
`pywebview.api.catalog.top_picks(...)` and `pywebview.api.catalog.categories()`.

This is a thin, read-only facade over the existing S2 classes. It never writes.
It builds the home-screen recommendations from completed purchases (orders.json)
and recorded views, and lists the distinct categories present in the catalog.
When the catalog is empty, both methods return empty lists and the Home screen
shows its empty state. Every method returns a `{"ok": bool, ...}` result dict.
"""

from pathlib import Path

from smart_bookstore.catalog.browse_tracker import BrowseTracker
from smart_bookstore.catalog.recommendation_engine import RecommendationEngine
from smart_bookstore.catalog.search_service import SearchService
from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"


class CatalogController:
    """Read-only catalog data for the Home screen (recommendations, categories)."""

    def __init__(self) -> None:
        self._store = JsonStore(_DATA_DIR)
        self._catalog = SearchService(self._store)
        tracker = BrowseTracker(self._store, catalog=self._catalog)
        self._engine = RecommendationEngine(self._catalog, tracker, self._read_purchases)

    def _read_purchases(self) -> list[dict]:
        orders = self._store.read("orders", default=[])
        return [{"user_id": o["user_id"], "book_id": o["book_id"]} for o in orders]

    def top_picks(self, user: dict | None = None) -> dict:
        """Return up to three recommended books for the Home screen."""
        books = self._engine.get_top3(user)
        return {"ok": True, "books": books}

    def categories(self) -> dict:
        """Return the distinct categories present in the catalog, in first-seen order."""
        seen: list[str] = []
        for book in self._catalog.browse():
            category = book["category"]
            if category not in seen:
                seen.append(category)
        return {"ok": True, "categories": seen}
