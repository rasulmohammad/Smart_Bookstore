from datetime import UTC, datetime, timedelta

import pytest

from smart_bookstore.catalog import BrowseTracker
from smart_bookstore.rag_inventory import InventoryManager
from smart_bookstore.storage import JsonStore

SU_ID = 99


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def make_manager(store, to_order=(), min_age=0):
    return InventoryManager(store, BrowseTracker(store), lambda: to_order, SU_ID, min_age)


def fields(**changes):
    return {
        "title": "Dune",
        "author": "Frank Herbert",
        "category": "Science Fiction",
        "year": 1965,
        "price_cents": 1299,
        "stock": 4,
        **changes,
    }


def add_books(manager, count):
    for number in range(1, count + 1):
        assert manager.add_book(fields(title=f"Book {number}"))["ok"]


def actions(store):
    return [(e["log_id"], e["book_id"], e["action"]) for e in store.read("inventory_log")]


def test_add_book_saves_the_record_and_logs_it(store):
    result = make_manager(store).add_book(fields(title="  Dune "))

    assert result["ok"] is True
    assert store.read("books") == [
        {"book_id": 1, **fields(), "cover_path": None, "avg_rating": None, "is_active": True}
    ]
    assert actions(store) == [(1, 1, "add")]
    assert store.read("inventory_log")[0]["performed_by"] == SU_ID


@pytest.mark.parametrize(
    "change",
    [
        {"title": " "},
        {"author": None},
        {"category": ""},
        {"year": "1965"},
        {"price_cents": 0},
        {"price_cents": -1},
        {"price_cents": 12.99},
        {"price_cents": True},
        {"stock": -1},
        {"stock": None},
    ],
)
def test_invalid_field_saves_nothing(store, change):
    result = make_manager(store).add_book(fields(**change))

    assert result["ok"] is False
    assert len(result["errors"]) == 1
    assert store.read("books") is None
    assert store.read("inventory_log") is None


def test_validate_reports_every_missing_field(store):
    assert len(make_manager(store).validate_fields({})) == 6


def test_duplicate_is_offered_as_a_stock_update(store):
    manager = make_manager(store)
    manager.add_book(fields())
    again = fields(title="dune", author="FRANK  Herbert", price_cents=1, stock=3)

    result = manager.add_book(again)
    assert (result["ok"], result["duplicate_of"]) == (False, 1)
    assert store.read("books")[0]["stock"] == 4

    assert manager.add_book({**again, "add_to_existing": True})["ok"] is True
    (book,) = store.read("books")
    assert (book["stock"], book["price_cents"]) == (7, 1299)


def test_remove_keeps_the_record_and_never_reuses_its_id(store):
    manager = make_manager(store)
    manager.add_book(fields())

    assert manager.remove_book(1) is True
    assert store.read("books")[0]["is_active"] is False
    assert manager.remove_book(1) is False
    assert manager.remove_book(404) is False

    assert manager.add_book(fields())["book"]["book_id"] == 2
    assert actions(store) == [(1, 1, "add"), (2, 1, "remove"), (3, 2, "add")]


def test_auto_prune_suggests_least_viewed_without_removing(store):
    manager = make_manager(store)
    add_books(manager, 3)
    BrowseTracker(store).log_view(None, 1)

    assert manager.auto_prune(2) == [2, 3]
    assert all(book["is_active"] for book in store.read("books"))

    assert manager.remove_book(2, action="prune") is True
    assert actions(store)[-1] == (4, 2, "prune")


def test_auto_prune_skips_to_order_and_removed_books(store):
    manager = make_manager(store, to_order=[2])
    add_books(manager, 4)
    manager.remove_book(1)

    assert manager.auto_prune(2) == [3]
    assert manager.auto_prune(1) == []
    assert manager.auto_prune(0) == []


def test_auto_prune_skips_new_books_by_default(store):
    """Book 1 is new, book 2 is old but restocked today, book 3 has no log entry."""
    manager = InventoryManager(store, BrowseTracker(store), list, SU_ID)
    add_books(manager, 3)
    assert manager.auto_prune(3) == []

    manager.add_book(fields(title="Book 2", add_to_existing=True))
    log = [entry for entry in store.read("inventory_log") if entry["book_id"] != 3]
    now = datetime.now(UTC)
    log[0]["timestamp"] = (now - timedelta(days=29)).isoformat()
    log[1]["timestamp"] = (now - timedelta(days=31)).isoformat()
    store.write("inventory_log", log)
    for book_id in (2, 2, 3):
        BrowseTracker(store).log_view(None, book_id)

    assert manager.auto_prune(1) == [3]
    assert manager.auto_prune(3) == [3, 2]


def test_failed_catalog_write_changes_nothing(store, monkeypatch):
    manager = make_manager(store)
    manager.add_book(fields())
    before = store.read("books"), store.read("inventory_log")
    real_write = store.write

    def fail_on_books(name, data):
        if name == "books":
            raise OSError("disk full")
        real_write(name, data)

    monkeypatch.setattr(store, "write", fail_on_books)
    with pytest.raises(OSError, match="disk full"):
        manager.remove_book(1)

    assert (store.read("books"), store.read("inventory_log")) == before
