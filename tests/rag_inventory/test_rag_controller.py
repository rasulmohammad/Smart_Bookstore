import pytest

from smart_bookstore.rag_inventory.controller import RagController
from smart_bookstore.rag_inventory.rag_assistant import ACCESS_DENIED, SOURCE_RAG

USERS = [
    {"user_id": 1, "role": "SU", "status": "Active"},
    {"user_id": 2, "role": "RC", "status": "Active"},
    {"user_id": 3, "role": "SU", "status": "Suspended"},
]
BOOK = {
    "title": "Dune",
    "author": "Frank Herbert",
    "category": "SF",
    "year": 1965,
    "price_cents": 999,
    "stock": 2,
}


@pytest.fixture
def session():
    return {"user_id": None}


@pytest.fixture
def controller(store, ollama, documents, session):
    store.write("users", USERS)
    return RagController(
        store=store,
        current_user_id=lambda: session["user_id"],
        ollama=ollama,
        documents_dir=documents,
        get_to_order=lambda: [2],
    )


def test_visitor_can_ask_and_the_index_is_built_on_first_question(controller, ollama):
    ollama.answers = ["Use your face and voice."]
    result = controller.ask("How do I sign in with my face?")

    assert result == {
        "ok": True,
        "answer": "Use your face and voice.",
        "source": SOURCE_RAG,
        "sources": ["Store guide"],
    }
    assert controller.status() == {"ok": True, "online": True, "documents": 4}


@pytest.mark.parametrize("user_id", [None, 2, 3])
def test_role_comes_from_users_json_not_the_page(controller, session, user_id):
    session["user_id"] = user_id
    assert controller.ask("total revenue")["answer"] == ACCESS_DENIED


@pytest.mark.parametrize("text", ["", "   ", None, "x" * 1001])
def test_bad_question_is_rejected(controller, text):
    assert controller.ask(text)["ok"] is False


def test_ask_still_answers_when_ollama_goes_offline(controller, ollama, session):
    session["user_id"] = 2
    controller.ask("deposit")
    ollama.online = False
    result = controller.ask("What does an overdraft cost?")
    assert result["ok"] is True
    assert "overdraft costs a fine" in result["answer"]


@pytest.mark.parametrize("user_id", [None, 2, 3])
def test_inventory_is_super_user_only(controller, session, store, user_id):
    session["user_id"] = user_id
    for result in (
        controller.list_books(),
        controller.add_book(BOOK),
        controller.remove_book(1),
        controller.suggest_prune(3),
        controller.prune(3, [1]),
    ):
        assert result["ok"] is False
    assert store.read("books") is None


def test_su_adds_lists_and_removes_books(controller, session, store):
    session["user_id"] = 1
    assert controller.add_book(BOOK)["ok"] is True
    duplicate = controller.add_book(BOOK)
    assert (duplicate["ok"], duplicate["duplicate_of"]) == (False, 1)
    assert controller.add_book({**BOOK, "add_to_existing": True})["book"]["stock"] == 4
    bad = controller.add_book({**BOOK, "price_cents": 0})
    assert bad["ok"] is False and "Price" in bad["error"]

    assert [b["title"] for b in controller.list_books()["books"]] == ["Dune"]
    assert controller.remove_book(1) == {"ok": True}
    assert controller.remove_book(1)["ok"] is False
    assert controller.remove_book("1")["ok"] is False
    assert controller.list_books()["books"] == []
    assert store.read("inventory_log")[0]["performed_by"] == 1


def test_prune_only_removes_books_that_are_still_suggested(controller, session, store):
    session["user_id"] = 1
    store.write("books", [{**BOOK, "book_id": i, "title": f"B{i}"} for i in (1, 2, 3, 4)])

    suggested = [b["book_id"] for b in controller.suggest_prune(3)["books"]]
    assert suggested == [1, 3]
    result = controller.prune(3, [1, 2, 4, 1])
    assert result == {"ok": True, "removed": [1], "skipped": 2}
    assert [e["action"] for e in store.read("inventory_log")] == ["prune"]

    for n in (0, 51, "3"):
        assert controller.suggest_prune(n)["ok"] is False
    assert controller.prune(3, [])["ok"] is False


def make_controller(store, ollama, documents, session, dev_mode):
    return RagController(
        store=store,
        current_user_id=lambda: session["user_id"],
        ollama=ollama,
        documents_dir=documents,
        get_to_order=list,
        dev_mode=dev_mode,
    )


def test_role_switch_is_refused_outside_developer_mode(store, ollama, documents, session):
    store.write("users", USERS)
    session["user_id"] = 2
    controller = make_controller(store, ollama, documents, session, dev_mode=False)

    assert controller.dev_options() == {"ok": True, "enabled": False}
    assert controller.set_test_role("SU")["ok"] is False
    assert controller.list_books()["ok"] is False


def test_test_role_applies_to_this_subsystem_only_and_is_not_saved(
    store, ollama, documents, session
):
    store.write("users", USERS)
    session["user_id"] = 2
    controller = make_controller(store, ollama, documents, session, dev_mode=True)
    assert controller.dev_options() == {
        "ok": True,
        "enabled": True,
        "real_role": "RC",
        "role": "RC",
    }

    result = controller.set_test_role("SU")
    assert (result["real_role"], result["role"]) == ("RC", "SU")
    assert controller.list_books()["ok"] is True
    assert controller.ask("total revenue")["source"] is not None
    assert store.read("users") == USERS

    assert controller.set_test_role("VS")["role"] == "VS"
    assert controller.ask("total revenue")["answer"] == ACCESS_DENIED
    assert controller.set_test_role(None)["role"] == "RC"
    assert controller.set_test_role("XX")["ok"] is False


def test_test_role_does_not_carry_over_to_another_user(store, ollama, documents, session):
    store.write("users", USERS)
    controller = make_controller(store, ollama, documents, session, dev_mode=True)
    assert controller.set_test_role("SU")["ok"] is False  # signed out

    session["user_id"] = 2
    controller.set_test_role("SU")
    session["user_id"] = 1
    controller.set_test_role(None)
    session["user_id"] = 2
    assert controller.dev_options()["role"] == "RC"

    controller.set_test_role("SU")
    store.write("users", [*USERS, {"user_id": 4, "role": "RC", "status": "Active"}])
    session["user_id"] = 4
    assert controller.dev_options()["role"] == "RC"
    assert controller.list_books()["ok"] is False


def test_developer_mode_comes_from_the_environment(store, ollama, documents, session, monkeypatch):
    monkeypatch.setenv("SMART_BOOKSTORE_DEV", "1")
    assert make_controller(store, ollama, documents, session, None)._dev_mode is True
    monkeypatch.setenv("SMART_BOOKSTORE_DEV", "0")
    assert make_controller(store, ollama, documents, session, None)._dev_mode is False
    monkeypatch.delenv("SMART_BOOKSTORE_DEV")
    assert make_controller(store, ollama, documents, session, None)._dev_mode is False


def test_balance_comes_from_users_json_for_the_signed_in_user(controller, session, store):
    store.write("users", [{"user_id": 2, "role": "RC", "status": "Active", "balance": 2550}])
    session["user_id"] = 2
    assert controller.ask("What's my balance?")["answer"] == "Your balance is $25.50."

    session["user_id"] = None
    assert controller.ask("What's my balance?")["answer"] == "Sign in to see your balance."
