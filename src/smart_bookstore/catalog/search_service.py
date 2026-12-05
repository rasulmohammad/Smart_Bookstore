"""Read and search the local book catalog."""

from typing import TypedDict

from smart_bookstore.storage import JsonStore


class Book(TypedDict):
    """A record in books.json."""

    book_id: int
    title: str
    author: str
    category: str
    year: int
    price_cents: int
    stock: int
    cover_path: str | None
    avg_rating: float | None


class SearchService:
    """Read catalog records without changing their order."""

    def __init__(self, store: JsonStore) -> None:
        self._store = store

    def browse(
        self,
        category: str | None = None,
        author: str | None = None,
        year: int | None = None,
    ) -> list[Book]:
        """Return books that match every supplied filter."""
        category_filter = (category or "").strip().casefold()
        author_filter = (author or "").strip().casefold()
        books: list[Book] = self._store.read("books", default=[])

        return [
            book
            for book in books
            if (not category_filter or book["category"].strip().casefold() == category_filter)
            and (not author_filter or book["author"].strip().casefold() == author_filter)
            and (year is None or book["year"] == year)
        ]

    def search_keywords(
        self,
        text: str,
        *,
        category: str | None = None,
        author: str | None = None,
        year: int | None = None,
    ) -> list[Book]:
        """Return filtered books with every search term in the title, author, or category."""
        books = self.browse(category, author, year)
        terms = text.casefold().split()
        if not terms:
            return books

        matches = []
        for book in books:
            searchable_text = " ".join((book["title"], book["author"], book["category"])).casefold()
            if all(term in searchable_text for term in terms):
                matches.append(book)
        return matches
