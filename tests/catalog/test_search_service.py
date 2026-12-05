import pytest

from smart_bookstore.catalog import SearchService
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
