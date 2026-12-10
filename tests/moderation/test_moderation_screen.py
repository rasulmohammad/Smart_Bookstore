"""Issue #39 fixes and the Super-User moderation screen's backend."""

import importlib

import pytest

from smart_bookstore.moderation.controller import ModerationController
from smart_bookstore.storage import JsonStore

SU, BUYER, READER, VISITOR = 1, 2, 3, None


def _user(user_id, name, role="RC"):
    return {
        "user_id": user_id,
        "name": name,
        "role": role,
        "status": "Active",
        "balance": 1000,
        "warnings": 0,
        "demoted": False,
        "created_at": "2026-01-01T00:00:00Z",
    }


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = JsonStore(tmp_path)
    store.write("users", [_user(SU, "sam", "SU"), _user(BUYER, "bea"), _user(READER, "rex")])
    store.write("books", [{"book_id": 5, "title": "Dune", "avg_rating": None}])
    store.write("orders", [{"order_id": 1, "user_id": BUYER, "book_id": 5}])
    store.write("taboo_words", [{"word_id": 1, "word": "bad"}])
    store.write("reviews", [])
    store.write("order_list", [])
    monkeypatch.setattr(importlib.import_module("smart_bookstore.moderation"), "json_store", store)
    for name in (
        "moderation_filter",
        "taboo_word_manager",
        "order_list_policy",
        "review_service",
        "conduct_enforcer",
    ):
        module = importlib.import_module(f"smart_bookstore.moderation.{name}")
        monkeypatch.setattr(module, "json_store", store)
    return store


def _as(user_id):
    return ModerationController(current_user_id=lambda: user_id)


def test_taboo_word_changes_apply_to_the_next_review_without_a_restart(store):
    reader = _as(READER)
    reader.submit_review(None, 5, 4, "a nasty twist")  # creates the long-lived service
    assert _as(SU).add_taboo_word("nasty")["ok"] is True

    reader.submit_review(None, 5, 4, "another nasty twist")

    assert store.read("reviews")[-1]["comment"] == "another ***** twist"


def test_a_word_with_symbols_matches_and_is_masked(store):
    su = _as(SU)
    su.add_taboo_word("a$$")

    assert _as(READER).submit_review(None, 5, 3, "What an A$$ move")["masked"] is True
    assert store.read("reviews")[-1]["comment"] == "What an *** move"


def test_duplicate_words_are_refused_in_any_letter_case_and_removal_ignores_case(store):
    su = _as(SU)

    assert su.add_taboo_word("BAD")["ok"] is False
    assert su.remove_taboo_word("Bad")["ok"] is True
    assert su.get_taboo_words()["words"] == []


@pytest.mark.parametrize("user_id", [BUYER, VISITOR])
def test_only_the_super_user_can_manage_taboo_words(store, user_id):
    api = _as(user_id)

    assert api.add_taboo_word("worse")["ok"] is False
    assert api.remove_taboo_word("bad")["ok"] is False
    assert api.get_taboo_words()["ok"] is False
    assert api.overview()["ok"] is False
    assert [w["word"] for w in store.read("taboo_words")] == ["bad"]


def test_the_reviewer_comes_from_the_session_not_the_page(store):
    assert _as(READER).submit_review(BUYER, 5, 5, "Great")["ok"] is True

    assert store.read("reviews")[0]["user_id"] == READER


@pytest.mark.parametrize("user_id", [VISITOR, SU])
def test_visitors_and_the_super_user_cannot_review(store, user_id):
    assert _as(user_id).submit_review(BUYER, 5, 5, "Great")["ok"] is False
    assert store.read("reviews") == []


def test_a_verified_buyers_rating_counts_twice(store):
    _as(BUYER).submit_review(None, 5, 5, "Loved it")
    result = _as(READER).submit_review(None, 5, 2, "Not for me")

    # (5 * 2 + 2) / 3 = 4.0
    assert result["avg_rating"] == 4.0
    reviews = ModerationController().get_reviews(5)["reviews"]
    assert [(r["reviewer"], r["is_verified_purchase"]) for r in reviews] == [
        ("rex", False),
        ("bea", True),
    ]


def test_a_blocked_review_warns_the_writer_and_shows_only_to_the_super_user(store):
    result = _as(READER).submit_review(None, 5, 1, "bad bad bad bad")

    assert result["ok"] is False
    assert result["blocked"] is True
    assert result["warnings"] == 1
    assert ModerationController().get_reviews(5)["reviews"] == []
    overview = _as(SU).overview()
    assert [r["reviewer"] for r in overview["blocked"]] == ["rex"]
    assert overview["recent"] == []


def test_overview_lists_order_lists_with_titles(store):
    store.write("order_list", [{"book_id": 5, "to_order": True, "no_order": False}])

    overview = _as(SU).overview()

    assert overview["to_order"] == [{"book_id": 5, "title": "Dune", "avg_rating": None}]
    assert overview["no_order"] == []
    assert overview["words"] == ["bad"]
