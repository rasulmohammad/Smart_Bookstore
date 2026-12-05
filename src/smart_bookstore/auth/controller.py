"""Auth (S1) controller: the registration/login logic exposed to the frontend.

This class holds no view code. It is mounted on the app-wide bridge under the
`auth` namespace (see `smart_bookstore.app_api.AppApi`), so the frontend calls it
as `pywebview.api.auth.<method>(...)`. Every method returns a JSON-serializable
result dict with an `ok` boolean; on failure it carries `error`, and on success
it may carry extra data (for example `user_id`, `frame`).

The webcam is driven from Python with OpenCV (pywebview's macOS webview cannot
use `getUserMedia`). The "live" preview is Python grabbing frames and the window
polling them as images. OpenCV's AVFoundation backend cannot request camera
permission from pywebview's worker thread, so we skip its auth request and rely
on permission already granted to the terminal.

One-time setup (grants the terminal camera access via a main-thread request):

    uv run python -c "import cv2; c=cv2.VideoCapture(0); print(c.isOpened()); c.release()"
"""

import base64
import os
import threading
from pathlib import Path

# Must be set before cv2 loads its AVFoundation backend. See the module docstring.
os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")

import cv2

from smart_bookstore.auth.registration import register_account, username_exists
from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"


class AuthController:
    """Auth subsystem logic. Holds the pending registration until it is completed."""

    def __init__(self) -> None:
        self._name: str | None = None
        self._face: bytes | None = None
        self._camera: cv2.VideoCapture | None = None
        # cv2.VideoCapture is not thread-safe and pywebview runs each js_api call
        # on a worker thread. This lock serializes read vs release so a preview
        # read can never touch a camera another thread is releasing (SIGSEGV).
        self._camera_lock = threading.Lock()

    def reset(self) -> dict:
        """Clear any pending registration (new sign-up started)."""
        self._name = None
        self._face = None
        self._release_camera()
        return {"ok": True}

    def set_username(self, name: str) -> dict:
        """Validate the username is non-empty and unused, then hold it."""
        clean = (name or "").strip()
        if not clean:
            return {"ok": False, "error": "Enter a username"}
        store = JsonStore(_DATA_DIR)
        if username_exists(store, clean):
            return {"ok": False, "error": "This user already has an account"}
        self._name = clean
        return {"ok": True}

    def open_camera(self) -> dict:
        """Open the webcam for the live preview."""
        with self._camera_lock:
            if self._camera is None:
                self._camera = cv2.VideoCapture(0)
            opened = self._camera.isOpened()
            if not opened:
                self._camera.release()
                self._camera = None
        if not opened:
            return {
                "ok": False,
                "error": "Could not open the webcam (check terminal camera permission)",
            }
        return {"ok": True}

    def preview_frame(self) -> dict:
        """Return the current webcam frame as a base64 JPEG for the live view."""
        frame = self._read_frame()
        if frame is None:
            return {"ok": False}
        encoded, buffer = cv2.imencode(".jpg", frame)
        if not encoded:
            return {"ok": False}
        return {"ok": True, "frame": base64.b64encode(buffer.tobytes()).decode("ascii")}

    def capture_face(self) -> dict:
        """Grab the current frame as the face sample (held until completion)."""
        frame = self._read_frame()
        if frame is None:
            return {"ok": False, "error": "Could not read from the webcam"}
        encoded, buffer = cv2.imencode(".png", frame)
        if not encoded:
            return {"ok": False, "error": "Could not encode the frame"}
        self._face = buffer.tobytes()
        return {"ok": True}

    def close_camera(self) -> dict:
        self._release_camera()
        return {"ok": True}

    def complete_registration(self) -> dict:
        """Write the account and face sample. Face capture is required."""
        if self._name is None:
            return {"ok": False, "error": "No username set"}
        if self._face is None:
            return {"ok": False, "error": "Capture your face first"}
        try:
            store = JsonStore(_DATA_DIR)
            user = register_account(store, _DATA_DIR, self._name, [self._face])
        except (ValueError, RuntimeError) as err:
            return {"ok": False, "error": str(err)}
        self.reset()
        return {"ok": True, "user_id": user["user_id"]}

    def _read_frame(self):
        with self._camera_lock:
            if self._camera is None or not self._camera.isOpened():
                return None
            read_ok, frame = self._camera.read()
        return frame if read_ok else None

    def _release_camera(self) -> None:
        with self._camera_lock:
            if self._camera is not None:
                self._camera.release()
                self._camera = None
