"""Runnable auth window (pywebview): register flow with live camera preview.

Screens: login -> username -> enrollment menu -> face capture. Nothing is saved
until "Complete registration", which writes the account and face atomically.

The webcam is driven from Python with OpenCV (pywebview's macOS webview cannot
use `getUserMedia`). The "live" preview is Python grabbing frames and the window
polling them as images. OpenCV's AVFoundation backend cannot request camera
permission from pywebview's worker thread, so we skip its auth request and rely
on permission already granted to the terminal.

One-time setup (grants the terminal camera access via a main-thread request):

    uv run python -c "import cv2; c=cv2.VideoCapture(0); print(c.isOpened()); c.release()"

Allow the prompt, then run from the repo root:

    uv run python -m smart_bookstore.auth.app
"""

import base64
import os
import threading
from pathlib import Path

# Must be set before cv2 loads its AVFoundation backend. See the module docstring.
os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")

import cv2
import webview

from smart_bookstore.auth.registration import register_account, username_exists
from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"

HTML = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {
    margin: 0; height: 100vh; display: flex; flex-direction: column;
    align-items: center; justify-content: center; gap: 14px;
    font-family: -apple-system, system-ui, sans-serif; background: #f5f5f7;
  }
  h1 { margin: 0 0 6px; }
  button {
    width: 260px; padding: 12px 16px; font-size: 15px;
    border: 1px solid #ccc; border-radius: 8px; background: white; cursor: pointer;
  }
  button:hover:not(:disabled) { background: #ececf0; }
  button:disabled { opacity: 0.45; cursor: default; }
  input { width: 240px; padding: 10px; font-size: 15px; border: 1px solid #ccc; border-radius: 8px; }
  #feed { width: 320px; height: 240px; border-radius: 8px; background: #000; object-fit: cover; }
  .row { display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .check { color: #1a7f37; font-weight: 600; }
  .hidden { display: none; }
  .status { min-height: 20px; font-size: 14px; color: #333; }
  .count { font-size: 44px; font-weight: 700; min-height: 52px; }
</style>
</head>
<body>
  <div id="screen-login">
    <h1>Login</h1>
    <button onclick="alert('Login lands with the login slice')">Sign in with web view</button>
    <button onclick="alert('Login lands with the login slice')">Sign in with audio</button>
    <button onclick="showUsername()">Register account</button>
  </div>

  <div id="screen-username" class="hidden">
    <h1>Choose a username</h1>
    <input id="username" placeholder="Username" autocomplete="off">
    <button onclick="submitUsername()">Continue</button>
    <button onclick="show('screen-login')">Back</button>
    <div id="username-status" class="status"></div>
  </div>

  <div id="screen-menu" class="hidden">
    <h1>Set up your login</h1>
    <div class="row"><span id="face-state">Face: not captured</span></div>
    <button onclick="openCamera()">Capture face</button>
    <button id="complete" onclick="show('screen-login')" disabled>Login</button>
    <button onclick="show('screen-username')">Back</button>
    <div id="menu-status" class="status"></div>
  </div>

  <div id="screen-camera" class="hidden">
    <h1>Face capture</h1>
    <div class="status">Look directly into the camera.</div>
    <img id="feed" alt="camera feed">
    <div id="count" class="count"></div>
    <button id="snap" onclick="startCountdown()">Take picture</button>
    <button onclick="leaveCamera()">Back</button>
    <div id="camera-status" class="status"></div>
  </div>

<script>
  let previewTimer = null;

  function show(id) {
    for (const el of document.querySelectorAll('body > div')) el.classList.add('hidden');
    document.getElementById(id).classList.remove('hidden');
  }

  async function showUsername() {
    await pywebview.api.reset();
    document.getElementById('username').value = '';
    document.getElementById('username-status').textContent = '';
    document.getElementById('menu-status').textContent = '';
    setFaceState(false);
    show('screen-username');
  }

  async function submitUsername() {
    const name = document.getElementById('username').value;
    const status = document.getElementById('username-status');
    const res = await pywebview.api.set_username(name);
    if (res.ok) { show('screen-menu'); } else { status.textContent = res.error; }
  }

  function setFaceState(done) {
    document.getElementById('face-state').innerHTML =
      done ? 'Face: <span class="check">captured ✓</span>' : 'Face: not captured';
    document.getElementById('complete').disabled = !done;
  }

  async function openCamera() {
    show('screen-camera');
    document.getElementById('count').textContent = '';
    document.getElementById('camera-status').textContent = '';
    document.getElementById('snap').disabled = false;
    const res = await pywebview.api.open_camera();
    if (!res.ok) { document.getElementById('camera-status').textContent = res.error; return; }
    previewTimer = setInterval(async () => {
      const frame = await pywebview.api.preview_frame();
      if (frame.ok) document.getElementById('feed').src = 'data:image/jpeg;base64,' + frame.frame;
    }, 90);
  }

  function stopPreview() {
    if (previewTimer) { clearInterval(previewTimer); previewTimer = null; }
  }

  async function leaveCamera() {
    stopPreview();
    await pywebview.api.close_camera();
    show('screen-menu');
  }

  function startCountdown() {
    const snap = document.getElementById('snap');
    const count = document.getElementById('count');
    snap.disabled = true;
    let n = 3;
    count.textContent = n;
    const tick = setInterval(async () => {
      n -= 1;
      if (n > 0) { count.textContent = n; return; }
      clearInterval(tick);
      count.textContent = '';
      stopPreview();  // stop live polling before we read + release the camera
      const res = await pywebview.api.capture_face();
      if (!res.ok) {
        document.getElementById('camera-status').textContent = res.error;
        snap.disabled = false;
        return;
      }
      await pywebview.api.close_camera();
      setFaceState(true);
      show('screen-menu');
      const status = document.getElementById('menu-status');
      const reg = await pywebview.api.complete_registration();
      if (reg.ok) {
        status.textContent = 'Registration complete: You can now log in';
      } else {
        status.textContent = 'Failed: ' + reg.error;
        setFaceState(false);
      }
    }, 1000);
  }
</script>
</body>
</html>
"""


class Api:
    """JS -> Python bridge. Holds the pending registration until it is completed."""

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


def main() -> None:
    webview.create_window("Smart Bookstore", html=HTML, js_api=Api(), width=460, height=620)
    webview.start()


if __name__ == "__main__":
    main()
