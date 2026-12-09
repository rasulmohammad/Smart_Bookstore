import pytest

from smart_bookstore.catalog.controller import CatalogController


def test_search_combines_keywords_and_filters_without_recording_a_view(catalog_store):
    books = catalog_store.read("books")
    books[0]["year"] = 2019
    books[3]["author"] = "Other Author"
    catalog_store.write("books", books)
    controller = CatalogController(store=catalog_store)

    result = controller.search("s", " mystery ", " example author ", 2020)
    assert result["ok"] is True
    assert [book["book_id"] for book in result["books"]] == [20, 45]
    assert controller.search("stars", year=2020) == {"ok": True, "books": []}
    assert catalog_store.read("browse_log", default=[]) == []


@pytest.mark.parametrize(
    "filters",
    [{"text": None}, {"category": 1}, {"author": []}, {"year": True}, {"year": "2020"}],
)
def test_search_rejects_invalid_filter_types(catalog_store, filters):
    result = CatalogController(store=catalog_store).search(**filters)
    assert result["ok"] is False
    assert result["error"]


def test_open_book_records_guest_and_signed_in_views(catalog_store):
    current_user = None
    controller = CatalogController(store=catalog_store, current_user_id=lambda: current_user)

    guest_result = controller.open_book(5)
    current_user = 37
    signed_in_result = controller.open_book(20)

    assert guest_result["ok"] is True
    assert guest_result["book"]["title"] == "The Red Planet"
    assert guest_result["book"]["price_cents"] == 1299
    assert signed_in_result["ok"] is True
    assert signed_in_result["book"]["title"] == "Missing Keys"
    views = catalog_store.read("browse_log")
    assert [(view["view_id"], view["book_id"], view["user_id"]) for view in views] == [
        (1, 5, None),
        (2, 20, 37),
    ]


@pytest.mark.parametrize("book_id", [999, True, "5"])
def test_open_book_rejects_missing_or_invalid_books_without_recording_a_view(
    catalog_store, book_id
):
    result = CatalogController(store=catalog_store).open_book(book_id)

    assert result["ok"] is False
    assert result["error"]
    assert catalog_store.read("browse_log", default=[]) == []
