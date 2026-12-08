import pytest

from smart_bookstore.storage import JsonStore


@pytest.fixture
def catalog_store(tmp_path):
    store = JsonStore(tmp_path)
    store.write(
        "books",
        [
            {
                "book_id": book_id,
                "title": title,
                "author": "Example Author",
                "category": category,
                "year": 2020,
                "price_cents": 1299,
                "stock": 4,
                "cover_path": None,
                "avg_rating": None,
            }
            for book_id, title, category in [
                (30, "Distant Stars", "Science Fiction"),
                (20, "Missing Keys", "Mystery"),
                (5, "The Red Planet", "Science Fiction"),
                (40, "Hidden Doors", "mystery "),
                (11, "Another World", " science fiction"),
                (50, "The Closing Scene", "Drama"),
                (45, "Late Returns", "Mystery"),
            ]
        ],
    )
    return store
