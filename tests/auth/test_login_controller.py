"""Tests for AuthController login/session logic (no camera, no real ML).

`_authenticate` is monkeypatched and the face/voice samples are set directly, so
these exercise the controller's state handling: session, single-flight guard,
result mapping, and device cleanup. The recognition itself is covered in
test_login.py.
"""

import pytest

from smart_bookstore.auth import controller
from smart_bookstore.auth.biometric_auth import Session
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.controller import TransactionController


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, "_DATA_DIR", tmp_path)
    # Never touch a real microphone in a test: default to "no clip recorded".
    # Tests that exercise the voice path override this on the instance.
    monkeypatch.setattr(controller.AuthController, "_record_clip", lambda self: None)
    return controller.AuthController()


def _seed_user(tmp_path, user_id=1, status="Active", role="RC"):
    """Write one User record so whoami's status re-check can find the account."""
    JsonStore(tmp_path).write("users", [{"user_id": user_id, "status": status, "role": role}])


@pytest.fixture
def has_frame(api):
    """Hold a captured face and voice so login reaches _authenticate.

    The GUI captures both on separate steps before login_from_samples runs;
    these stand in for the held samples.
    """
    api._face = b"face-bytes"
    api._voice = b"voice-bytes"
    return api


def test_whoami_starts_unauthenticated(api):
    assert api.whoami() == {"ok": True, "authenticated": False}


def test_successful_login_opens_session(has_frame, tmp_path, monkeypatch):
    _seed_user(tmp_path, user_id=1, status="Active", role="VC")
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: Session(1, "VC", "t", name="Ada")
    )

    res = has_frame.login_from_samples()

    assert res == {"ok": True, "user_id": 1, "role": "VC", "name": "Ada"}
    assert has_frame.whoami() == {
        "ok": True,
        "authenticated": True,
        "user_id": 1,
        "role": "VC",
        "name": "Ada",
        "balance": 0,
    }


def test_failed_recognition_is_retryable_and_keeps_no_session(has_frame, monkeypatch):
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Biometric Verification Failed"
    )

    res = has_frame.login_from_samples()

    assert res["ok"] is False
    assert res["kind"] == "no_match"
    assert has_frame.whoami()["authenticated"] is False


def _suspended_login(tmp_path, monkeypatch, balance=0):
    """A controller signed in to a suspended account, with S3's real deposit wired in."""
    store = JsonStore(tmp_path)
    store.write(
        "users",
        [{"user_id": 1, "status": "Suspended", "role": "RC", "balance": balance}],
    )
    store.write("suspensions", [{"user_id": 1, "reason": "spam", "reinstated_at": None}])
    api = controller.AuthController(deposit=TransactionController(tmp_path).deposit)
    api._face, api._voice = b"face-bytes", b"voice-bytes"
    session = Session(1, "RC", "t", name="Ada", suspended=True)
    monkeypatch.setattr(api, "_authenticate", lambda image, voice=None: session)
    return api, api.login_from_samples()


def test_suspended_login_succeeds_without_giving_out_the_user(api, tmp_path, monkeypatch):
    suspended, res = _suspended_login(tmp_path, monkeypatch, balance=-100)

    assert res == {"ok": True, "suspended": True, "name": "Ada"}
    # Not "authenticated", and no user_id or role: other screens treat it as signed out.
    assert suspended.whoami() == {
        "ok": True,
        "authenticated": False,
        "suspended": True,
        "name": "Ada",
        "balance": -100,
        "reason": "spam",
    }
    assert suspended.list_suspended()["ok"] is False


def test_suspended_deposit_credits_own_account_and_stays_suspended(api, tmp_path, monkeypatch):
    suspended, _ = _suspended_login(tmp_path, monkeypatch, balance=-100)

    res = suspended.deposit_while_suspended(500)

    assert res == {"ok": True, "balance": 400, "status": "Suspended"}
    assert JsonStore(tmp_path).read("users")[0]["balance"] == 400
    assert suspended.whoami()["balance"] == 400


def test_suspended_deposit_rejects_a_zero_amount(api, tmp_path, monkeypatch):
    suspended, _ = _suspended_login(tmp_path, monkeypatch)

    assert suspended.deposit_while_suspended(0)["ok"] is False
    assert suspended.whoami()["balance"] == 0


def test_deposit_here_needs_a_suspended_sign_in(has_frame, tmp_path, monkeypatch):
    assert has_frame.deposit_while_suspended(500)["ok"] is False  # signed out

    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()

    assert has_frame.deposit_while_suspended(500)["ok"] is False  # active account


