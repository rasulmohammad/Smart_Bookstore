"""The auth decision log: one record per login attempt, with a reason code.

Each login writes one record to `auth_log` through JsonStore so we can see WHY a
login passed or failed and tune the match thresholds from real data later. The
fakes come from conftest.py (no ML, no network).
"""

import pytest

from smart_bookstore.auth import BiometricAuth, FaceRecognizer, Session, VoiceClassifier
from smart_bookstore.auth.biometric_auth import AuthOutcome
from smart_bookstore.auth.faces import FACE_MATCH_THRESHOLD
from smart_bookstore.auth.voice import VOICE_MATCH_THRESHOLD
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


def test_success_writes_one_record_with_scores(store, tmp_path):
    _add_user(store, 1, face=b"alice-face", voice=b"alice-voice")
    result = _auth(store, tmp_path).login(b"alice-face", b"alice-voice")
    assert isinstance(result, Session)

    log = store.read("auth_log")
    assert len(log) == 1
    rec = log[0]
    assert rec["outcome"] == AuthOutcome.SUCCESS
    assert rec["user_id"] == 1
    assert rec["timestamp"]
    assert rec["face_present"] is True
    assert rec["voice_present"] is True
    assert rec["face_threshold"] == FACE_MATCH_THRESHOLD
    assert rec["voice_threshold"] == VOICE_MATCH_THRESHOLD
    # The matching clip scores 1.0 against the single enrolled vector.
    assert rec["face"]["best_score"] == pytest.approx(1.0)
    assert rec["face"]["matched_user_id"] == 1
    assert rec["voice"]["best_score"] == pytest.approx(1.0)
    assert rec["voice"]["matched_user_id"] == 1


def test_margin_fields_present_and_correct(store, tmp_path):
    # Two enrolled users: the login clip matches user 1 (score 1.0); user 2 is
    # the runner-up (score 0.0 for one-hot fakes), so margin == best - runner_up.
    _add_user(store, 1, face=b"alice-face", voice=b"alice-voice")
    _add_user(store, 2, face=b"bob-face", voice=b"bob-voice")
    _auth(store, tmp_path).login(b"alice-face", b"alice-voice")

    rec = store.read("auth_log")[0]
    for modality in ("face", "voice"):
        m = rec[modality]
        assert m["margin"] == pytest.approx(m["best_score"] - m["runner_up_score"])
        assert m["margin"] == pytest.approx(1.0)


def test_below_threshold_face_writes_specific_reason(store, tmp_path):
    # A detected but unrecognized face: a specific reason, not a generic failure.
    _add_user(store, 1, face=b"alice-face")
    result = _auth(store, tmp_path).login(b"stranger-face", None)
    assert result == "Biometric Verification Failed"

    rec = store.read("auth_log")[0]
    assert rec["outcome"] == AuthOutcome.FACE_BELOW_THRESHOLD
    assert rec["face"]["matched_user_id"] is None
    assert rec["face"]["best_score"] < FACE_MATCH_THRESHOLD


def test_face_not_detected_writes_specific_reason(store, tmp_path):
    _add_user(store, 1, face=b"alice-face")
    # An empty frame: the detector finds no face at all.
    assert _auth(store, tmp_path).login(b"", None) == "Biometric Verification Failed"

    rec = store.read("auth_log")[0]
    assert rec["outcome"] == AuthOutcome.FACE_NOT_DETECTED


def test_mismatch_writes_both_user_ids(store, tmp_path):
    # Face matches user 1, voice matches user 2.
    _add_user(store, 1, face=b"alice-face", voice=b"alice-voice")
    _add_user(store, 2, face=b"bob-face", voice=b"bob-voice")
    result = _auth(store, tmp_path).login(b"alice-face", b"bob-voice")
    assert result == "Identity mismatch, please try again"

    rec = store.read("auth_log")[0]
    assert rec["outcome"] == AuthOutcome.MODALITY_MISMATCH
    assert rec["face"]["matched_user_id"] == 1
    assert rec["voice"]["matched_user_id"] == 2


def test_suspended_user_writes_account_suspended(store, tmp_path):
    _add_user(store, 1, face=b"alice-face", status="Suspended")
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
    result = _auth(store, tmp_path).login(b"alice-face", None)
    assert result == "Account suspended: spam"

    rec = store.read("auth_log")[0]
    assert rec["outcome"] == AuthOutcome.ACCOUNT_SUSPENDED
    assert rec["user_id"] == 1


def test_no_devices_writes_specific_reason(store, tmp_path):
    assert _auth(store, tmp_path).login(None, None) == "No camera or microphone found"
    rec = store.read("auth_log")[0]
    assert rec["outcome"] == AuthOutcome.NO_DEVICES
    assert rec["face_present"] is False
    assert rec["voice_present"] is False
