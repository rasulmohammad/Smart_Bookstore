import pytest

from smart_bookstore.catalog import BrowseTracker, RecommendationEngine, SearchService
from smart_bookstore.storage import JsonStore


@pytest.fixture
def search_service(tmp_path):
    store = JsonStore(tmp_path)
    books = [
        {
            "book_id": book_id,
            "title": title,
            "author": author,
            "category": category,
            "year": year,
            "price_cents": 1299,
            "stock": 4,
            "cover_path": None,
            "avg_rating": None,
        }
        for book_id, title, author, category, year in [
            (101, "The Time Machine", "H. G. Wells", "Science Fiction", 1895),
            (102, "The Invisible Man", "H. G. Wells", "Science Fiction", 1897),
            (103, "A Study in Scarlet", "Arthur Conan Doyle", "Mystery", 1887),
            (104, "The Lost World", "Arthur Conan Doyle", "Science Fiction", 1912),
        ]
    ]
    store.write("books", books)
    return SearchService(store)


def test_browse_applies_all_filters(search_service):
    books = search_service.browse(category=" science FICTION ", author="h. g. wells", year=1897)

    assert [book["book_id"] for book in books] == [102]
    assert books[0]["price_cents"] == 1299


def test_keyword_search_requires_every_term_across_fields(search_service):
    books = search_service.search_keywords("  WELLS science  ")

    assert [book["book_id"] for book in books] == [101, 102]
    assert search_service.search_keywords("Wells Doyle") == []


def test_keyword_search_combines_with_metadata_filters(search_service):
    books = search_service.search_keywords("the", author="H. G. Wells", year=1895)

    assert [book["book_id"] for book in books] == [101]
    assert search_service.search_keywords("Invisible", year=1895) == []


def test_blank_keywords_keep_active_filters(search_service):
    books = search_service.search_keywords("  ", author="Arthur Conan Doyle")

    assert [book["book_id"] for book in books] == [103, 104]


def test_missing_catalog_returns_empty_results(tmp_path):
    search_service = SearchService(JsonStore(tmp_path))

    assert search_service.browse() == []
    assert search_service.search_keywords("anything") == []


def test_removed_books_are_hidden_from_search_views_and_recommendations(catalog_store):
    books = catalog_store.read("books")
    for book in books:
        if book["book_id"] == 5:
            book["is_active"] = False
        elif book["book_id"] == 11:
            book["is_active"] = True
    catalog_store.write("books", books)
    service = SearchService(catalog_store)
    tracker = BrowseTracker(catalog_store)
    engine = RecommendationEngine(service, tracker, lambda: [{"user_id": 7, "book_id": 5}])

    assert [book["book_id"] for book in service.browse()] == [30, 20, 40, 11, 50, 45]
    assert service.search_keywords("red planet") == []
    assert tracker.log_view(7, 5) is False
    assert 5 not in tracker.least_viewed(10)
    assert [book["book_id"] for book in engine.global_top3()] == [11, 20, 30]