def test_restricted_session_ends_once_reinstated(api, tmp_path, monkeypatch):
    suspended, _ = _suspended_login(tmp_path, monkeypatch)
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")

    assert suspended.whoami() == {"ok": True, "authenticated": False}
    assert suspended.deposit_while_suspended(500)["ok"] is False


def test_login_without_face_reports_no_camera_and_skips_recognition(api, monkeypatch):
    api._face = None  # no face captured
    api._voice = b"voice-bytes"
    called = []
    monkeypatch.setattr(api, "_authenticate", lambda image, voice=None: called.append(image))

    res = api.login_from_samples()

    assert res["ok"] is False
    assert res["kind"] == "no_camera"
    assert called == []  # recognition never ran


def test_login_is_single_flight(has_frame, monkeypatch):
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame._busy = True  # simulate an attempt already running

    res = has_frame.login_from_samples()

    assert res == {
        "ok": False,
        "error": "A sign-in attempt is already in progress.",
        "kind": "busy",
    }


def test_login_releases_camera_on_success_and_failure(has_frame, monkeypatch):
    releases = []
    monkeypatch.setattr(has_frame, "_release_camera", lambda: releases.append(1))

    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Biometric Verification Failed"
    )
    has_frame.login_from_samples()

    assert len(releases) >= 2  # released on every attempt (early + finally)


def test_logout_clears_session(has_frame, tmp_path, monkeypatch):
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()
    assert has_frame.whoami()["authenticated"] is True

    assert has_frame.logout() == {"ok": True}
    assert has_frame.whoami()["authenticated"] is False


def test_whoami_drops_session_when_user_suspended_mid_session(has_frame, tmp_path, monkeypatch):
    """A suspension applied after login (e.g. by S3) logs the user out on the
    next whoami, and the in-memory session is cleared."""
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()
    assert has_frame.whoami()["authenticated"] is True

    # S3 suspends the account while the user is still logged in.
    _seed_user(tmp_path, user_id=1, status="Suspended", role="RC")

    assert has_frame.whoami() == {"ok": True, "authenticated": False}
    assert has_frame._session is None  # the stale session was cleared


def test_whoami_drops_session_when_user_no_longer_exists(has_frame, tmp_path, monkeypatch):
    """If the account is gone (check_status returns None), whoami reports out."""
    _seed_user(tmp_path, user_id=1, status="Active", role="RC")
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()
    assert has_frame.whoami()["authenticated"] is True

    JsonStore(tmp_path).write("users", [])  # account removed

    assert has_frame.whoami() == {"ok": True, "authenticated": False}
    assert has_frame._session is None


def test_shutdown_releases_camera_and_drops_session(has_frame, monkeypatch):
    released = []
    monkeypatch.setattr(has_frame, "_release_camera", lambda: released.append(1))
    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()

    has_frame.shutdown()

    assert released  # camera released on shutdown
    assert has_frame.whoami()["authenticated"] is False
    assert has_frame._busy is False


def test_complete_registration_refuses_while_busy(api):
    api._busy = True
    res = api.complete_registration()
    assert res == {"ok": False, "error": "Please wait for the current step to finish."}


# --- voice capture ---


def test_login_passes_held_face_and_voice_to_authenticate(has_frame, monkeypatch):
    seen = {}

    def fake_auth(image, voice_clip=None):
        seen["image"] = image
        seen["voice"] = voice_clip
        return Session(1, "RC", "t")

    monkeypatch.setattr(has_frame, "_authenticate", fake_auth)

    res = has_frame.login_from_samples()

    assert res["ok"] is True
    assert seen["image"] == b"face-bytes"
    assert seen["voice"] == b"voice-bytes"


def test_login_requires_voice_and_skips_recognition(api, monkeypatch):
    api._face = b"face-bytes"
    api._voice = None  # voice is mandatory; no recording captured
    called = []
    monkeypatch.setattr(api, "_authenticate", lambda image, voice=None: called.append(image))

    res = api.login_from_samples()

    assert res["ok"] is False
    assert called == []  # recognition never ran without a voice clip


def test_login_releases_mic_on_success_and_failure(has_frame, monkeypatch):
    releases = []
    monkeypatch.setattr(has_frame, "_release_mic", lambda: releases.append(1))

    monkeypatch.setattr(has_frame, "_authenticate", lambda image, voice=None: Session(1, "RC", "t"))
    has_frame.login_from_samples()
    monkeypatch.setattr(
        has_frame, "_authenticate", lambda image, voice=None: "Biometric Verification Failed"
    )
    has_frame.login_from_samples()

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


def test_complete_registration_requires_voice(api):
    api.set_username("Grace")
    api._face = b"face-bytes"
    api._voice = None  # voice is mandatory

    res = api.complete_registration()

    assert res == {"ok": False, "error": "Record your voice first"}
