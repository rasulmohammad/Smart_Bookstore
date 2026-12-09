import pytest

from smart_bookstore.catalog.image_matcher import MAX_IMAGE_BYTES, ImageMatcher, ImageSearchError
from smart_bookstore.storage import JsonStore


def test_ranks_books_by_best_cover_or_figure_then_book_id(catalog_store):
    books = {book["book_id"]: book for book in catalog_store.read("books")}
    books[5]["cover_path"] = "weak.png"
    books[30]["cover_path"] = "opposite.png"
    for filename in ("weak.png", "figure.png", "tie.png", "opposite.png", "excluded.png"):
        (catalog_store.data_dir / filename).write_bytes(filename.encode())
    catalog_store.write(
        "image_index",
        [
            {"book_id": 5, "image_path": "figure.png", "kind": "figure"},
            {"book_id": 20, "image_path": "tie.png", "kind": "cover"},
            {"book_id": 45, "image_path": "excluded.png", "kind": "figure"},
        ],
    )

    vectors = {
        b"query": (2.0, 0.0),
        b"weak.png": (0.0, 1.0),
        b"figure.png": (4.0, 3.0),
        b"tie.png": (8.0, 6.0),
        b"opposite.png": (-1.0, 0.0),
        b"excluded.png": (1.0, 0.0),
    }
    matcher = ImageMatcher(catalog_store, encode_image=vectors.__getitem__)
    query = matcher.embed_image(b"query")
    eligible = [books[30], books[20], books[5]]

    assert query == (1.0, 0.0)
    assert matcher.find_similar(query, 2, books=eligible) == [5, 20]
    assert matcher.find_similar(query, 9, books=eligible) == [5, 20, 30]


def test_shortlists_current_images_and_skips_unreadable_or_outside_assets(catalog_store):
    books = {book["book_id"]: book for book in catalog_store.read("books")}
    books[5]["cover_path"] = "current.png"
    (catalog_store.data_dir / "current.png").write_bytes(b"current")
    (catalog_store.data_dir / "invalid.png").write_bytes(b"invalid")
    catalog_store.write(
        "image_index",
        [
            {"book_id": 5, "image_path": "old.png", "kind": "cover"},
            {"book_id": 20, "image_path": "invalid.png", "kind": "figure"},
            {"book_id": 30, "image_path": "../external.png", "kind": "figure"},
            {"book_id": 40, "image_path": "missing.png", "kind": "figure"},
        ],
    )
    vectors = {b"current": (0.0, 1.0), b"invalid": (0.0, 0.0)}
    matcher = ImageMatcher(catalog_store, encode_image=vectors.__getitem__)

    assert matcher.find_similar((1.0, 0.0), 10, books=list(books.values())) == [5]


def test_reuses_unchanged_embeddings_and_refreshes_modified_assets(catalog_store):
    books = {book["book_id"]: book for book in catalog_store.read("books")}
    books[5]["cover_path"] = "cover.png"
    cover = catalog_store.data_dir / "cover.png"
    cover.write_bytes(b"old")
    (catalog_store.data_dir / "alternate.png").write_bytes(b"alternate")
    catalog_store.write(
        "image_index",
        [{"book_id": 20, "image_path": "alternate.png", "kind": "figure"}],
    )
    vectors = {"old": (1.0, 0.0), "alternate": (1.0, 1.0), "edited": (0.0, 1.0)}
    encoded = []

    def encode(contents):
        name = contents.decode()
        encoded.append(name)
        return vectors[name]

    matcher = ImageMatcher(catalog_store, encode_image=encode)
    eligible = [books[5], books[20]]
    assert matcher.find_similar((1.0, 0.0), 2, books=eligible) == [5, 20]
    assert matcher.find_similar((1.0, 0.0), 2, books=eligible) == [5, 20]
    cover.write_bytes(b"edited")
    assert matcher.find_similar((1.0, 0.0), 2, books=eligible) == [20, 5]
    assert encoded == ["old", "alternate", "edited"]


def test_rejects_empty_and_oversized_queries_before_encoding(tmp_path):
    matcher = ImageMatcher(JsonStore(tmp_path), encode_image=lambda image: (1.0, 0.0))

    with pytest.raises(ImageSearchError, match="readable image"):
        matcher.embed_image(b"")
    with pytest.raises(ImageSearchError, match="10 MiB"):
        matcher.embed_image(b"x" * (MAX_IMAGE_BYTES + 1))


def test_rejects_invalid_images_index_with_an_actionable_error(catalog_store):
    catalog_store.write("image_index", None)
    matcher = ImageMatcher(catalog_store, encode_image=lambda image: (1.0, 0.0))

    with pytest.raises(ImageSearchError, match="data/image_index.json"):
        matcher.find_similar((1.0, 0.0), 2, books=catalog_store.read("books"))
