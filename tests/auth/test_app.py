"""Tests for the AuthController logic that does not need a camera."""

import pytest

from smart_bookstore.auth import controller, register_account
from smart_bookstore.storage import JsonStore


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, "_DATA_DIR", tmp_path)
    return controller.AuthController()


def test_set_username_rejects_blank(api):
    assert api.set_username("   ") == {"ok": False, "error": "Enter a username"}


def test_set_username_rejects_duplicate(api, tmp_path):
    register_account(JsonStore(tmp_path), tmp_path, "Ada", [b"face"])
    assert api.set_username("ada") == {"ok": False, "error": "This user already has an account"}


def test_set_username_accepts(api):
    assert api.set_username("Grace")["ok"] is True


def test_preview_frame_without_camera_is_safe(api):
    # No camera open: must not touch cv2, just report not-ok (the crash guard).
    assert api.preview_frame() == {"ok": False}


def test_capture_face_without_camera_errors(api):
    res = api.capture_face()
    assert res["ok"] is False
    assert "webcam" in res["error"]


def test_complete_requires_username(api):
    assert api.complete_registration() == {"ok": False, "error": "No username set"}


def test_complete_requires_face(api):
    api.set_username("Grace")
    assert api.complete_registration() == {"ok": False, "error": "Capture your face first"}


def test_complete_writes_account_and_resets(api, tmp_path):
    api.set_username("Grace")
    api._face = b"face-bytes"
    api._voice = b"voice-bytes"

    res = api.complete_registration()

    assert res == {"ok": True, "user_id": 1}
    assert JsonStore(tmp_path).read("users")[0]["name"] == "Grace"
    # completion clears the pending registration
    assert api.complete_registration() == {"ok": False, "error": "No username set"}
