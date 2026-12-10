"""Password sign-in for the demo Super-User, and the event A notifications it reviews."""

import pytest

from smart_bookstore.auth import controller
from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.controller import TransactionController

CUSTOMER = 1


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, "_DATA_DIR", tmp_path)
    store = JsonStore(tmp_path)
    store.write(
        "users",
        [
            {
                "user_id": CUSTOMER,
                "name": "cam",
                "role": "RC",
                "status": "Active",
                "balance": -400,
                "warnings": 0,
                "demoted": False,
                "created_at": "2026-01-01T00:00:00Z",
            }
        ],
    )
    AccountManager(store).suspend_user(CUSTOMER, "Negative balance")
    return store


def _admin():
    api = controller.AuthController()
    assert api.admin_login("GMI")["ok"] is True
    return api


def test_the_right_password_creates_and_signs_in_the_admin_super_user(store):
    api = controller.AuthController()

    result = api.admin_login("GMI")

    assert result == {"ok": True, "user_id": 2, "role": "SU", "name": "admin"}
    who = api.whoami()
    assert (who["authenticated"], who["role"], who["name"]) == (True, "SU", "admin")
    # Signing in again reuses the same account.
    api.logout()
    assert api.admin_login("GMI")["user_id"] == 2
    assert [u["name"] for u in store.read("users")] == ["cam", "admin"]


@pytest.mark.parametrize("password", ["", "gmi", "GMI ", None])
def test_a_wrong_password_is_refused(store, password):
    api = controller.AuthController()

    assert api.admin_login(password) == {"ok": False, "error": "Wrong password."}
    assert api.whoami()["authenticated"] is False


def test_the_admin_username_is_reserved(store):
    assert controller.AuthController().set_username("Admin")["ok"] is False


def test_a_deposit_above_zero_notifies_the_admin_who_reinstates(store):
    txn = TransactionController(data_dir=controller._DATA_DIR)
    admin = _admin()
    assert admin.list_notifications()["notifications"] == []

    txn.deposit(CUSTOMER, 300)  # still below $0: no notification
    assert admin.list_notifications()["notifications"] == []
    txn.deposit(CUSTOMER, 500)
    txn.deposit(CUSTOMER, 100)  # only one open notification per user

    notes = admin.list_notifications()["notifications"]
    assert [(n["name"], n["balance"]) for n in notes] == [("cam", 500)]
    assert notes[0]["notified_at"]
    assert len(store.read("notifications")) == 1

    assert admin.reinstate(CUSTOMER)["ok"] is True
    assert admin.list_notifications()["notifications"] == []
    assert store.read("notifications")[0]["resolved_by"] == 2


def test_only_a_super_user_can_list_notifications(store):
    assert controller.AuthController().list_notifications()["ok"] is False


def test_whoami_reports_the_current_role_after_a_promotion(store):
    users = store.read("users")
    users[0].update(status="Active", balance=100)
    store.write("users", users)
    customer = controller.AuthController()
    customer._session = controller.Session(CUSTOMER, "RC", "t", "cam")

    users[0]["role"] = "VC"
    store.write("users", users)

    assert customer.whoami()["role"] == "VC"
