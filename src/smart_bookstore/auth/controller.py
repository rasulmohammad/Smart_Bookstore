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
import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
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
# resamples internally, so 16 kHz mono is enough and keeps the clip small. The
# backend trims silence before embedding, so the clip must hold enough actual
# speech to make a stable speaker embedding; 6 s with a continuous utterance is
# the reliable floor. Shorter clips scored erratically (see the auth log).
VOICE_CLIP_SECONDS = 6
VOICE_SAMPLE_RATE = 16000

# Camera indices to probe when discovering devices. OpenCV has no device-list
# API, so we try to open each index in turn. A small bound keeps discovery quick
# and avoids flashing every camera's indicator light; it covers a built-in camera
# plus a few USB ones. Raise it if more simultaneous cameras must be supported.
MAX_CAMERA_PROBE = 5

_NOT_SU = {"ok": False, "error": "Sign in as a super-user to manage accounts."}

# The demo Super-User signs in with a password instead of face and voice, so the admin
# screens can be shown on any computer. The username is reserved for this account. Only the
# SHA-256 of the password is kept here; the password itself is "GMI" (see the README).
ADMIN_NAME = "admin"
_ADMIN_PASSWORD_SHA256 = "ace4b3ed99a76cdc2253412716cb5e0b4b0b33273c55dd6a483e0867a32d65d4"


