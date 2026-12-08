import pytest

from smart_bookstore.auth import BiometricAuth, FaceRecognizer, Session, VoiceClassifier
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def _add_user(store, user_id=1, face=b"alice", voice=None, status="Active", role="RC"):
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
    if face is not None:
        FaceRecognizer(store).train_model([(user_id, face)])
    if voice is not None:
        VoiceClassifier(store).train_model([(user_id, voice)])


def _auth(store, tmp_path):
    return BiometricAuth(store, tmp_path, FaceRecognizer(store))


def test_login_without_any_input_reports_no_devices(store, tmp_path):
    assert _auth(store, tmp_path).login(None, None) == "No camera or microphone found"


def test_login_unknown_face_fails(store, tmp_path):
    _add_user(store, 1, face=b"alice")
    assert _auth(store, tmp_path).login(b"stranger") == "Biometric Verification Failed"


def test_login_face_only_succeeds_when_no_mic(store, tmp_path):
    # Camera only (no mic available): the one method is used (UC-01).
    _add_user(store, 1, face=b"alice", role="VC")
    result = _auth(store, tmp_path).login(b"alice", None)

    assert isinstance(result, Session)
    assert result.user_id == 1
    assert result.role == "VC"
    assert result.login_time  # timestamp is set


def test_login_voice_only_succeeds_when_no_camera(store, tmp_path):
    # Mic only (no camera available): the one method is used (UC-01).
    _add_user(store, 1, face=None, voice=b"alice-voice")
    result = _auth(store, tmp_path).login(None, b"alice-voice")

    assert isinstance(result, Session)
    assert result.user_id == 1


def test_login_face_and_voice_both_match_succeeds(store, tmp_path):
    _add_user(store, 1, face=b"alice-face", voice=b"alice-voice")
    result = _auth(store, tmp_path).login(b"alice-face", b"alice-voice")

    assert isinstance(result, Session)
    assert result.user_id == 1


def test_login_face_and_voice_disagree_is_rejected(store, tmp_path):
    # Face identifies user 1, voice identifies user 2: reject, do not pick one.
    _add_user(store, 1, face=b"alice-face", voice=b"alice-voice")
    _add_user(store, 2, face=b"bob-face", voice=b"bob-voice")
    result = _auth(store, tmp_path).login(b"alice-face", b"bob-voice")

    assert result == "Identity mismatch, please try again"


def test_login_voice_unknown_fails_even_if_face_matches(store, tmp_path):
    _add_user(store, 1, face=b"alice-face", voice=b"alice-voice")
    result = _auth(store, tmp_path).login(b"alice-face", b"stranger-voice")

    assert result == "Biometric Verification Failed"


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
