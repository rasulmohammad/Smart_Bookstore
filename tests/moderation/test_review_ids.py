"""The webview may send IDs as text. Books, orders and users store them as ints."""

import importlib

import pytest

from smart_bookstore.moderation.controller import ModerationController
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = JsonStore(tmp_path)
    store.write("books", [{"book_id": 5, "avg_rating": None}])
    store.write(
        "orders",
        [{"order_id": 1, "user_id": 7, "book_id": 5, "price_paid_cents": 1, "ordered_at": "x"}],
    )
    for name in ("moderation_filter", "order_list_policy", "review_service"):
        module = importlib.import_module(f"smart_bookstore.moderation.{name}")
        monkeypatch.setattr(module, "json_store", store)
    return store


@pytest.mark.parametrize("ids", [(7, 5), ("7", "5")])
def test_review_by_a_buyer_is_verified_and_updates_the_rating(store, ids):
    controller = ModerationController()

    assert controller.submit_review(*ids, 4, "Good book")["ok"] is True

    saved = store.read("reviews")[0]
    assert (saved["user_id"], saved["book_id"]) == (7, 5)
    assert saved["is_verified_purchase"] is True
    assert store.read("books")[0]["avg_rating"] == 4
    assert len(controller.get_reviews("5")["reviews"]) == 1