class AuthController:
    """Auth subsystem logic: registration, face + voice login, and the live session."""

    def __init__(self, deposit: Callable[[int, int], dict] | None = None) -> None:
        # S3's deposit call, injected by AppApi (UC-08).
        self._deposit = deposit
        self._name: str | None = None
        self._face: bytes | None = None
        self._voice: bytes | None = None
        self._camera: cv2.VideoCapture | None = None
        # The camera index the preview opens and the mic device the recorder
        # uses. Both are chosen in the GUI; the mic defaults to the system input
        # device (None) until the user picks one.
        self._camera_index: int = 0
        self._mic_index: int | None = None
        # cv2.VideoCapture is not thread-safe and pywebview runs each js_api call
        # on a worker thread. This lock serializes read vs release so a preview
        # read can never touch a camera another thread is releasing (SIGSEGV).
        self._camera_lock = threading.Lock()
        # Serializes microphone stream lifecycle (open, switch, close) across
        # the worker threads, mirroring the camera lock.
        self._mic_lock = threading.Lock()
        # Guards session state and the single-flight flag below.
        self._state_lock = threading.Lock()
        self._session: Session | None = None
        # True while a login or a registration-completion is running, so a second
        # overlapping attempt (rapid clicks, a stale call) is refused, not run.
        self._busy = False
        # Reused face recognizer for the Stage 1 "is a face in frame?" check, so
        # the detector loads once rather than per preview poll.
        self._face_recognizer: FaceRecognizer | None = None
        # Voice recording state. One input stream stays open while the mic setup
        # and voice screens are shown; its callback keeps `_record_level` current
        # for the live meter and, while `_recording` is set, collects frames into
        # `_record_chunks` until `_record_target` is reached. Polling the level is
        # then a cheap field read instead of opening the device on every tick,
        # which previously backed up the bridge and made the meter slow to appear
        # and recording slow to stop.
        self._mic_stream = None
        self._recording = False
        self._recording_cancelled = False
        self._record_level = 0.0
        self._record_chunks: list = []
        self._record_collected = 0
        self._record_target = 0
        self._record_done = threading.Event()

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
        if clean.casefold() == ADMIN_NAME:
            return {"ok": False, "error": "This username is reserved"}
        store = JsonStore(_DATA_DIR)
        if username_exists(store, clean):
            return {"ok": False, "error": "This user already has an account"}
        self._name = clean
        return {"ok": True}

    def open_camera(self) -> dict:
        """Open the currently selected webcam for the live preview."""
        with self._camera_lock:
            if self._camera is None:
                self._camera = cv2.VideoCapture(self._camera_index)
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

    def list_cameras(self) -> dict:
        """Discover cameras by trying to open each probe index.

        Enumeration and access are not the same thing: a camera that exists may
        still fail to deliver frames (in use by another app, failed to start).
        So each entry's `available` reflects whether we could open it *and* read
        one frame, not merely that an index responded. Releases the live preview
        camera first so probing does not fight it; the frontend reopens the
        chosen one with `select_camera`.

        Returns {ok, devices: [{index, name, available, selected}], selected}.
        A camera busy in another app usually cannot be opened at all, so it may
        be absent from the list rather than present-and-unavailable.
        """
        self._release_camera()
        names = _camera_names()
        devices = []
        with self._camera_lock:
            for index in range(MAX_CAMERA_PROBE):
                opened, read_ok = _probe_camera(index)
                if not opened:
                    continue
                devices.append(
                    {
                        "index": index,
                        "name": names[index] if index < len(names) else f"Camera {index}",
                        "available": read_ok,
                        "selected": index == self._camera_index,
                    }
                )
        return {"ok": True, "devices": devices, "selected": self._camera_index}

    def select_camera(self, index: int) -> dict:
        """Switch to a camera and open it for the preview.

        Releases the previous stream before opening the new one. Reports the
        real access result so the UI can show a precise state rather than a
        blank frame: {ok} on success, or {ok: False, error, kind} where kind is
        "unavailable" (could not open: disconnected or in use) or "init_failed"
        (opened but sends no video).
        """
        try:
            index = int(index)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Invalid camera selection.", "kind": "init_failed"}
        self._camera_index = index
        self._release_camera()
        with self._camera_lock:
            cam = cv2.VideoCapture(index)
            opened = cam.isOpened()
            read_ok = False
            if opened:
                read_ok, _ = cam.read()
            if opened and read_ok:
                self._camera = cam
            else:
                cam.release()
                self._camera = None
        if not opened:
            return {
                "ok": False,
                "error": "This camera could not be opened. It may be disconnected "
                "or in use by another app.",
                "kind": "unavailable",
            }
        if not read_ok:
            return {
                "ok": False,
                "error": "This camera opened but is not sending video. Try another device.",
                "kind": "init_failed",
            }
        return {"ok": True, "index": index}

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
        """Grab the current frame as the face sample (held until completion).

        Returns the captured image as a base64 PNG so the GUI can show it for
        review and keep it in memory across steps, without re-reading the camera.
        """
        frame = self._read_frame()
        if frame is None:
            return {"ok": False, "error": "Could not read from the webcam"}
        encoded, buffer = cv2.imencode(".png", frame)
        if not encoded:
            return {"ok": False, "error": "Could not encode the frame"}
        self._face = buffer.tobytes()
        return {"ok": True, "frame": base64.b64encode(self._face).decode("ascii")}

    def check_face(self) -> dict:
        """Report whether a face is visible in the current preview frame.

        Powers Stage 1 verification: the GUI only enables capture once a face is
        in frame. Returns {ok, face, available}. `available` is False when the
        face detector cannot run (the `face` extra is not installed, or the
        backend failed to load), and the GUI then does not block capture on face
        presence. Returns {ok: False} when there is no frame to check.
        """
        frame = self._read_frame()
        if frame is None:
            return {"ok": False}
        encoded, buffer = cv2.imencode(".png", frame)
        if not encoded:
            return {"ok": False}
        try:
            face = self._face_detector().detect_face(buffer.tobytes())
        except (ImportError, OSError, RuntimeError, ValueError):
            return {"ok": True, "face": False, "available": False}
        return {"ok": True, "face": face is not None, "available": True}

    def _face_detector(self) -> FaceRecognizer:
        if self._face_recognizer is None:
            self._face_recognizer = FaceRecognizer(JsonStore(_DATA_DIR))
        return self._face_recognizer

    def close_camera(self) -> dict:
        self._release_camera()
        return {"ok": True}

    def capture_voice(self) -> dict:
        """Record a voice sample for registration or login (held until used).

        Returns {ok: True, captured: bool}, with `cancelled: True` added when the
        user aborted via `cancel_recording`. When no microphone is available the
        clip is None and `captured` is False; the GUI treats that as a failed,
        required step (a voice recording is mandatory, see AGENTS.md Section 4).
        """
        with self._state_lock:
            self._recording_cancelled = False
        clip = self._record_clip()
        with self._state_lock:
            cancelled = self._recording_cancelled
            self._recording_cancelled = False
        if cancelled:
            self._voice = None
            return {"ok": True, "captured": False, "cancelled": True}
        self._voice = clip
        return {"ok": True, "captured": clip is not None}

    def cancel_recording(self) -> dict:
        """Abort an in-flight voice recording.

        Sets a flag the record loop checks between blocks; it stops and the clip
        is discarded. Safe to call when nothing is recording.
        """
        with self._state_lock:
            self._recording_cancelled = True
        return {"ok": True}

    def recording_level(self) -> dict:
        """The current input level (0..1) while a clip records, for the meter."""
        return {"ok": True, "level": self._record_level}

    def voice_clip_seconds(self) -> dict:
        """The fixed clip length, so the GUI can show a matching countdown."""
        return {"ok": True, "seconds": VOICE_CLIP_SECONDS}

    def close_mic(self) -> dict:
        self._close_mic_stream()
        return {"ok": True}

    def list_microphones(self) -> dict:
        """Discover input devices through PortAudio.

        Lists only devices with at least one input channel, and marks each
        `available` by asking PortAudio whether it can actually open that device
        at the clip's rate (enumeration vs. access again). Returns
        {ok, devices: [{index, name, available, selected}], selected, reason?}.
        When the voice extra is not installed or PortAudio is unavailable,
        returns an empty list with reason "no_audio".
        """
        with self._mic_lock:
            try:
                import sounddevice as sd
            except (ImportError, OSError):
                return {"ok": True, "devices": [], "selected": None, "reason": "no_audio"}
            try:
                all_devices = sd.query_devices()
                default_in = _default_input_index(sd)
            except (sd.PortAudioError, OSError):
                return {"ok": True, "devices": [], "selected": None, "reason": "no_audio"}
            if self._mic_index is None:
                self._mic_index = default_in
            devices = []
            for index, dev in enumerate(all_devices):
                if dev["max_input_channels"] <= 0:
                    continue
                selected = index == self._mic_index or (
                    self._mic_index is None and index == default_in
                )
                devices.append(
                    {
                        "index": index,
                        "name": dev["name"],
                        "available": _mic_usable(sd, index),
                        "selected": selected,
                    }
                )
        return {"ok": True, "devices": devices, "selected": self._mic_index}

    def select_microphone(self, index: int) -> dict:
        """Switch the recording input device.

        Closes the current monitoring stream, stores the new index, checks
        PortAudio can open it at the clip rate, then opens the monitoring stream
        on the new device. Returns {ok} or {ok: False, error, kind}.
        """
        try:
            index = int(index)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Invalid microphone selection.", "kind": "init_failed"}
        self._close_mic_stream()
        self._mic_index = index
        try:
            import sounddevice as sd
        except (ImportError, OSError):
            return {"ok": False, "error": "Audio support is not installed.", "kind": "no_audio"}
        if not _mic_usable(sd, index):
            return {
                "ok": False,
                "error": "This microphone could not be opened. It may be disconnected or in use.",
                "kind": "unavailable",
            }
        # Point PortAudio's default input at the new device too, so no later
        # call falls back to the previous one after a switch (e.g. AirPods ->
        # a USB mic). Our own stream passes `device` explicitly as well.
        try:
            sd.default.device = (index, sd.default.device[1])
        except (sd.PortAudioError, ValueError, OSError, TypeError, IndexError):
            pass
        if not self._ensure_mic_stream():
            return {
                "ok": False,
                "error": "This microphone could not be opened. It may be disconnected or in use.",
                "kind": "unavailable",
            }
        return {"ok": True, "index": index}

    def mic_level(self) -> dict:
        """The selected mic's current input level (0..1) for the live meter.

        Returns the level the monitoring stream's callback keeps updated, opening
        that stream on first use. This is a cheap field read, so the frontend can
        poll it every tick without opening the device each time (which backed up
        the bridge and made the meter slow to appear). Returns {ok: False} when
        no usable audio device or stack is present.
        """
        if not self._ensure_mic_stream():
            return {"ok": False}
        return {"ok": True, "level": self._record_level}

    def complete_registration(self) -> dict:
        """Write the account. Both a face and a voice sample are required."""
        if not self._begin_busy():
            return {"ok": False, "error": "Please wait for the current step to finish."}
        try:
            if self._name is None:
                return {"ok": False, "error": "No username set"}
            if self._face is None:
                return {"ok": False, "error": "Capture your face first"}
            if self._voice is None:
                return {"ok": False, "error": "Record your voice first"}
            voice_clips = [self._voice]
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

    def login_from_samples(self) -> dict:
        """Match the held face + voice samples and open a session.

        The GUI captures the face (on a countdown) and records the voice on
        separate steps before this runs; both are mandatory, so the samples are
        read from state here rather than grabbed live. They must identify the
        same user (see `BiometricAuth.login`).

        On success stores the session and returns {ok, user_id, role, name}. On
        failure returns {ok: False, error, kind}, where `kind` tells the frontend
        how to recover: "no_camera" (no face held), "no_match" (retry), or "busy"
        (an attempt is already running).

        A suspended account signs in to a restricted session and returns
        {ok, suspended: True, name}: it can only deposit (UC-08).
        """
        if not self._begin_busy():
            return {
                "ok": False,
                "error": "A sign-in attempt is already in progress.",
                "kind": "busy",
            }
        try:
            if self._face is None:
                return {
                    "ok": False,
                    "error": "Capture your face first, then try again.",
                    "kind": "no_camera",
                }
            if self._voice is None:
                return {
                    "ok": False,
                    "error": "Record your voice first, then try again.",
                    "kind": "no_match",
                }
            result = self._authenticate(self._face, self._voice)
            if isinstance(result, str):
                return _login_error(result)
            with self._state_lock:
                self._session = result
            if result.suspended:
                return {"ok": True, "suspended": True, "name": result.name}
            return {
                "ok": True,
                "user_id": result.user_id,
                "role": result.role,
                "name": result.name,
            }
        finally:
            self._face = None
            self._voice = None
            self._release_camera()
            self._release_mic()
            self._end_busy()

    def admin_login(self, password: str) -> dict:
        """Sign in as the demo Super-User with the password. No face or voice is used.

        Creates the `admin` account on first use. Returns {ok, user_id, role, name}.
        """
        digest = hashlib.sha256(str(password or "").encode()).hexdigest()
        if not hmac.compare_digest(digest, _ADMIN_PASSWORD_SHA256):
            return {"ok": False, "error": "Wrong password."}
        admin = _ensure_admin(JsonStore(_DATA_DIR))
        self._release_camera()
        self._release_mic()
        with self._state_lock:
            self._session = Session(
                user_id=admin["user_id"],
                role="SU",
                login_time=datetime.now(UTC).isoformat(),
                name=admin["name"],
            )
        return {"ok": True, "user_id": admin["user_id"], "role": "SU", "name": admin["name"]}

    def whoami(self) -> dict:
        """Report the real session state. The frontend reconciles its UI to this.

        Re-checks the logged-in user's current status first, so a suspension
        applied mid-session (for example by S3 after an overdraft) takes effect
        the next time the frontend calls this. If the account is no longer
        Active, or no longer exists, the session is dropped and we report
        unauthenticated.

        A restricted (suspended) session is also reported as unauthenticated,
        with `suspended: True`, and without a user_id or role, so no other
        screen treats it as a signed-in user.
        """
        with self._state_lock:
            session = self._session
        if session is None:
            return {"ok": True, "authenticated": False}

        store = JsonStore(_DATA_DIR)
        expected = "Suspended" if session.suspended else "Active"
        if AccountManager(store).check_status(session.user_id) != expected:
            with self._state_lock:
                # Clear only if the same session is still live (no login/logout
                # raced in between the status read and here).
                if self._session is session:
                    self._session = None
            return {"ok": True, "authenticated": False}
        if session.suspended:
            return {
                "ok": True,
                "authenticated": False,
                "suspended": True,
                "name": session.name,
                "balance": self._user_balance(store, session.user_id),
                "reason": _open_suspensions(store).get(session.user_id, {}).get("reason"),
            }
        return {
            "ok": True,
            "authenticated": True,
            "user_id": session.user_id,
            # Read from users.json, so a VIP promotion or demotion shows without signing in again.
            "role": self._user_role(store, session.user_id, session.role),
            "name": session.name,
            "balance": self._user_balance(store, session.user_id),
        }

    def _user_role(self, store: JsonStore, user_id: int, fallback: str) -> str:
        """The user's current role from users.json, or `fallback` if the record is missing."""
        for user in store.read("users", default=[]):
            if user.get("user_id") == user_id:
                return user.get("role", fallback)
        return fallback

    def _user_balance(self, store: JsonStore, user_id: int) -> int:
        """The user's current balance in cents, for the Home screen. 0 if not found."""
        for user in store.read("users", default=[]):
            if user.get("user_id") == user_id:
                return user.get("balance", 0)
        return 0

    def logout(self) -> dict:
        """End the current session. Safe to call when already signed out."""
        with self._state_lock:
            self._session = None
        return {"ok": True}

    # --- suspended account: deposit only (UC-08) ---

    def deposit_while_suspended(self, amount_cents: int) -> dict:
        """Add money to the signed-in suspended account. Never takes a user id."""
        with self._state_lock:
            session = self._session
        if (
            self._deposit is None
            or session is None
            or not session.suspended
            or AccountManager(JsonStore(_DATA_DIR)).check_status(session.user_id) != "Suspended"
        ):
            return {"ok": False, "error": "Sign in to a suspended account to deposit here."}
        return self._deposit(session.user_id, amount_cents)

    # --- super-user: suspended accounts (UC-03) ---

    def list_suspended(self) -> dict:
        """Every suspended account with its open reason, reinstatable first. SU only."""
        store = JsonStore(_DATA_DIR)
        if self._su_id(store) is None:
            return dict(_NOT_SU)
        open_records = _open_suspensions(store)
        accounts = [
            {
                "user_id": u["user_id"],
                "name": u["name"],
                "balance": u["balance"],
                "warnings": u["warnings"],
                "reason": open_records.get(u["user_id"], {}).get("reason"),
                "suspended_at": open_records.get(u["user_id"], {}).get("suspended_at"),
            }
            for u in store.read("users", default=[])
            if u["status"] == "Suspended"
        ]
        accounts.sort(key=lambda a: a["balance"] <= 0)
        return {"ok": True, "accounts": accounts}

    def reinstate(self, user_id: int) -> dict:
        """Reinstate a suspended account as the signed-in SU."""
        store = JsonStore(_DATA_DIR)
        su_id = self._su_id(store)
        if su_id is None:
            return dict(_NOT_SU)
        if not AccountManager(store).reinstate_user(user_id, su_id):
            return {
                "ok": False,
                "error": "Not reinstated. The account must be suspended with a balance above $0.",
            }
        _resolve_notifications(store, user_id, su_id)
        return {"ok": True}

    def list_notifications(self) -> dict:
        """Suspended accounts whose balance is now above $0, ready to reinstate. SU only.

        A deposit that lifts a suspended account above $0 saves a notification (event A, root
        AGENTS.md Section 4). The list is built from the accounts themselves, so an account is
        never missed, and each row carries the notification time when there is one.
        """
        store = JsonStore(_DATA_DIR)
        if self._su_id(store) is None:
            return dict(_NOT_SU)
        notified = {
            n["user_id"]: n["created_at"]
            for n in store.read("notifications", default=[])
            if n.get("resolved_at") is None
        }
        open_records = _open_suspensions(store)
        items = [
            {
                "user_id": u["user_id"],
                "name": u["name"],
                "balance": u["balance"],
                "warnings": u["warnings"],
                "reason": open_records.get(u["user_id"], {}).get("reason"),
                "notified_at": notified.get(u["user_id"]),
            }
            for u in store.read("users", default=[])
            if u["status"] == "Suspended" and u["balance"] > 0
        ]
        items.sort(key=lambda i: i["notified_at"] or "", reverse=True)
        return {"ok": True, "notifications": items}

    def _su_id(self, store: JsonStore) -> int | None:
        """The signed-in super-user's id, or None. The page's own role is never trusted."""
        with self._state_lock:
            session = self._session
        if session is None or session.role != "SU":
            return None
        if AccountManager(store).check_status(session.user_id) != "Active":
            return None
        return session.user_id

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
        """Capture a fixed-length clip from the open monitoring stream.

        Arms the stream's callback to collect frames, so capture needs no second
        device open: it starts at once and stops as soon as the clip is full.
        Checks the cancel flag before each short wait, so `cancel_recording` can
        abort it. Returns None when the voice extra/stack is unavailable, the
        device cannot be opened, or the recording was cancelled, so the mandatory
        -voice step blocks (no face-only fallback; see AGENTS.md Section 4).
        """
        if not self._ensure_mic_stream():
            return None
        try:
            import io

            import numpy as np
            import soundfile as sf
        except (ImportError, OSError):
            return None
        self._record_chunks = []
        self._record_collected = 0
        self._record_target = int(VOICE_CLIP_SECONDS * VOICE_SAMPLE_RATE)
        self._record_done.clear()
        self._recording = True
        try:
            while True:
                with self._state_lock:
                    if self._recording_cancelled:
                        return None
                if self._record_done.wait(timeout=0.05):
                    break
        finally:
            self._recording = False
        chunks = self._record_chunks
        self._record_chunks = []
        if not chunks:
            return None
        recording = np.concatenate(chunks)[: self._record_target]
        buffer = io.BytesIO()
        sf.write(buffer, recording, VOICE_SAMPLE_RATE, format="WAV")
        return buffer.getvalue()

    def _ensure_mic_stream(self) -> bool:
        """Open the monitoring stream on the selected mic if it is not open.

        One stream serves both the live meter and clip capture, so the device is
        opened once per visit to the mic/voice screens rather than on every meter
        poll. Its callback runs on PortAudio's thread: it keeps `_record_level`
        current and, while `_recording` is set, collects frames until the clip is
        full. Returns False when the voice stack is missing or the device cannot
        be opened.
        """
        with self._mic_lock:
            if self._mic_stream is not None:
                return True
            try:
                import numpy as np
                import sounddevice as sd
            except (ImportError, OSError):
                return False
            block = int(0.05 * VOICE_SAMPLE_RATE)

            def callback(indata, frames, time_info, status):
                chunk = np.array(indata, copy=True)
                rms = float(np.sqrt(np.mean(np.square(chunk)))) if chunk.size else 0.0
                self._record_level = min(1.0, rms * 8.0)
                if self._recording:
                    self._record_chunks.append(chunk)
                    self._record_collected += len(chunk)
                    if self._record_collected >= self._record_target:
                        self._recording = False
                        self._record_done.set()

            try:
                stream = sd.InputStream(
                    samplerate=VOICE_SAMPLE_RATE,
                    channels=1,
                    dtype="float32",
                    device=self._mic_index,
                    blocksize=block,
                    callback=callback,
                )
                stream.start()
            except (sd.PortAudioError, OSError, ValueError):
                return False
            self._mic_stream = stream
            return True

    def _close_mic_stream(self) -> None:
        """Stop and close the monitoring stream, if open."""
        with self._mic_lock:
            stream = self._mic_stream
            self._mic_stream = None
            self._recording = False
            self._record_level = 0.0
            if stream is None:
                return
            try:
                import sounddevice as sd
            except (ImportError, OSError):
                return
            try:
                stream.stop()
                stream.close()
            except (sd.PortAudioError, OSError):
                pass

    def _release_mic(self) -> None:
        self._close_mic_stream()


