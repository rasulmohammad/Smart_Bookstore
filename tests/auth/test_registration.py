import pytest

from smart_bookstore.auth import (
    BiometricAuth,
    FaceRecognizer,
    register_account,
    username_exists,
)
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def test_register_creates_rc_user_and_profile(store, tmp_path):
    user = register_account(store, tmp_path, " Ada Lovelace ", [b"face-bytes"])

    assert user["user_id"] == 1
    assert user["name"] == "Ada Lovelace"
    assert user["role"] == "RC"
    assert user["status"] == "Active"
    assert user == store.read("users")[0]

    profile = store.read("biometric_profiles")[0]
    assert profile["user_id"] == 1
    assert profile["voice_label"] is None  # face-only slice
    assert (tmp_path / "face_samples" / "1" / "0.png").read_bytes() == b"face-bytes"


def test_register_enrolls_voice_when_clips_given(store, tmp_path):
    user = register_account(store, tmp_path, "Ada", [b"face-bytes"], voice_clips=[b"voice-bytes"])

    profile = store.read("biometric_profiles")[0]
    assert profile["voice_label"] == user["user_id"]  # voice indexed, not None
    assert (tmp_path / "voice_samples" / "1" / "0.wav").read_bytes() == b"voice-bytes"


def test_register_assigns_incrementing_ids(store, tmp_path):
    first = register_account(store, tmp_path, "First", [b"a"])
    second = register_account(store, tmp_path, "Second", [b"b"])

    assert [first["user_id"], second["user_id"]] == [1, 2]
    assert len(store.read("users")) == 2


def test_register_rejects_blank_name(store, tmp_path):
    with pytest.raises(ValueError, match="name is required"):
        register_account(store, tmp_path, "   ", [b"face"])


def test_register_rejects_no_face(store, tmp_path):
    with pytest.raises(ValueError, match="face image"):
        register_account(store, tmp_path, "Grace", [])


def test_register_rolls_back_user_when_enrollment_fails(store, tmp_path, monkeypatch):
    monkeypatch.setattr(FaceRecognizer, "train_model", lambda self, samples: False)

    with pytest.raises(RuntimeError, match="enrollment failed"):
        register_account(store, tmp_path, "Alan", [b"face"])

    assert store.read("users", default=[]) == []


def test_register_rejects_duplicate_username(store, tmp_path):
    register_account(store, tmp_path, "Ada", [b"face"])

    with pytest.raises(ValueError, match="already has an account"):
        register_account(store, tmp_path, "  ada  ", [b"face"])  # case/space-insensitive

    assert len(store.read("users")) == 1


def test_username_exists_is_case_insensitive(store, tmp_path):
    assert username_exists(store, "Ada") is False
    register_account(store, tmp_path, "Ada", [b"face"])
    assert username_exists(store, "ADA") is True
    assert username_exists(store, "") is False


def test_enroll_user_requires_existing_user(store, tmp_path):
    auth = BiometricAuth(store, tmp_path, FaceRecognizer(store))

    assert auth.enroll_user(99, {"faces": [b"x"], "voices": []}) is False


def test_enroll_user_rejects_no_faces(store, tmp_path):
    store.write("users", [{"user_id": 1}])
    auth = BiometricAuth(store, tmp_path, FaceRecognizer(store))

    assert auth.enroll_user(1, {"faces": [], "voices": []}) is False


def test_register_rejects_duplicate_face(store, tmp_path):
    # Same face bytes (same person) under a second username is refused.
    register_account(store, tmp_path, "Ada", [b"same-face"])

    with pytest.raises(ValueError, match="already registered"):
        register_account(store, tmp_path, "Johnny", [b"same-face"])

    assert len(store.read("users")) == 1


def test_register_rejects_duplicate_voice(store, tmp_path):
    # A different face but the same voice still means the same person: refuse.
    register_account(store, tmp_path, "Ada", [b"ada-face"], voice_clips=[b"same-voice"])

    with pytest.raises(ValueError, match="already registered"):
        register_account(store, tmp_path, "Johnny", [b"johnny-face"], voice_clips=[b"same-voice"])

    assert len(store.read("users")) == 1


def test_register_allows_a_different_person(store, tmp_path):
    # Different face and voice: a genuinely new person is not blocked.
    register_account(store, tmp_path, "Ada", [b"ada-face"], voice_clips=[b"ada-voice"])
    register_account(store, tmp_path, "Bob", [b"bob-face"], voice_clips=[b"bob-voice"])

    assert len(store.read("users")) == 2
