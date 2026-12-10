import os
from base64 import b64encode
from pathlib import Path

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


def _with_cover(store, path):
    books = store.read("books")
    books[0]["cover_path"] = path
    store.write("books", books)


@pytest.mark.parametrize(("name", "mime"), [("a.jpg", "image/jpeg"), ("a.png", "image/png")])
def test_books_carry_the_cover_as_a_data_uri(catalog_store, name, mime):
    cover = catalog_store.data_dir / "covers" / name
    cover.parent.mkdir()
    cover.write_bytes(b"picture")
    _with_cover(catalog_store, f"covers/{name}")
    controller = CatalogController(store=catalog_store)
    expected = f"data:{mime};base64,{b64encode(b'picture').decode()}"

    assert controller.search("stars")["books"][0]["cover_url"] == expected
    assert controller.open_book(30)["book"]["cover_url"] == expected
    picks = controller.top_picks()["books"]  # book 30 now leads: it has the only view
    assert [book["cover_url"] for book in picks[:2]] == [expected, None]
    assert "cover_url" not in catalog_store.read("books")[0]


@pytest.mark.parametrize("path", [None, "covers/missing.jpg", "../outside.jpg"])
def test_cover_url_is_null_when_there_is_no_usable_file(catalog_store, path):
    (catalog_store.data_dir.parent / "outside.jpg").write_bytes(b"private")
    _with_cover(catalog_store, path)

    books = CatalogController(store=catalog_store).search("stars")["books"]

    assert books[0]["cover_url"] is None


def test_cover_is_read_again_only_after_the_file_changes(catalog_store, monkeypatch):
    cover = catalog_store.data_dir / "a.jpg"
    cover.write_bytes(b"first")
    os.utime(cover, ns=(1_000_000_000, 1_000_000_000))
    _with_cover(catalog_store, "a.jpg")
    controller = CatalogController(store=catalog_store)
    reads = []
    read_bytes = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self) or read_bytes(self))

    first = controller.search("stars")["books"][0]["cover_url"]
    assert controller.search("stars")["books"][0]["cover_url"] == first
    assert len(reads) == 1

    cover.write_bytes(b"second")
    os.utime(cover, ns=(2_000_000_000, 2_000_000_000))
    assert controller.search("stars")["books"][0]["cover_url"] != first
    assert len(reads) == 2
