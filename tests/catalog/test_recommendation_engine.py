import pytest

from smart_bookstore.catalog import BrowseTracker, RecommendationEngine, SearchService
from smart_bookstore.storage import JsonStore


def test_global_top3_combines_activity_and_breaks_ties_by_book_id(catalog_store):
    tracker = BrowseTracker(catalog_store)
    tracker.log_view(None, 5)
    tracker.log_view(None, 5)
    tracker.log_view(7, 11)
    tracker.log_view(8, 20)
    purchases = [
        {"user_id": 7, "book_id": 11},
        {"user_id": 7, "book_id": 20},
        {"user_id": 8, "book_id": 20},
        *[{"user_id": 8, "book_id": 999}] * 4,
    ]
    engine = RecommendationEngine(SearchService(catalog_store), tracker, lambda: iter(purchases))

    assert [book["book_id"] for book in engine.global_top3()] == [20, 5, 11]


@pytest.mark.parametrize("role", ["RC", "VC"])
def test_customer_ranking_weights_purchases_and_omits_titles_already_bought(catalog_store, role):
    tracker = BrowseTracker(catalog_store)
    tracker.log_view(7, 5)
    tracker.log_view(7, 11)
    tracker.log_view(7, 40)
    tracker.log_view(None, 50)
    tracker.log_view(8, 50)
    tracker.log_view(7, 50)
    catalog_store.write(
        "books", [book for book in catalog_store.read("books") if book["book_id"] != 50]
    )
    purchases = [{"user_id": 7, "book_id": 20}, {"user_id": 8, "book_id": 11}]
    engine = RecommendationEngine(SearchService(catalog_store), tracker, lambda: iter(purchases))

    assert [book["book_id"] for book in engine.personal_top3(7)] == [40, 45, 5]
    assert [book["book_id"] for book in engine.get_top3({"role": role, "user_id": 7})] == [
        40,
        45,
        5,
    ]


@pytest.mark.parametrize(
    "user", [None, {"role": "VS", "user_id": None}, {"role": "SU", "user_id": 7}]
)
def test_visitor_and_super_user_see_store_wide_picks(catalog_store, user):
    tracker = BrowseTracker(catalog_store)
    tracker.log_view(7, 50)
    tracker.log_view(None, 45)
    tracker.log_view(None, 45)
    engine = RecommendationEngine(SearchService(catalog_store), tracker, lambda: iter(()))

    assert [book["book_id"] for book in engine.get_top3(user)] == [45, 50, 5]


def test_fallback_reuses_purchase_and_view_snapshots(catalog_store, monkeypatch):
    catalog = SearchService(catalog_store)
    tracker = BrowseTracker(catalog_store, catalog=catalog)
    tracker.log_view(None, 45)
    tracker.log_view(None, 45)
    purchases = iter([iter([{"user_id": 7, "book_id": 50}, {"user_id": 8, "book_id": 40}])])
    engine = RecommendationEngine(catalog, tracker, lambda: next(purchases))

    read = catalog_store.read
    browse_log_reads = 0

    def record_read(name, default=None):
        nonlocal browse_log_reads
        if name == "browse_log":
            browse_log_reads += 1
        return read(name, default)

    monkeypatch.setattr(catalog_store, "read", record_read)

    assert [book["book_id"] for book in engine.get_top3({"role": "RC", "user_id": 7})] == [
        45,
        40,
        50,
    ]
    assert browse_log_reads == 1


def test_does_not_fill_a_short_personal_list_with_global_picks(catalog_store):
    tracker = BrowseTracker(catalog_store)
    tracker.log_view(7, 50)
    tracker.log_view(None, 5)
    engine = RecommendationEngine(SearchService(catalog_store), tracker, lambda: iter(()))

    assert [book["book_id"] for book in engine.get_top3({"role": "VC", "user_id": 7})] == [50]


def test_empty_catalog_has_no_recommendations(tmp_path):
    store = JsonStore(tmp_path)
    tracker = BrowseTracker(store)
    engine = RecommendationEngine(SearchService(store), tracker, lambda: iter(()))

    assert engine.global_top3() == []
    assert engine.get_top3({"role": "RC", "user_id": 7}) == []
