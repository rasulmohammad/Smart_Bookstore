"""Tests for AuthController login/session logic (no camera, no real ML).

`_read_frame` and `_authenticate` are monkeypatched, so these exercise the
controller's state handling: session, single-flight guard, result mapping, and
camera cleanup. The recognition itself is covered in test_login.py.
"""

import numpy as np
import pytest

from smart_bookstore.auth import controller
from smart_bookstore.auth.biometric_auth import Session
from smart_bookstore.storage import JsonStore


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, "_DATA_DIR", tmp_path)
    # Never touch a real microphone in a test: default to "no clip recorded".
    # Tests that exercise the voice path override this on the instance.
    monkeypatch.setattr(controller.AuthController, "_record_clip", lambda self: None)
    return controller.AuthController()


def _seed_user(tmp_path, user_id=1, status="Active", role="RC"):
    """Write one User record so whoami's status re-check can find the account."""
    JsonStore(tmp_path).write(
        "users", [{"user_id": user_id, "status": status, "role": role}]
    )


@pytest.fixture
def has_frame(api, monkeypatch):
    """Make _read_frame return a usable frame so login reaches _authenticate."""
    monkeypatch.setattr(api, "_read_frame", lambda: np.zeros((8, 8, 3), dtype=np.uint8))
    return api


def test_whoami_starts_unauthenticated(api):
    assert api.whoami() == {"ok": True, "authenticated": False}


def test_successful_login_opens_session(has_frame, tmp_path, monkeypatch):
    _seed_user(tmp_path, user_id=1, status="Active", role="VC")
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: Session(1, "VC", "t", name="Ada")
    )

    res = has_frame.login_from_camera()

    assert res == {"ok": True, "user_id": 1, "role": "VC", "name": "Ada"}
    assert has_frame.whoami() == {
        "ok": True,
        "authenticated": True,
        "user_id": 1,
        "role": "VC",
        "name": "Ada",
    }


def test_failed_recognition_is_retryable_and_keeps_no_session(has_frame, monkeypatch):
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Biometric Verification Failed"
    )

    res = has_frame.login_from_camera()

    assert res["ok"] is False
    assert res["kind"] == "no_match"
    assert has_frame.whoami()["authenticated"] is False


def test_suspended_account_is_not_retryable(has_frame, monkeypatch):
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Account suspended: spam"
    )

    res = has_frame.login_from_camera()

    assert res["ok"] is False
    assert res["kind"] == "suspended"
    assert res["error"] == "Account suspended: spam"


def test_login_without_camera_reports_no_camera_and_skips_recognition(api, monkeypatch):
    monkeypatch.setattr(api, "_read_frame", lambda: None)
    called = []
    monkeypatch.setattr(api, "_authenticate", lambda image, voice=None: called.append(image))

    res = api.login_from_camera()

    assert res["ok"] is False
    assert res["kind"] == "no_camera"
    assert called == []  # recognition never ran


def test_login_is_single_flight(has_frame, monkeypatch):
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame._busy = True  # simulate an attempt already running

    res = has_frame.login_from_camera()

    assert res == {
        "ok": False,
        "error": "A sign-in attempt is already in progress.",
        "kind": "busy",
    }


def test_login_releases_camera_on_success_and_failure(has_frame, monkeypatch):
    releases = []
    monkeypatch.setattr(has_frame, "_release_camera", lambda: releases.append(1))

    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_camera()
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Biometric Verification Failed"
    )
    has_frame.login_from_camera()

    assert len(releases) >= 2  # released on every attempt (early + finally)


def test_logout_clears_session(has_frame, tmp_path, monkeypatch):
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_camera()
    assert has_frame.whoami()["authenticated"] is True

    assert has_frame.logout() == {"ok": True}
    assert has_frame.whoami()["authenticated"] is False


