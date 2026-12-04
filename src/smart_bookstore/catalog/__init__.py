"""S2: Catalog search and recommendation (owner: Thierno). See docs/design/section1, 1.4."""

from smart_bookstore.catalog.browse_tracker import BrowseTracker, BrowseView
from smart_bookstore.catalog.recommendation_engine import (
    Purchase,
    RecommendationEngine,
    RecommendationUser,
)
from smart_bookstore.catalog.search_service import Book, SearchService

__all__ = [
    "Book",
    "BrowseTracker",
    "BrowseView",
    "Purchase",
    "RecommendationEngine",
    "RecommendationUser",
    "SearchService",
]
