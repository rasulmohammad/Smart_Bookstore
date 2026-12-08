"""Biometric login and enrollment (design 1.3, class BiometricAuth).

Implements `enroll_user`, `login`, and `create_session`. Login matches **face and
voice**: when both a camera frame and a voice clip are given, both must identify
the same user. If one device is missing (only a frame, or only a clip), the
available method alone is used (UC-01). Face uses FaceRecognizer (MTCNN +
facenet); voice uses VoiceClassifier (text-independent speaker embeddings).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.auth.faces import FaceRecognizer
from smart_bookstore.auth.voice import VoiceClassifier
from smart_bookstore.storage import JsonStore


class Samples(TypedDict):
    """Enrollment samples: raw image / audio bytes."""

    faces: list[bytes]
    voices: list[bytes]


@dataclass(frozen=True)
class Session:
    """A logged-in user's session. The GUI opens the dashboard for `role`."""

    user_id: int
    role: str
    login_time: str
    name: str = ""


class BiometricAuth:
    """Enroll and log in users by face and voice (both captured by the GUI)."""

    def __init__(
        self,
        store: JsonStore,
        data_dir: str | Path,
        faces: FaceRecognizer,
        accounts: AccountManager | None = None,
        voices: VoiceClassifier | None = None,
    ) -> None:
        self._store = store
        self._data_dir = Path(data_dir)
        self._faces = faces
        self._accounts = accounts if accounts is not None else AccountManager(store)
        self._voices = voices if voices is not None else VoiceClassifier(store)

    def login(self, face_image: bytes | None, voice_clip: bytes | None = None) -> Session | str:
        """Log a user in by face and voice, then check the account is active.

        Both methods must agree when both are supplied; a single method is used
        only when its device is the one available (UC-01). Returns a Session on
        success, or an error message (string) otherwise.
        """
        if face_image is None and voice_clip is None:
            return "No camera or microphone found"

        face_id = None
        if face_image is not None:
            face = self._faces.detect_face(face_image)
            if face is None:
                return "Biometric Verification Failed"
            face_id = self._faces.identify_face(face)
            if face_id is None:
                return "Biometric Verification Failed"

        voice_id = None
        if voice_clip is not None:
            voice_id = self._voices.identify_speaker(voice_clip)
            if voice_id is None:
                return "Biometric Verification Failed"

        if face_id is not None and voice_id is not None and face_id != voice_id:
            return "Identity mismatch, please try again"

        user_id = face_id if face_id is not None else voice_id
        if self._accounts.check_status(user_id) == "Suspended":
            return self._suspension_notice(user_id)

        users = self._store.read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), None)
        if user is None:
            return "Biometric Verification Failed"
        return self.create_session(user)

    def create_session(self, user: dict) -> Session:
        """Start a session for a logged-in user."""
        return Session(
            user_id=user["user_id"],
            role=user["role"],
            login_time=datetime.now(UTC).isoformat(),
            name=user.get("name", ""),
        )

    def enroll_user(self, user_id: int, samples: Samples) -> bool:
        """Save a user's samples, write a Biometric Profile, and index face and voice.

        Returns False if there are no face samples or the user does not exist.
        Voice clips are indexed when supplied; the voice path is recorded only
        then. The GUI captures voice when a mic is present; without one, the
        account is enrolled face-only.
        """
        faces = samples.get("faces") or []
        voices = samples.get("voices") or []
        if not faces:
            return False

        users = self._store.read("users", default=[])
        if not any(user["user_id"] == user_id for user in users):
            return False

        face_dir = self._data_dir / "face_samples" / str(user_id)
        _save_samples(face_dir, faces, "png")
        voice_dir = self._data_dir / "voice_samples" / str(user_id)
        if voices:
            _save_samples(voice_dir, voices, "wav")

        profiles = self._store.read("biometric_profiles", default=[])
        profiles = [p for p in profiles if p["user_id"] != user_id]
        profiles.append(
            {
                "user_id": user_id,
                "face_label": user_id,
                "voice_label": user_id if voices else None,
                "face_sample_dir": str(face_dir),
                "voice_sample_dir": str(voice_dir) if voices else None,
                "enrolled_at": datetime.now(UTC).isoformat(),
            }
        )
        self._store.write("biometric_profiles", profiles)

        if not self._faces.train_model([(user_id, image) for image in faces]):
            return False
        if voices:
            return self._voices.train_model([(user_id, clip) for clip in voices])
        return True

    def _suspension_notice(self, user_id: int) -> str:
        records = self._store.read("suspensions", default=[])
        rec = next(
            (r for r in records if r["user_id"] == user_id and r["reinstated_at"] is None),
            None,
        )
        if rec is None:
            return "Account suspended"
        return f"Account suspended: {rec['reason']}"


def _save_samples(folder: Path, blobs: list[bytes], suffix: str) -> None:
    """Write each blob to folder/<index>.<suffix>, creating the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    for index, blob in enumerate(blobs):
        (folder / f"{index}.{suffix}").write_bytes(blob)
