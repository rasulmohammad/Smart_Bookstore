"""UC-03: the SU lists suspended accounts and reinstates them."""

import pytest

from smart_bookstore.auth import controller
from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.auth.admin import main, make_su
from smart_bookstore.auth.biometric_auth import Session
from smart_bookstore.storage import JsonStore

SU, BROKE, FUNDED, ACTIVE = 1, 2, 3, 4


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, "_DATA_DIR", tmp_path)
    store = JsonStore(tmp_path)
    store.write(
        "users",
        [
            _user(SU, "sam", role="SU"),
            _user(BROKE, "bo"),
            _user(FUNDED, "fay", balance=500),
            _user(ACTIVE, "al"),
        ],
    )
    accounts = AccountManager(store)
    accounts.suspend_user(BROKE, "Negative balance")
    accounts.suspend_user(FUNDED, "More than 2 warnings")
    return store


def _user(user_id, name, role="RC", balance=0):
    return {
        "user_id": user_id,
        "name": name,
        "role": role,
        "status": "Active",
        "balance": balance,
        "warnings": 0,
        "demoted": False,
        "created_at": "2026-01-01T00:00:00Z",
    }


def _signed_in(user_id, role):
    api = controller.AuthController()
    api._session = Session(user_id, role, "t")
    return api


@pytest.mark.parametrize("session", [None, (ACTIVE, "RC")])
def test_only_an_su_can_list_or_reinstate(store, session):
    api = _signed_in(*session) if session else controller.AuthController()

    assert api.list_suspended()["ok"] is False
    assert api.reinstate(FUNDED)["ok"] is False
    assert AccountManager(store).check_status(FUNDED) == "Suspended"


def test_a_suspended_su_loses_access(store):
    api = _signed_in(SU, "SU")
    AccountManager(store).suspend_user(SU, "x")

    assert api.list_suspended()["ok"] is False


def test_list_shows_suspended_accounts_with_reinstatable_first(store):
    res = _signed_in(SU, "SU").list_suspended()

    assert res["ok"] is True
    assert [a["name"] for a in res["accounts"]] == ["fay", "bo"]
    fay = res["accounts"][0]
    assert fay["user_id"] == FUNDED
    assert fay["balance"] == 500
    assert fay["warnings"] == 0
    assert fay["reason"] == "More than 2 warnings"
    assert fay["suspended_at"]


def test_reinstate_records_the_su(store):
    api = _signed_in(SU, "SU")

    assert api.reinstate(FUNDED) == {"ok": True}
    assert AccountManager(store).check_status(FUNDED) == "Active"
    record = next(r for r in store.read("suspensions") if r["user_id"] == FUNDED)
    assert record["reinstated_by"] == SU


def test_reinstate_needs_a_balance_above_zero(store):
    res = _signed_in(SU, "SU").reinstate(BROKE)

    assert res["ok"] is False
    assert "above $0" in res["error"]
    assert AccountManager(store).check_status(BROKE) == "Suspended"


def test_make_su_changes_only_that_account(store):
    assert make_su(store, "AL") == ACTIVE
    roles = {u["name"]: u["role"] for u in store.read("users")}
    assert roles == {"sam": "SU", "bo": "RC", "fay": "RC", "al": "SU"}


def test_make_su_unknown_name_raises(store):
    with pytest.raises(ValueError, match="no account named"):
        make_su(store, "nobody")


def test_cli_make_su_keeps_the_account(store, tmp_path, monkeypatch):
    monkeypatch.setattr("smart_bookstore.auth.admin._DATA_DIR", tmp_path)

    assert main(["al", "--make-su", "--yes"]) == 0
    assert next(u for u in store.read("users") if u["name"] == "al")["role"] == "SU"
