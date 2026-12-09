"""Tests for in-GUI camera and microphone device selection (no real hardware).

Camera probing (`cv2.VideoCapture`) and the audio stack (`sounddevice`, `numpy`)
are replaced with fakes, so these exercise the controller's device discovery,
switching, and level sampling without touching a webcam or a microphone.
"""

import sys
import threading
import time

import pytest

from smart_bookstore.auth import controller


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, "_DATA_DIR", tmp_path)
    return controller.AuthController()


# --- camera ---


class FakeCapture:
    """Stand-in for cv2.VideoCapture: `opened`/`readable` drive the probe result."""

    def __init__(self, opened: bool, readable: bool) -> None:
        self._opened = opened
        self._readable = readable
        self.released = False

    def isOpened(self) -> bool:  # matches the cv2 API
        return self._opened

    def read(self):
        return (self._readable, b"frame" if self._readable else None)

    def release(self) -> None:
        self.released = True


def _fake_cameras(monkeypatch, table):
    """Patch cv2.VideoCapture so index -> (opened, readable) comes from `table`."""
    monkeypatch.setattr(controller, "_camera_names", list)

    def factory(index):
        opened, readable = table.get(index, (False, False))
        return FakeCapture(opened, readable)

    monkeypatch.setattr(controller.cv2, "VideoCapture", factory)


def test_list_cameras_reports_only_openable_and_flags_availability(api, monkeypatch):
    # Index 0 works, index 1 opens but sends no frame, index 2 does not open.
    _fake_cameras(monkeypatch, {0: (True, True), 1: (True, False), 2: (False, False)})

    res = api.list_cameras()

    assert res["ok"] is True
    indices = {d["index"]: d["available"] for d in res["devices"]}
    assert indices == {0: True, 1: False}  # index 2 absent (never opened)
    assert indices[0] is True and indices[1] is False
    assert res["devices"][0]["name"] == "Camera 0"  # fallback name


def test_list_cameras_marks_the_selected_index(api, monkeypatch):
    _fake_cameras(monkeypatch, {0: (True, True), 1: (True, True)})
    api._camera_index = 1

    res = api.list_cameras()

    selected = [d for d in res["devices"] if d["selected"]]
    assert [d["index"] for d in selected] == [1]


def test_select_camera_opens_and_holds_the_stream(api, monkeypatch):
    _fake_cameras(monkeypatch, {3: (True, True)})

    res = api.select_camera(3)

    assert res == {"ok": True, "index": 3}
    assert api._camera_index == 3
    assert api._camera is not None  # stream held for the preview


def test_select_camera_unavailable_when_it_will_not_open(api, monkeypatch):
    _fake_cameras(monkeypatch, {0: (False, False)})

    res = api.select_camera(0)

    assert res["ok"] is False
    assert res["kind"] == "unavailable"
    assert api._camera is None


def test_select_camera_init_failed_when_it_opens_but_sends_no_frame(api, monkeypatch):
    _fake_cameras(monkeypatch, {0: (True, False)})

    res = api.select_camera(0)

    assert res["ok"] is False
    assert res["kind"] == "init_failed"
    assert api._camera is None


# --- microphone ---


class FakePortAudioError(Exception):
    pass


class _FakeInputStream:
    """Callback-based input stream stand-in.

    On start() a daemon thread feeds silent blocks to the callback until stop(),
    mimicking a live device so the controller's meter and clip capture run.
    """

    def __init__(self, blocksize, callback):
        self._block = blocksize
        self._callback = callback
        self._running = False
        self._thread = None
        self.stopped = False
        self.closed = False

    def start(self):
        import numpy as np

        self._running = True

        def pump():
            while self._running:
                self._callback(
                    np.zeros((self._block, 1), dtype="float32"), self._block, None, None
                )
                time.sleep(0.001)

        self._thread = threading.Thread(target=pump, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1)
        self.stopped = True

    def close(self):
        self.closed = True


class FakeSounddevice:
    """Minimal sounddevice stand-in for discovery/selection/level tests."""

    PortAudioError = FakePortAudioError

    def __init__(self, devices, default_input=None, unusable=()):
        self._devices = devices
        self._unusable = set(unusable)

        class _Default:
            def __init__(self, inp):
                self.device = [inp if inp is not None else -1, -1]

        self.default = _Default(default_input)
        self.stream_device = None

    def query_devices(self):
        return self._devices

    def check_input_settings(self, device, channels, samplerate):
        if device in self._unusable:
            raise FakePortAudioError("cannot open")

    def stop(self):
        pass

    def InputStream(self, samplerate, channels, dtype, device=None, blocksize=None, callback=None):
        self.stream_device = device
        return _FakeInputStream(blocksize, callback)


def _install_mic(monkeypatch, fake):
    monkeypatch.setitem(sys.modules, "sounddevice", fake)


