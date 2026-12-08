"""Delete an account by name through the admin CLI helper.

`delete_account` removes a user and every record that references them, so a
demo can start from scratch, while leaving other users and the raw sample
folders untouched. It never receives a data dir, so by construction it cannot
touch the face/voice sample files on disk.
"""

import pytest

from smart_bookstore.auth.admin import delete_account
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def _user(user_id, name):
    return {
        "user_id": user_id,
        "name": name,
        "role": "RC",
        "status": "Active",
        "balance": 0,
        "warnings": 0,
        "demoted": False,
        "created_at": "2026-01-01T00:00:00Z",
    }


def _seed(store):
    store.write("users", [_user(1, "alice"), _user(2, "bob")])
    store.write(
        "biometric_profiles", [{"user_id": 1, "face_label": 1}, {"user_id": 2, "face_label": 2}]
    )
    store.write(
        "suspensions",
        [
            {
                "suspension_id": 1,
                "user_id": 1,
                "reason": "x",
                "suspended_at": "x",
                "reinstated_at": None,
                "reinstated_by": None,
            }
        ],
    )
    store.write("face_index", [{"user_id": 1, "vector": [1.0]}, {"user_id": 2, "vector": [1.0]}])
    store.write(
        "voice_index",
        [
            {"user_id": 1, "vector": [1.0]},
            {"user_id": 1, "vector": [1.0]},  # alice enrolled two clips
            {"user_id": 2, "vector": [1.0]},
        ],
    )
    store.write(
        "auth_log",
        [
            {"user_id": 1, "outcome": "success"},
            {"user_id": None, "outcome": "no_devices"},  # a user-less rejection row
            {"user_id": 2, "outcome": "success"},
        ],
    )


def test_delete_removes_only_that_user(store):
    _seed(store)
    summary = delete_account(store, "alice")

    assert summary["user_id"] == 1
    assert [u["user_id"] for u in store.read("users")] == [2]
    assert [p["user_id"] for p in store.read("biometric_profiles")] == [2]
    assert store.read("suspensions") == []
    assert [e["user_id"] for e in store.read("face_index")] == [2]
    assert [e["user_id"] for e in store.read("voice_index")] == [2]
    # auth_log keeps user 2 and the user-less rejection row, drops only alice's.
    assert [e["user_id"] for e in store.read("auth_log")] == [None, 2]


def test_delete_is_case_insensitive(store):
    _seed(store)
    assert delete_account(store, "ALICE")["user_id"] == 1


def test_delete_reports_removed_counts(store):
    _seed(store)
    removed = delete_account(store, "alice")["removed"]
    assert removed["voice_index"] == 2  # both enrolled clips
    assert removed["face_index"] == 1
    assert removed["auth_log"] == 1
    assert removed["suspensions"] == 1


def test_delete_unknown_name_raises(store):
    _seed(store)
    with pytest.raises(ValueError, match="no account named"):
        delete_account(store, "nobody")


def test_delete_ambiguous_name_raises(store):
    store.write("users", [_user(1, "sam"), _user(2, "Sam")])
    with pytest.raises(ValueError, match="more than one"):
        delete_account(store, "sam")
