import pytest

from smart_bookstore.auth import BiometricAuth, FaceRecognizer, Session
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def _add_user(store, user_id=1, face=b"alice", status="Active", role="RC"):
    users = store.read("users", default=[])
    users.append(
        {
            "user_id": user_id,
            "name": f"user{user_id}",
            "role": role,
            "status": status,
            "balance": 0,
            "warnings": 0,
            "demoted": False,
            "created_at": "2026-01-01T00:00:00Z",
        }
    )
    store.write("users", users)
    FaceRecognizer(store).train_model([(user_id, face)])


def _auth(store, tmp_path):
    return BiometricAuth(store, tmp_path, FaceRecognizer(store))


def test_login_without_any_input_reports_no_devices(store, tmp_path):
    assert _auth(store, tmp_path).login(None, None) == "No camera or microphone found"


def test_login_with_voice_only_fails_since_voice_is_disabled(store, tmp_path):
    assert _auth(store, tmp_path).login(None, b"voice") == "Biometric Verification Failed"


def test_login_unknown_face_fails(store, tmp_path):
    _add_user(store, 1, face=b"alice")
    assert _auth(store, tmp_path).login(b"stranger") == "Biometric Verification Failed"


def test_login_success_returns_session(store, tmp_path):
    _add_user(store, 1, face=b"alice", role="VC")
    result = _auth(store, tmp_path).login(b"alice")

    assert isinstance(result, Session)
    assert result.user_id == 1
    assert result.role == "VC"
    assert result.login_time  # timestamp is set


def test_login_suspended_returns_notice_with_reason(store, tmp_path):
    _add_user(store, 1, face=b"alice", status="Suspended")
    store.write(
        "suspensions",
        [
            {
                "suspension_id": 1,
                "user_id": 1,
                "reason": "spam",
                "suspended_at": "2026-01-01T00:00:00Z",
                "reinstated_at": None,
                "reinstated_by": None,
            }
        ],
    )

    assert _auth(store, tmp_path).login(b"alice") == "Account suspended: spam"
