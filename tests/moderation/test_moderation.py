import importlib

import pytest

from smart_bookstore.storage.json_store import JsonStore


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Use temporary JSON files for testing."""
    test_store = JsonStore(tmp_path)

    test_store.write("reviews", [])

    test_store.write(
        "taboo_words",
        [
            {"word_id": 1, "word": "bad"},
            {"word_id": 2, "word": "terrible"},
        ],
    )

    test_store.write("order_list", [])

    test_store.write(
        "books",
        [
            {"book_id": "b1", "avg_rating": 4.5},
            {"book_id": "b2", "avg_rating": 1.5},
        ],
    )

    # Replace json_store in each module with the temporary store
    module_names = [
        "moderation_filter",
        "taboo_word_manager",
        "order_list_policy",
        "review_service",
    ]

    for name in module_names:
        module = importlib.import_module(f"smart_bookstore.moderation.{name}")
        monkeypatch.setattr(module, "json_store", test_store)

    return test_store


def test_moderation_filter(store):
    from smart_bookstore.moderation import moderation_filter as module

    moderation = module.ModerationFilter()

    assert moderation.scan_text("This is bad") is True
    assert moderation.scan_text("This is good") is False

    assert moderation.count_taboo("bad and terrible") == 2

    assert moderation.mask_words("This is bad") == "This is ***"


def test_taboo_word_manager_add(store):
    from smart_bookstore.moderation import taboo_word_manager as module

    manager = module.TabooWordManager()

    assert manager.add_word("awful") is True
    assert "awful" in manager.get_taboo_words()

    data = store.read("taboo_words")

    assert len(data) == 3
    assert data[-1]["word"] == "awful"
    assert data[-1]["word_id"] == 3


def test_taboo_word_manager_remove(store):
    from smart_bookstore.moderation import taboo_word_manager as module

    manager = module.TabooWordManager()

    assert manager.remove_word("bad") is True
    assert "bad" not in manager.get_taboo_words()

    assert manager.remove_word("unknown") is False


def test_order_list_policy(store):
    from smart_bookstore.moderation import order_list_policy as module

    policy = module.OrderListPolicy()

    assert policy.evaluate_book("b1") is True
    assert policy.evaluate_book("b2") is True

    assert "b1" in policy.get_to_order()
    assert "b2" in policy.get_no_order()


def test_order_list_policy_updates_existing_record(store):
    from smart_bookstore.moderation import order_list_policy as module

    policy = module.OrderListPolicy()

    policy.evaluate_book("b1")

    # Change the book's rating
    books = store.read("books")
    books[0]["avg_rating"] = 1.5
    store.write("books", books)

    policy.evaluate_book("b1")

    data = store.read("order_list")
    b1_records = [item for item in data if item["book_id"] == "b1"]

    assert len(b1_records) == 1
    assert b1_records[0]["to_order"] is False
    assert b1_records[0]["no_order"] is True


def test_review_service_submit_review(store):
    from smart_bookstore.moderation import review_service as module

    service = module.ReviewService()

    assert service.submit_review("u1", "b1", 5, "Good book") is True

    reviews = store.read("reviews")

    assert len(reviews) == 1
    assert reviews[0]["user_id"] == "u1"
    assert reviews[0]["book_id"] == "b1"
    assert reviews[0]["rating"] == 5


def test_review_service_blocks_comment(store, monkeypatch):
    from smart_bookstore.moderation import review_service as module

    service = module.ReviewService()

    monkeypatch.setattr(
        service.conduct_enforcer,
        "on_blocked",
        lambda user: None,
    )

    result = service.submit_review(
        "u1",
        "b1",
        1,
        "bad bad bad bad",
    )

    assert result is False
    # Kept for the Super-User's moderation screen, without the text, and never published.
    saved = store.read("reviews")
    assert len(saved) == 1
    assert saved[0]["blocked"] is True
    assert saved[0]["comment"] is None
    assert service.get_reviews("b1") == []

    # if AccountManager didn't implement, please use test code below
    """def test_review_service_blocks_comment(store, monkeypatch):
    from src.smart_bookstore.moderation import ReviewService as module
    
    service = module.ReviewService()

    monkeypatch.setattr(
        service.conduct_enforcer,
        "on_blocked",
        lambda user: None,
    )

    result = service.submit_review(
        user="u1",
        book="b1",
        star=5,
        text="bad terrible bad terrible"
    )

    assert result is False
    assert service.reviews == []"""


def test_review_service_masks_comment(store):
    from smart_bookstore.moderation import review_service as module

    service = module.ReviewService()

    assert service.submit_review("u1", "b1", 4, "bad book") is True

    reviews = store.read("reviews")

    assert reviews[0]["comment"] == "*** book"


def test_review_service_get_reviews(store):
    from smart_bookstore.moderation import review_service as module

    service = module.ReviewService()

    service.submit_review("u1", "b1", 5, "Good book")
    service.submit_review("u2", "b2", 3, "Normal book")

    reviews = service.get_reviews("b1")

    assert len(reviews) == 1
    assert reviews[0]["book_id"] == "b1"
    assert reviews[0]["comment"] == "Good book"


def test_review_service_updates_average_rating(store):
    from smart_bookstore.moderation import review_service as module

    service = module.ReviewService()

    service.submit_review("u1", "b1", 4, "Good")
    service.submit_review("u2", "b1", 2, "Okay")

    books = store.read("books")
    book = next(item for item in books if item["book_id"] == "b1")

    assert book["avg_rating"] == 3.0
