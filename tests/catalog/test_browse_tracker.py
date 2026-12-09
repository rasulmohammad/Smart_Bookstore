from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from smart_bookstore.catalog.browse_tracker import BrowseTracker


def test_views_persist_with_integer_ids_and_optional_user(catalog_store):
    tracker = BrowseTracker(catalog_store)

    assert tracker.log_view(None, 5) is True
    assert tracker.log_view(7, 11) is True
    assert tracker.log_view(7, 999) is False

    reopened = BrowseTracker(catalog_store)
    history = reopened.get_history(7)
    assert [(view["view_id"], view["user_id"], view["book_id"]) for view in history] == [(2, 7, 11)]
    assert datetime.fromisoformat(history[0]["viewed_at"]).tzinfo == UTC
    assert reopened.get_history(None) == []
    assert reopened.view_counts() == {5: 1, 11: 1}


def test_history_orders_mixed_utc_timestamps_and_breaks_ties_by_id(catalog_store):
    catalog_store.write(
        "browse_log",
        [
            {"view_id": 3, "book_id": 30, "user_id": 7, "viewed_at": "2026-12-04T20:30:00.1Z"},
            {"view_id": 1, "book_id": 5, "user_id": 7, "viewed_at": "2026-12-04T20:30:00Z"},
            {
                "view_id": 4,
                "book_id": 20,
                "user_id": 7,
                "viewed_at": "2026-12-04T20:30:00.100000+00:00",
            },
            {"view_id": 5, "book_id": 11, "user_id": 8, "viewed_at": "2026-12-04T20:30:01Z"},
        ],
    )

    assert [view["view_id"] for view in BrowseTracker(catalog_store).get_history(7)] == [4, 3, 1]


def test_least_viewed_includes_zero_view_books_and_excludes_removed_books(catalog_store):
    tracker = BrowseTracker(catalog_store)
    tracker.log_view(7, 5)
    tracker.log_view(None, 5)
    tracker.log_view(7, 20)
    tracker.log_view(7, 30)

    books = [book for book in catalog_store.read("books") if book["book_id"] != 30]
    catalog_store.write("books", books)

    assert tracker.least_viewed(8) == [11, 40, 45, 50, 20, 5]
    assert tracker.least_viewed(2) == [11, 40]
    assert tracker.least_viewed(0) == []


def test_concurrent_tracker_instances_preserve_every_view(catalog_store):
    trackers = [BrowseTracker(catalog_store) for _ in range(2)]

    def visit(i):
        return trackers[i % 2].log_view(7, 5)

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(pool.map(visit, range(16)))

    view_ids = sorted(view["view_id"] for view in trackers[0].get_history(7))
    assert view_ids == list(range(1, 17))
