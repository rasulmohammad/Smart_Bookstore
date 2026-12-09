import pytest

from smart_bookstore.auth import AccountManager
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def _user(user_id=1, role="RC", status="Active", balance=0, warnings=0, demoted=False):
    return {
        "user_id": user_id,
        "name": f"user{user_id}",
        "role": role,
        "status": status,
        "balance": balance,
        "warnings": warnings,
        "demoted": demoted,
        "created_at": "2026-01-01T00:00:00Z",
    }


# check_status


def test_check_status_returns_status_for_known_user(store):
    store.write("users", [_user(status="Active")])
    assert AccountManager(store).check_status(1) == "Active"


def test_check_status_returns_none_for_unknown_user(store):
    store.write("users", [_user()])
    assert AccountManager(store).check_status(99) is None


# suspend_user


def test_suspend_unknown_user_returns_false(store):
    store.write("users", [_user()])
    assert AccountManager(store).suspend_user(99, "x") is False


def test_suspend_sets_status_and_creates_record(store):
    store.write("users", [_user()])
    mgr = AccountManager(store)

    assert mgr.suspend_user(1, "spam") is True
    assert store.read("users")[0]["status"] == "Suspended"

    records = store.read("suspensions")
    assert len(records) == 1
    rec = records[0]
    assert rec["user_id"] == 1
    assert rec["reason"] == "spam"
    assert rec["reinstated_at"] is None
    assert rec["reinstated_by"] is None


def test_re_suspend_appends_reason_to_open_record(store):
    store.write("users", [_user()])
    mgr = AccountManager(store)
    mgr.suspend_user(1, "spam")

    assert mgr.suspend_user(1, "more spam") is True

    records = store.read("suspensions")
    assert len(records) == 1  # no second record
    assert "spam" in records[0]["reason"] and "more spam" in records[0]["reason"]


# reinstate_user


def test_reinstate_unknown_user_returns_false(store):
    store.write("users", [_user()])
    assert AccountManager(store).reinstate_user(99, by_user_id=42) is False


def test_reinstate_active_user_returns_false(store):
    store.write("users", [_user(status="Active", balance=100)])
    assert AccountManager(store).reinstate_user(1, by_user_id=42) is False


def test_reinstate_requires_positive_balance(store):
    store.write("users", [_user(status="Suspended", balance=0)])
    assert AccountManager(store).reinstate_user(1, by_user_id=42) is False


def test_reinstate_restores_account_and_closes_record(store):
    store.write("users", [_user(status="Active", balance=500, warnings=3)])
    mgr = AccountManager(store)
    mgr.suspend_user(1, "spam")

    assert mgr.reinstate_user(1, by_user_id=42) is True

    user = store.read("users")[0]
    assert user["status"] == "Active"
    assert user["warnings"] == 0

    rec = store.read("suspensions")[0]
    assert rec["reinstated_at"] is not None
    assert rec["reinstated_by"] == 42


# add_warning


def test_add_warning_unknown_user_returns_false(store):
    store.write("users", [_user()])
    assert AccountManager(store).add_warning(99) is False


def test_add_warning_increments_without_penalty(store):
    store.write("users", [_user(role="RC", warnings=0)])
    mgr = AccountManager(store)

    assert mgr.add_warning(1) is True
    user = store.read("users")[0]
    assert user["warnings"] == 1
    assert user["status"] == "Active"


def test_rc_suspended_after_more_than_two_warnings(store):
    store.write("users", [_user(role="RC", warnings=2)])
    mgr = AccountManager(store)

    assert mgr.add_warning(1) is True  # now 3 warnings
    user = store.read("users")[0]
    assert user["warnings"] == 3
    assert user["status"] == "Suspended"


def test_vc_demoted_on_warning(store):
    store.write("users", [_user(role="VC", warnings=0)])
    mgr = AccountManager(store)

    assert mgr.add_warning(1) is True
    user = store.read("users")[0]
    assert user["role"] == "RC"
    assert user["demoted"] is True


# demote_user


def test_demote_unknown_user_returns_false(store):
    store.write("users", [_user()])
    assert AccountManager(store).demote_user(99) is False


def test_demote_non_vc_returns_false(store):
    store.write("users", [_user(role="RC")])
    assert AccountManager(store).demote_user(1) is False


def test_demote_vc_sets_rc_and_demoted_flag(store):
    store.write("users", [_user(role="VC")])
    mgr = AccountManager(store)

    assert mgr.demote_user(1) is True
    user = store.read("users")[0]
    assert user["role"] == "RC"
    assert user["demoted"] is True
