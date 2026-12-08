"""Auth (S1) controller: the registration/login logic exposed to the frontend.

This class holds no view code. It is mounted on the app-wide bridge under the
`auth` namespace (see `smart_bookstore.app_api.AppApi`), so the frontend calls it
as `pywebview.api.auth.<method>(...)`. Every method returns a JSON-serializable
result dict with an `ok` boolean; on failure it carries `error` (and a `kind`
the frontend uses to choose the recovery action), and on success it may carry
extra data (for example `user_id`, `role`, `frame`).

The webcam is driven from Python with OpenCV (pywebview's macOS webview cannot
use `getUserMedia`). The "live" preview is Python grabbing frames and the window
polling them as images. OpenCV's AVFoundation backend cannot request camera
permission from pywebview's worker thread, so we skip its auth request and rely
on permission already granted to the terminal.

Session state lives here in memory only (`_session`). It is never written to
disk, so starting the app always begins signed out: a crash or restart can never
leave a falsely authenticated session. The frontend treats this controller, not
its own variables, as the source of truth (see `whoami`).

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

from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.auth.biometric_auth import BiometricAuth, Session
from smart_bookstore.auth.faces import FaceRecognizer
from smart_bookstore.auth.registration import register_account, username_exists
from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"

# A login/registration voice sample is a short, fixed-length clip. Resemblyzer
# resamples internally, so 16 kHz mono is enough and keeps the clip small.
VOICE_CLIP_SECONDS = 3
VOICE_SAMPLE_RATE = 16000


class AuthController:
    """Auth subsystem logic: registration, face + voice login, and the live session."""

    def __init__(self) -> None:
        self._name: str | None = None
        self._face: bytes | None = None
        self._voice: bytes | None = None
        self._camera: cv2.VideoCapture | None = None
        # cv2.VideoCapture is not thread-safe and pywebview runs each js_api call
        # on a worker thread. This lock serializes read vs release so a preview
        # read can never touch a camera another thread is releasing (SIGSEGV).
        self._camera_lock = threading.Lock()
        # Serializes recording vs release for the microphone, mirroring the camera.
        self._mic_lock = threading.Lock()
        # Guards session state and the single-flight flag below.
        self._state_lock = threading.Lock()
        self._session: Session | None = None
        # True while a login or a registration-completion is running, so a second
        # overlapping attempt (rapid clicks, a stale call) is refused, not run.
        self._busy = False

    # --- registration ---

    def reset(self) -> dict:
        """Clear any pending registration (new sign-up started)."""
        self._name = None
        self._face = None
        self._voice = None
        self._release_camera()
        self._release_mic()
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
                "error": "Could not open the webcam. Close any app using it, "
                "check camera permission, and try again.",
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

    def capture_voice(self) -> dict:
        """Record a voice sample for registration (held until completion).

        Returns {ok: True, captured: bool}. When no microphone is available the
        clip is None and `captured` is False, so registration can still finish
        face-only (voice is optional at enrollment).
        """
        clip = self._record_clip()
        self._voice = clip
        return {"ok": True, "captured": clip is not None}

    def close_mic(self) -> dict:
        self._release_mic()
        return {"ok": True}

    def complete_registration(self) -> dict:
        """Write the account and face sample. Face capture is required."""
        if not self._begin_busy():
            return {"ok": False, "error": "Please wait for the current step to finish."}
        try:
            if self._name is None:
                return {"ok": False, "error": "No username set"}
            if self._face is None:
                return {"ok": False, "error": "Capture your face first"}
            voice_clips = [self._voice] if self._voice is not None else None
            try:
                store = JsonStore(_DATA_DIR)
                user = register_account(
                    store, _DATA_DIR, self._name, [self._face], voice_clips=voice_clips
                )
            except (ValueError, RuntimeError) as err:
                return {"ok": False, "error": str(err)}
            self._name = None
            self._face = None
            self._voice = None
            return {"ok": True, "user_id": user["user_id"]}
        finally:
            self._end_busy()

    # --- login / session ---

    def login_from_camera(self) -> dict:
        """Grab a frame and a voice clip, match them, and open a session.

        Both biometrics are captured: a camera frame, then a short voice clip.
        They must identify the same user when both are present; if the mic is
        missing the clip is None and the face alone is used (UC-01).

        On success stores the session and returns {ok, user_id, role}. On failure
        returns {ok: False, error, kind}, where `kind` tells the frontend how to
        recover: "no_camera" (reopen), "suspended" (needs a super-user, no retry),
        "no_match" (retry), or "busy" (an attempt is already running).
        """
        if not self._begin_busy():
            return {
                "ok": False,
                "error": "A sign-in attempt is already in progress.",
                "kind": "busy",
            }
        try:
            frame = self._read_frame()
            if frame is None:
                return {
                    "ok": False,
                    "error": "The camera is not available. Reopen it and try again.",
                    "kind": "no_camera",
                }
            encoded, buffer = cv2.imencode(".png", frame)
            # Release the camera before the (slower) recognition so the camera is
            # never held during matching and the light turns off right away.
            self._release_camera()
            if not encoded:
                return {
                    "ok": False,
                    "error": "Could not read the camera frame. Please try again.",
                    "kind": "no_match",
                }
            # Record a voice clip after the camera is freed (slow work, one
            # device at a time). No mic -> None, and login proceeds face-only.
            voice_clip = self._record_clip()
            result = self._authenticate(buffer.tobytes(), voice_clip)
            if isinstance(result, str):
                return _login_error(result)
            with self._state_lock:
                self._session = result
            return {
                "ok": True,
                "user_id": result.user_id,
                "role": result.role,
                "name": result.name,
            }
        finally:
            self._release_camera()
            self._release_mic()
            self._end_busy()

    def whoami(self) -> dict:
        """Report the real session state. The frontend reconciles its UI to this.

        Re-checks the logged-in user's current status first, so a suspension
        applied mid-session (for example by S3 after an overdraft) takes effect
        the next time the frontend calls this. If the account is no longer
        Active, or no longer exists, the session is dropped and we report
        unauthenticated.
        """
        with self._state_lock:
            session = self._session
        if session is None:
            return {"ok": True, "authenticated": False}

        store = JsonStore(_DATA_DIR)
        if AccountManager(store).check_status(session.user_id) != "Active":
            with self._state_lock:
                # Clear only if the same session is still live (no login/logout
                # raced in between the status read and here).
                if self._session is session:
                    self._session = None
            return {"ok": True, "authenticated": False}
        return {
            "ok": True,
            "authenticated": True,
            "user_id": session.user_id,
            "role": session.role,
            "name": session.name,
        }

    def logout(self) -> dict:
        """End the current session. Safe to call when already signed out."""
        with self._state_lock:
            self._session = None
        return {"ok": True}

    def shutdown(self) -> None:
        """Release the devices and drop the session. Hooked to the window close."""
        self._release_camera()
        self._release_mic()
        with self._state_lock:
            self._session = None
            self._busy = False

    def _authenticate(self, image: bytes, voice_clip: bytes | None = None) -> Session | str:
        store = JsonStore(_DATA_DIR)
        auth = BiometricAuth(store, _DATA_DIR, FaceRecognizer(store))
        return auth.login(image, voice_clip)

    # --- internals ---

    def _begin_busy(self) -> bool:
        with self._state_lock:
            if self._busy:
                return False
            self._busy = True
            return True

    def _end_busy(self) -> None:
        with self._state_lock:
            self._busy = False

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

    def _record_clip(self) -> bytes | None:
        """Record a short voice clip and return it as WAV bytes (or None).

        Returns None when the voice extra is not installed or no input device is
        present, so login and registration degrade to face-only. Imports are
        lazy (the base package has no audio stack); `rec` + `wait` finishes and
        closes the stream, and callers also call `_release_mic` in `finally`,
        mirroring the camera handling.
        """
        with self._mic_lock:
            try:
                import io

                import sounddevice as sd
                import soundfile as sf
            except (ImportError, OSError):
                # Voice extra not installed, or PortAudio failed to load.
                return None
            try:
                devices = sd.query_devices()
                if not any(d["max_input_channels"] > 0 for d in devices):
                    return None
                frames = int(VOICE_CLIP_SECONDS * VOICE_SAMPLE_RATE)
                recording = sd.rec(
                    frames, samplerate=VOICE_SAMPLE_RATE, channels=1, dtype="float32"
                )
                sd.wait()  # rec + wait completes and closes the stream
                buffer = io.BytesIO()
                sf.write(buffer, recording, VOICE_SAMPLE_RATE, format="WAV")
                return buffer.getvalue()
            except (sd.PortAudioError, OSError):
                return None

    def _release_mic(self) -> None:
        with self._mic_lock:
            try:
                import sounddevice as sd
            except (ImportError, OSError):
                return
            try:
                sd.stop()
            except sd.PortAudioError:
                return


def _login_error(message: str) -> dict:
    """Classify a BiometricAuth.login error string into a recovery `kind`."""
    if message.startswith("Account suspended"):
        kind = "suspended"
    elif message == "No camera or microphone found":
        kind = "no_camera"
    else:
        kind = "no_match"
    return {"ok": False, "error": message, "kind": kind}
