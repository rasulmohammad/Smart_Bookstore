"""Biometric login and enrollment (design 1.3, class BiometricAuth).

This slice implements `enroll_user` (face only for now). `login` and
`create_session` land with the login slice.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from smart_bookstore.auth.faces import FaceRecognizer
from smart_bookstore.storage import JsonStore


class Samples(TypedDict):
    """Enrollment samples: raw image / audio bytes."""

    faces: list[bytes]
    voices: list[bytes]


class BiometricAuth:
    """Enroll a user's biometrics. Voice is wired in a later worktree."""

    def __init__(self, store: JsonStore, data_dir: str | Path, faces: FaceRecognizer) -> None:
        self._store = store
        self._data_dir = Path(data_dir)
        self._faces = faces

    def enroll_user(self, user_id: int, samples: Samples) -> bool:
        """Save a user's face samples, write a Biometric Profile, and train the model.

        Returns False if there are no face samples or the user does not exist.
        Voice samples are optional in this slice (face only); the voice path is
        recorded only when voice clips are supplied.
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

        return self._faces.train_model([(user_id, image) for image in faces])


def _save_samples(folder: Path, blobs: list[bytes], suffix: str) -> None:
    """Write each blob to folder/<index>.<suffix>, creating the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    for index, blob in enumerate(blobs):
        (folder / f"{index}.{suffix}").write_bytes(blob)