def _ensure_admin(store: JsonStore) -> dict:
    """Return the demo Super-User account, creating it (or fixing its role) if needed."""
    users = store.read("users", default=[])
    admin = next((u for u in users if u["name"].casefold() == ADMIN_NAME), None)
    if admin is None:
        admin = {
            "user_id": max((u["user_id"] for u in users), default=0) + 1,
            "name": ADMIN_NAME,
            "role": "SU",
            "status": "Active",
            "balance": 0,
            "warnings": 0,
            "demoted": False,
            "created_at": datetime.now(UTC).isoformat(),
        }
        users.append(admin)
    elif admin["role"] == "SU" and admin["status"] == "Active":
        return admin
    else:
        admin["role"] = "SU"
        admin["status"] = "Active"
    store.write("users", users)
    return admin


def _resolve_notifications(store: JsonStore, user_id: int, su_id: int) -> None:
    """Close the user's open reinstatement notifications after an SU reinstates them."""
    notes = store.read("notifications", default=[])
    changed = False
    for note in notes:
        if note["user_id"] == user_id and note.get("resolved_at") is None:
            note["resolved_at"] = datetime.now(UTC).isoformat()
            note["resolved_by"] = su_id
            changed = True
    if changed:
        store.write("notifications", notes)


def _open_suspensions(store: JsonStore) -> dict[int, dict]:
    """The unresolved Suspension record of each user who has one, by user_id."""
    records = store.read("suspensions", default=[])
    return {r["user_id"]: r for r in records if r["reinstated_at"] is None}


