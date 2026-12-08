"""Rank books by store activity or a customer's interests."""

from collections import Counter
from collections.abc import Callable, Iterable
from typing import Literal, TypedDict

from smart_bookstore.catalog.browse_tracker import BrowseTracker, BrowseView
from smart_bookstore.catalog.search_service import Book, SearchService


class Purchase(TypedDict):
    """A completed purchase supplied by the transactions subsystem."""

    user_id: int
    book_id: int


class RecommendationUser(TypedDict):
    """The session fields needed to select a recommendation list."""

    role: Literal["VS", "RC", "VC", "SU"]
    user_id: int | None


class RecommendationEngine:
    """Build the home screen recommendations from completed purchases and views."""

    def __init__(
        self,
        catalog: SearchService,
        browse_tracker: BrowseTracker,
        read_purchases: Callable[[], Iterable[Purchase]],
    ) -> None:
        self._catalog = catalog
        self._browse_tracker = browse_tracker
        self._read_purchases = read_purchases

    def get_top3(self, user: RecommendationUser | None) -> list[Book]:
        """Return personal picks for customers, or fall back to global picks."""
        books = self._catalog.browse()
        purchases = list(self._read_purchases())
        views = self._browse_tracker.read_views()
        if user is not None and user["role"] in ("RC", "VC"):
            user_id = user["user_id"]
            if user_id is not None:
                personal = self._personal_top3(books, purchases, views, user_id)
                if personal:
                    return personal

        return self._global_top3(books, purchases, views)

    def global_top3(self) -> list[Book]:
        """Return up to three current titles ranked by visits plus purchases."""
        return self._global_top3(
            self._catalog.browse(),
            list(self._read_purchases()),
            self._browse_tracker.read_views(),
        )

    def personal_top3(self, user_id: int) -> list[Book]:
        """Return up to three unpurchased titles from the user's favorite categories."""
        return self._personal_top3(
            self._catalog.browse(),
            list(self._read_purchases()),
            self._browse_tracker.read_views(),
            user_id,
        )

    @staticmethod
    def _global_top3(
        books: list[Book], purchases: list[Purchase], views: list[BrowseView]
    ) -> list[Book]:
        scores = Counter(view["book_id"] for view in views)
        scores.update(purchase["book_id"] for purchase in purchases)
        return sorted(books, key=lambda book: (-scores[book["book_id"]], book["book_id"]))[:3]

    @staticmethod
    def _personal_top3(
        books: list[Book], purchases: list[Purchase], views: list[BrowseView], user_id: int
    ) -> list[Book]:
        categories = {book["book_id"]: book["category"].strip().casefold() for book in books}
        scores: Counter[str] = Counter()
        for view in views:
            book_id = view["book_id"]
            if view["user_id"] == user_id and book_id in categories:
                scores[categories[book_id]] += 1

        bought = set()
        for purchase in purchases:
            book_id = purchase["book_id"]
            if purchase["user_id"] == user_id and book_id in categories:
                bought.add(book_id)
                scores[categories[book_id]] += 2

        eligible = (
            book
            for book in books
            if book["book_id"] not in bought and scores[categories[book["book_id"]]] > 0
        )
        return sorted(
            eligible, key=lambda book: (-scores[categories[book["book_id"]]], book["book_id"])
        )[:3]