def test_list_microphones_lists_only_inputs_and_marks_default(api, monkeypatch):
    fake = FakeSounddevice(
        devices=[
            {"name": "Built-in Mic", "max_input_channels": 1},
            {"name": "Speakers", "max_input_channels": 0},
            {"name": "USB Mic", "max_input_channels": 2},
        ],
        default_input=0,
    )
    _install_mic(monkeypatch, fake)

    res = api.list_microphones()

    names = [(d["index"], d["name"], d["available"]) for d in res["devices"]]
    assert names == [(0, "Built-in Mic", True), (2, "USB Mic", True)]  # output skipped
    assert [d["index"] for d in res["devices"] if d["selected"]] == [0]
    assert api._mic_index == 0  # default adopted when none chosen yet


def test_list_microphones_flags_an_unopenable_device(api, monkeypatch):
    fake = FakeSounddevice(
        devices=[{"name": "USB Mic", "max_input_channels": 1}],
        default_input=0,
        unusable={0},
    )
    _install_mic(monkeypatch, fake)

    res = api.list_microphones()

    assert res["devices"][0]["available"] is False


def test_list_microphones_without_audio_stack_reports_reason(api, monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", None)  # import -> ImportError

    res = api.list_microphones()

    assert res == {"ok": True, "devices": [], "selected": None, "reason": "no_audio"}


def test_select_microphone_sets_the_index(api, monkeypatch):
    fake = FakeSounddevice(devices=[{"name": "USB Mic", "max_input_channels": 1}])
    _install_mic(monkeypatch, fake)

    res = api.select_microphone(2)

    assert res == {"ok": True, "index": 2}
    assert api._mic_index == 2


def test_select_microphone_unavailable_when_it_cannot_open(api, monkeypatch):
    fake = FakeSounddevice(devices=[{"name": "USB Mic", "max_input_channels": 1}], unusable={2})
    _install_mic(monkeypatch, fake)

    res = api.select_microphone(2)

    assert res["ok"] is False
    assert res["kind"] == "unavailable"


class _FakeSoundfile:
    @staticmethod
    def write(buffer, recording, rate, format):
        buffer.write(b"wav")


def test_record_clip_uses_the_selected_device(api, monkeypatch):
    fake = FakeSounddevice(devices=[{"name": "USB Mic", "max_input_channels": 1}])
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    monkeypatch.setitem(sys.modules, "soundfile", _FakeSoundfile)
    api._mic_index = 2

    clip = api._record_clip()

    assert clip == b"wav"
    assert fake.stream_device == 2  # streamed from the chosen device


def test_record_clip_cancelled_returns_none(api, monkeypatch):
    fake = FakeSounddevice(devices=[{"name": "USB Mic", "max_input_channels": 1}])
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    monkeypatch.setitem(sys.modules, "soundfile", _FakeSoundfile)
    api._recording_cancelled = True  # already cancelled before the first block

    assert api._record_clip() is None


def test_cancel_recording_sets_the_flag(api):
    assert api.cancel_recording() == {"ok": True}
    assert api._recording_cancelled is True


def test_capture_voice_cancelled_reports_cancelled_and_discards(api, monkeypatch):
    def fake_record():
        api._recording_cancelled = True  # the record loop was aborted

    monkeypatch.setattr(api, "_record_clip", fake_record)

    res = api.capture_voice()

    assert res == {"ok": True, "captured": False, "cancelled": True}
    assert api._voice is None


def test_recording_level_reports_current_level(api):
    api._record_level = 0.5
    assert api.recording_level() == {"ok": True, "level": 0.5}


def test_mic_level_returns_a_level(api, monkeypatch):
    fake = FakeSounddevice(devices=[{"name": "USB Mic", "max_input_channels": 1}])
    _install_mic(monkeypatch, fake)

    res = api.mic_level()

    assert res["ok"] is True
    assert 0.0 <= res["level"] <= 1.0


# --- face presence (Stage 1) ---


class FakeDetector:
    """Stand-in FaceRecognizer: detect_face returns a result or raises it."""

    def __init__(self, result):
        self._result = result

    def detect_face(self, image):
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def _fake_frame():
    import numpy as np

    return np.zeros((8, 8, 3), dtype="uint8")


def test_capture_face_returns_the_image_for_review(api, monkeypatch):
    monkeypatch.setattr(api, "_read_frame", _fake_frame)

    res = api.capture_face()

    assert res["ok"] is True
    assert res["frame"]  # base64 PNG for the review screen
    assert api._face is not None


def test_check_face_reports_a_visible_face(api, monkeypatch):
    monkeypatch.setattr(api, "_read_frame", _fake_frame)
    api._face_recognizer = FakeDetector(b"crop")

    assert api.check_face() == {"ok": True, "face": True, "available": True}


def test_check_face_reports_no_face(api, monkeypatch):
    monkeypatch.setattr(api, "_read_frame", _fake_frame)
    api._face_recognizer = FakeDetector(None)

    assert api.check_face() == {"ok": True, "face": False, "available": True}


def test_check_face_unavailable_when_detector_cannot_run(api, monkeypatch):
    monkeypatch.setattr(api, "_read_frame", _fake_frame)
    api._face_recognizer = FakeDetector(ImportError("no face extra"))

    assert api.check_face() == {"ok": True, "face": False, "available": False}


def test_check_face_without_camera_is_safe(api, monkeypatch):
    monkeypatch.setattr(api, "_read_frame", lambda: None)

    assert api.check_face() == {"ok": False}
