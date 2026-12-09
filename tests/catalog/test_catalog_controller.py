from base64 import b64encode

import pytest

from smart_bookstore.catalog.controller import CatalogController
from smart_bookstore.catalog.image_matcher import ImageMatcher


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


def test_image_search_ranks_only_books_that_match_other_filters(catalog_store):
    books = catalog_store.read("books")
    for book in books:
        if book["book_id"] in (5, 30):
            book["cover_path"] = f"cover-{book['book_id']}.png"
    catalog_store.write("books", books)
    for name in ("cover-5", "cover-30", "figure-20"):
        (catalog_store.data_dir / f"{name}.png").write_bytes(name.encode())
    catalog_store.write(
        "image_index",
        [
            {
                "image_id": 1,
                "book_id": 20,
                "image_path": "figure-20.png",
                "kind": "figure",
            },
        ],
    )
    vectors = {b"query": [1, 0], b"cover-5": [1, 0], b"cover-30": [0, 1], b"figure-20": [1, 1]}
    matcher = ImageMatcher(catalog_store, encode_image=vectors.__getitem__)
    controller = CatalogController(store=catalog_store, image_matcher=matcher)
    image = "data:image/png;base64," + b64encode(b"query").decode()

    result = controller.search(image_data=image)
    assert result["ok"] is True
    assert [book["book_id"] for book in result["books"]] == [5, 20, 30]

    result = controller.search("missing", "mystery", "Example Author", 2020, image)
    assert result["ok"] is True
    assert [book["book_id"] for book in result["books"]] == [20]
    assert catalog_store.read("browse_log", default=[]) == []


def test_unreadable_upload_preserves_text_search(catalog_store):
    controller = CatalogController(store=catalog_store)

    result = controller.search("keys", image_data="data:image/png;base64,@@@@")
    assert result == {"ok": False, "error": "The image upload could not be read."}
    assert [book["book_id"] for book in controller.search("keys")["books"]] == [20]
