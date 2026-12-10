"""The demo seed script, run against an empty temporary data folder."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import urlsplit

import pytest

from smart_bookstore import seed
from smart_bookstore.storage import JsonStore

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
REAL_USER = {
    "user_id": 1,
    "name": "test1",
    "role": "RC",
    "status": "Active",
    "balance": 2500,
    "warnings": 0,
    "demoted": False,
    "created_at": "2026-12-01T00:00:00Z",
}
REAL_DEPOSIT = {
    "entry_id": 1,
    "user_id": 1,
    "order_id": None,
    "type": "deposit",
    "amount_cents": 2500,
    "created_at": "2026-12-01T00:00:00Z",
}


@pytest.fixture
def store(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [REAL_USER])
    store.write("ledger", [REAL_DEPOSIT])
    (tmp_path / "face_index.json").write_text('{"1": [0.5]}', encoding="utf-8")
    return store


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def snapshot():
    return json.loads(seed.SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_every_book_has_the_book_fields(store):
    seed.seed(store.data_dir, covers=False, now=NOW)

    books = store.read("books")
    assert [b["book_id"] for b in books] == list(range(1, len(snapshot()) + 1))
    for book in books:
        for field in ("title", "author", "category", "openlibrary_key"):
            assert isinstance(book[field], str) and book[field]
        for field in ("year", "price_cents", "stock", "external_ratings_count"):
            assert type(book[field]) is int
        assert book["page_count"] is None or type(book["page_count"]) is int
        assert book["external_rating"] is None or type(book["external_rating"]) is float
        assert book["avg_rating"] is None or type(book["avg_rating"]) is float
        assert book["cover_path"] is None
        assert book["is_active"] is True
        assert "language" not in book


def test_snapshot_meets_the_badge_quotas():
    books = snapshot()
    assert 280 <= len(books) <= 320
    assert len({b["openlibrary_key"] for b in books}) == len(books)
    assert sum((b["page_count"] or 0) >= 800 for b in books) >= 5
    assert sum(0 < (b["page_count"] or 0) < 200 for b in books) >= 5
    assert {18, 19, 20} <= {b["year"] // 100 for b in books}
    assert sum(b["year"] >= 2024 for b in books) >= 10
    assert sum(n >= 3 for n in Counter(b["author"] for b in books).values()) >= 3
    assert (
        sum(
            (b["external_rating"] or 0) >= 4.3 and 0 < b["external_ratings_count"] < 50
            for b in books
        )
        >= 10
    )
    assert sum(b["price_cents"] <= 1000 for b in books) >= 10
    assert sum(b["price_cents"] > 6000 for b in books) == 1
    assert sum(b["stock"] == 0 for b in books) == 1


def test_a_second_run_changes_nothing(store):
    seed.seed(store.data_dir, covers=False, now=NOW)
    first = files(store.data_dir)

    seed.seed(store.data_dir, covers=False, now=NOW + timedelta(days=3))

    assert files(store.data_dir) == first


def test_real_accounts_are_left_alone_even_with_reset(store):
    seed.seed(store.data_dir, covers=False, now=NOW)
    seed.seed(store.data_dir, covers=False, reset=True, now=NOW)

    assert store.read("users")[0] == REAL_USER
    assert store.read("ledger")[0] == REAL_DEPOSIT
    assert (store.data_dir / "face_index.json").read_text(encoding="utf-8") == '{"1": [0.5]}'


def test_reset_restores_demo_data_without_duplicating_it(store):
    seed.seed(store.data_dir, covers=False, now=NOW)
    first = files(store.data_dir)
    users = store.read("users")
    users[-1]["status"] = "Active"
    store.write("users", users)

    seed.seed(store.data_dir, covers=False, reset=True, now=NOW)

    assert files(store.data_dir) == first


def test_demo_accounts_are_consistent(store):
    seed.seed(store.data_dir, covers=False, now=NOW)

    demo = [u for u in store.read("users") if u["user_id"] >= 1001]
    orders = store.read("orders")
    ledger = store.read("ledger")
    assert Counter((u["role"], u["status"], u["demoted"]) for u in demo) == {
        ("RC", "Active", False): 4,
        ("VC", "Active", False): 1,
        ("RC", "Active", True): 1,
        ("RC", "Suspended", False): 2,
    }
    assert sorted(u["balance"] for u in demo if u["status"] == "Suspended") == [-400, 1500]
    for user in demo:
        assert user["balance"] == sum(
            e["amount_cents"] for e in ledger if e["user_id"] == user["user_id"]
        )
        mine = [o for o in orders if o["user_id"] == user["user_id"]]
        if user["role"] == "VC":
            assert len(mine) > 3
        elif not user["demoted"]:
            assert len(mine) <= 3
            assert sum(o["price_paid_cents"] for o in mine) <= 20000
    assert [e["amount_cents"] for e in ledger if e["type"] == "fine"] == [-100]
    open_records = {r["user_id"] for r in store.read("suspensions") if r["reinstated_at"] is None}
    assert open_records == {u["user_id"] for u in demo if u["status"] == "Suspended"}


def test_orders_and_ledger_agree(store):
    seed.seed(store.data_dir, covers=False, now=NOW)

    orders = store.read("orders")
    purchases = {e["order_id"]: e for e in store.read("ledger") if e["type"] == "purchase"}
    assert len(orders) == len(purchases) == 25
    for order in orders:
        assert purchases[order["order_id"]]["amount_cents"] == -order["price_paid_cents"]
    assert len({e["entry_id"] for e in store.read("ledger")}) == len(store.read("ledger"))


def test_reviews_set_ratings_and_the_order_list(store):
    seed.seed(store.data_dir, covers=False, now=NOW)

    bought = {(o["user_id"], o["book_id"]) for o in store.read("orders")}
    reviews = store.read("reviews")
    assert len(reviews) == 25
    for review in reviews:
        assert type(review["review_id"]) is int
        assert review["is_verified_purchase"] == ((review["user_id"], review["book_id"]) in bought)
    ratings = {}
    for review in reviews:
        ratings.setdefault(review["book_id"], []).append(review["rating"])
    averages = {b["book_id"]: b["avg_rating"] for b in store.read("books")}
    for book_id, mine in ratings.items():
        assert averages[book_id] == round(sum(mine) / len(mine), 1)
    assert any(averages[i] > 4 for i in ratings) and any(averages[i] < 2 for i in ratings)
    assert {
        row["book_id"]: (row["to_order"], row["no_order"]) for row in store.read("order_list")
    } == {
        book_id: (averages[book_id] > 4, averages[book_id] < 2)
        for book_id, mine in ratings.items()
        if len(mine) > 3
    }


def test_browse_log_and_taboo_words(store):
    seed.seed(store.data_dir, covers=False, now=NOW)

    views = Counter(v["book_id"] for v in store.read("browse_log"))
    assert sum(views.values()) == 150
    top = [count for _, count in views.most_common(4)]
    assert top[2] >= 3 * top[3]
    assert len(views) < 60
    words = [w["word"] for w in store.read("taboo_words")]
    assert len(words) == 6 and all(word.isalpha() for word in words)


def test_without_covers_no_images_are_written(store):
    seed.seed(store.data_dir, covers=False, now=NOW)

    assert not (store.data_dir / "covers").exists()


def test_with_covers_every_cover_path_exists(store):
    pytest.importorskip("PIL")
    downloaded = store.data_dir / "covers" / "2.jpg"
    downloaded.parent.mkdir()
    downloaded.write_bytes(b"downloaded")

    seed.seed(store.data_dir, now=NOW)

    books = store.read("books")
    assert books[1]["cover_path"] == "covers/2.jpg"
    assert books[0]["cover_path"] == "covers/1.png"
    assert all((store.data_dir / b["cover_path"]).is_file() for b in books)
    assert downloaded.read_bytes() == b"downloaded"


def test_a_later_run_picks_up_downloaded_covers(store):
    pytest.importorskip("PIL")
    seed.seed(store.data_dir, now=NOW)
    (store.data_dir / "covers" / "1.jpg").write_bytes(b"downloaded")

    seed.seed(store.data_dir, now=NOW)

    assert store.read("books")[0]["cover_path"] == "covers/1.jpg"


JPEG = b"\xff\xd8picture"


def fake_download(monkeypatch, answer):
    """Replace the one network call. `answer` returns bytes or raises for a URL."""
    asked = []
    monkeypatch.setattr(seed, "_fetch", lambda url: asked.append(url) or answer(url))
    return asked


def not_found(url):
    raise HTTPError(url, 404, "Not Found", None, None)


def test_covers_come_from_archive_org_and_are_fetched_once(tmp_path, monkeypatch):
    asked = fake_download(monkeypatch, lambda url: JPEG)

    seed.download_covers(tmp_path)
    seed.download_covers(tmp_path)

    assert len(asked) == len(snapshot())
    assert all(url.startswith("https://archive.org/download/m_covers_") for url in asked)
    assert (tmp_path / "covers" / "1.jpg").read_bytes() == JPEG


@pytest.mark.parametrize(
    ("cover_id", "path"),
    [
        (19797, "m_covers_0000/m_covers_0000_01.tar/0000019797-M.jpg"),
        (10580435, "m_covers_0010/m_covers_0010_58.zip/0010580435-M.jpg"),
    ],
)
def test_archive_org_paths(cover_id, path):
    assert seed._archive_url(cover_id) == f"https://archive.org/download/{path}"


def test_a_cover_missing_from_archive_org_is_asked_of_open_library(tmp_path, monkeypatch):
    asked = fake_download(
        monkeypatch, lambda url: not_found(url) if urlsplit(url).hostname == "archive.org" else JPEG
    )

    seed.download_covers(tmp_path)

    assert asked[1].startswith("https://covers.openlibrary.org/b/id/")
    assert (tmp_path / "covers" / "1.jpg").read_bytes() == JPEG


def test_a_busy_server_is_tried_again_but_never_sends_us_to_the_covers_api(tmp_path, monkeypatch):
    def busy(url):
        raise HTTPError(url, 503, "Busy", None, None)

    asked = fake_download(monkeypatch, busy)

    seed.download_covers(tmp_path)

    assert len(asked) == 10  # 5 books, 2 tries each, then give up
    assert all(urlsplit(url).hostname == "archive.org" for url in asked)
    assert not list((tmp_path / "covers").iterdir())


def test_a_reply_that_is_not_a_picture_is_not_saved(tmp_path, monkeypatch):
    fake_download(monkeypatch, lambda url: b"<html>sorry</html>")

    seed.download_covers(tmp_path)

    assert not list((tmp_path / "covers").iterdir())


def test_no_covers_flag_makes_no_requests(tmp_path, monkeypatch):
    asked = fake_download(monkeypatch, lambda url: JPEG)

    seed.main(["--data-dir", str(tmp_path), "--no-covers"])

    assert asked == []