def test_whoami_drops_session_when_user_suspended_mid_session(has_frame, tmp_path, monkeypatch):
    """A suspension applied after login (e.g. by S3) logs the user out on the
    next whoami, and the in-memory session is cleared."""
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_camera()
    assert has_frame.whoami()["authenticated"] is True

    # S3 suspends the account while the user is still logged in.
    _seed_user(tmp_path, user_id=1, status="Suspended", role="RC")

    assert has_frame.whoami() == {"ok": True, "authenticated": False}
    assert has_frame._session is None  # the stale session was cleared


def test_whoami_drops_session_when_user_no_longer_exists(has_frame, tmp_path, monkeypatch):
    """If the account is gone (check_status returns None), whoami reports out."""
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_camera()
    assert has_frame.whoami()["authenticated"] is True

    JsonStore(tmp_path).write("users", [])  # account removed

    assert has_frame.whoami() == {"ok": True, "authenticated": False}
    assert has_frame._session is None


def test_shutdown_releases_camera_and_drops_session(has_frame, monkeypatch):
    released = []
    monkeypatch.setattr(has_frame, "_release_camera", lambda: released.append(1))
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_camera()

    has_frame.shutdown()

    assert released  # camera released on shutdown
    assert has_frame.whoami()["authenticated"] is False
    assert has_frame._busy is False


def test_complete_registration_refuses_while_busy(api):
    api._busy = True
    res = api.complete_registration()
    assert res == {"ok": False, "error": "Please wait for the current step to finish."}


# --- voice capture ---


def test_login_records_voice_and_passes_clip_to_authenticate(has_frame, monkeypatch):
    seen = {}
    monkeypatch.setattr(has_frame, "_record_clip", lambda: b"wav-bytes")

    def fake_auth(image, voice_clip=None):
        seen["voice"] = voice_clip
        return Session(1, "RC", "t")

    monkeypatch.setattr(has_frame, "_authenticate", fake_auth)

    res = has_frame.login_from_camera()

    assert res["ok"] is True
    assert seen["voice"] == b"wav-bytes"


def test_login_falls_back_to_face_only_when_no_mic(has_frame, monkeypatch):
    seen = {}
    monkeypatch.setattr(has_frame, "_record_clip", lambda: None)

    def fake_auth(image, voice_clip=None):
        seen["voice"] = voice_clip
        return Session(1, "RC", "t")

    monkeypatch.setattr(has_frame, "_authenticate", fake_auth)

    res = has_frame.login_from_camera()

    assert res["ok"] is True
    assert seen["voice"] is None  # no clip, login proceeds face-only


def test_login_releases_mic_on_success_and_failure(has_frame, monkeypatch):
    releases = []
    monkeypatch.setattr(has_frame, "_release_mic", lambda: releases.append(1))

    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_camera()
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Biometric Verification Failed"
    )
    has_frame.login_from_camera()

    assert len(releases) >= 2  # mic released on every attempt


def test_shutdown_releases_mic(has_frame, monkeypatch):
    released = []
    monkeypatch.setattr(has_frame, "_release_mic", lambda: released.append(1))

    has_frame.shutdown()

    assert released


def test_capture_voice_holds_clip(api, monkeypatch):
    monkeypatch.setattr(api, "_record_clip", lambda: b"wav-bytes")

    res = api.capture_voice()

    assert res == {"ok": True, "captured": True}
    assert api._voice == b"wav-bytes"


def test_capture_voice_without_mic_reports_not_captured(api, monkeypatch):
    monkeypatch.setattr(api, "_record_clip", lambda: None)

    res = api.capture_voice()

    assert res == {"ok": True, "captured": False}
    assert api._voice is None


def test_complete_registration_enrolls_voice_when_captured(api, tmp_path, monkeypatch):
    api.set_username("Grace")
    api._face = b"face-bytes"
    api._voice = b"voice-bytes"

    res = api.complete_registration()

    assert res["ok"] is True
    profile = JsonStore(tmp_path).read("biometric_profiles")[0]
    assert profile["voice_label"] == res["user_id"]
