"""Expose recommendations, catalog search, and book details to the webview."""

from base64 import b64decode, b64encode
from collections.abc import Callable
from pathlib import Path

from smart_bookstore.catalog.browse_tracker import BrowseTracker
from smart_bookstore.catalog.image_matcher import MAX_IMAGE_BYTES, ImageMatcher, ImageSearchError
from smart_bookstore.catalog.recommendation_engine import RecommendationEngine
from smart_bookstore.catalog.search_service import SearchService
from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_COVER_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def _decode_image_upload(image_data: str) -> bytes:
    if not isinstance(image_data, str):
        raise ImageSearchError("Choose an image file to search.")
    header, delimiter, encoded = image_data.partition(",")
    if not delimiter or not header.startswith("data:") or not header.endswith(";base64"):
        raise ImageSearchError("Choose an image file to search.")
    if len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise ImageSearchError("Choose an image no larger than 10 MB.")
    try:
        image = b64decode(encoded, validate=True)
    except ValueError as exc:
        raise ImageSearchError("The image upload could not be read.") from exc
    if not image:
        raise ImageSearchError("The image file is empty.")
    if len(image) > MAX_IMAGE_BYTES:
        raise ImageSearchError("Choose an image no larger than 10 MB.")
    return image


class CatalogController:
    """Serve the webview's catalog requests under `pywebview.api.catalog`."""

    def __init__(
        self,
        *,
        store: JsonStore | None = None,
        current_user_id: Callable[[], int | None] | None = None,
        image_matcher: ImageMatcher | None = None,
    ) -> None:
        self._store = JsonStore(_DATA_DIR) if store is None else store
        self._current_user_id = current_user_id
        self._catalog = SearchService(self._store, image_matcher=image_matcher)
        self._tracker = BrowseTracker(self._store, catalog=self._catalog)
        self._engine = RecommendationEngine(self._catalog, self._tracker, self._read_purchases)
        self._covers: dict[Path, tuple[int, str]] = {}

    def _with_cover(self, book: dict) -> dict:
        """Copy a book for the page, adding its cover as a data URI or None."""
        return {**book, "cover_url": self._cover_url(book.get("cover_path"))}

    def _cover_url(self, cover_path: str | None) -> str | None:
        if not cover_path:
            return None
        data_dir = self._store.data_dir.resolve()
        path = (data_dir / cover_path).resolve()
        mime = _COVER_TYPES.get(path.suffix.lower())
        if mime is None or not path.is_relative_to(data_dir):
            return None
        try:
            modified = path.stat().st_mtime_ns
            cached = self._covers.get(path)
            if cached is None or cached[0] != modified:
                encoded = b64encode(path.read_bytes()).decode()
                cached = self._covers[path] = (modified, f"data:{mime};base64,{encoded}")
        except OSError:
            return None
        return cached[1]

    def _read_purchases(self) -> list[dict]:
        orders = self._store.read("orders", default=[])
        return [{"user_id": o["user_id"], "book_id": o["book_id"]} for o in orders]

    def top_picks(self, user: dict | None = None) -> dict:
        """Return up to three recommended books for the Home screen."""
        books = self._engine.get_top3(user)
        return {"ok": True, "books": [self._with_cover(book) for book in books]}

    def categories(self) -> dict:
        """Return the distinct categories present in the catalog, in first-seen order."""
        seen: list[str] = []
        for book in self._catalog.browse():
            category = book["category"]
            if category not in seen:
                seen.append(category)
        return {"ok": True, "categories": seen}

    def search(
        self,
        text: str = "",
        category: str | None = None,
        author: str | None = None,
        year: int | None = None,
        image_data: str | None = None,
    ) -> dict:
        """Find books using the keywords, metadata filters, and optional image."""
        if not isinstance(text, str):
            return {"ok": False, "error": "Enter search keywords as text."}
        if any(value is not None and not isinstance(value, str) for value in (category, author)):
            return {"ok": False, "error": "Enter the category and author as text."}
        if year is not None and type(year) is not int:
            return {"ok": False, "error": "Enter a whole publication year."}

        if image_data is None:
            books = self._catalog.search_keywords(text, category=category, author=author, year=year)
        else:
            try:
                image = _decode_image_upload(image_data)
                books = self._catalog.search_image(
                    image, text=text, category=category, author=author, year=year
                )
            except ImageSearchError as exc:
                return {"ok": False, "error": str(exc)}
        return {"ok": True, "books": [self._with_cover(book) for book in books]}

    def open_book(self, book_id: int) -> dict:
        """Return one book and record the visit for the current session."""
        if type(book_id) is not int:
            return {"ok": False, "error": "Choose a book from the catalog."}
        book = next((book for book in self._catalog.browse() if book["book_id"] == book_id), None)
        if book is not None:
            user_id = self._current_user_id() if self._current_user_id is not None else None
            if self._tracker.log_view(user_id, book_id):
                return {"ok": True, "book": self._with_cover(book)}
        return {"ok": False, "error": "This book is no longer in the catalog."}