def _probe_camera(index: int) -> tuple[bool, bool]:
    """Try to open one camera index. Returns (opened, read_one_frame).

    Opening and reading are separate signals: `opened` means the index responded,
    `read_ok` means it actually delivered a frame. Always releases the handle.
    """
    cam = None
    try:
        cam = cv2.VideoCapture(index)
        opened = cam.isOpened()
        read_ok = False
        if opened:
            read_ok, _ = cam.read()
        return opened, bool(read_ok)
    except cv2.error:
        return False, False
    finally:
        if cam is not None:
            cam.release()


def _camera_names() -> list[str]:
    """Best-effort human-readable camera names, indexed to match OpenCV order.

    OpenCV exposes no device names, so on macOS we read them from
    `system_profiler`. The order usually matches OpenCV's AVFoundation order but
    is not guaranteed; a mismatch only affects the label, never which device is
    opened. Returns [] on any other platform or on failure, and the caller falls
    back to "Camera N".
    """
    if sys.platform != "darwin":
        return []
    try:
        out = subprocess.run(
            ["system_profiler", "-json", "SPCameraDataType"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        data = json.loads(out.stdout)
        return [c.get("_name", "") for c in data.get("SPCameraDataType", [])]
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError):
        return []


def _default_input_index(sd) -> int | None:
    """The system default input device index, or None if there is not one."""
    default = getattr(sd.default, "device", None)
    if isinstance(default, (list, tuple)) and default:
        value = default[0]
        if isinstance(value, int) and value >= 0:
            return value
    return None


def _mic_usable(sd, index: int) -> bool:
    """Whether PortAudio can open this input device at the clip's rate."""
    try:
        sd.check_input_settings(device=index, channels=1, samplerate=VOICE_SAMPLE_RATE)
        return True
    except (sd.PortAudioError, ValueError, OSError):
        return False


def _login_error(message: str) -> dict:
    """Classify a BiometricAuth.login error string into a recovery `kind`."""
    if message == "No camera or microphone found":
        kind = "no_camera"
    else:
        kind = "no_match"
    return {"ok": False, "error": message, "kind": kind}
