"""Register-account flow: create the User, then enroll biometrics.

AGENTS.md Section 3 has no create-user method; `enroll_user` assumes the user
already exists. So account creation lives here in the controller layer (open
question for the team). The approved design: this flow writes the User, then
calls `BiometricAuth.enroll_user`. Face is required; voice is enrolled too when
a clip is captured.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from smart_bookstore.auth.biometric_auth import BiometricAuth
from smart_bookstore.auth.faces import FaceRecognizer
from smart_bookstore.auth.voice import VoiceClassifier
from smart_bookstore.storage import JsonStore


class User(TypedDict):
    """A record in users.json (shared S1 entity)."""

    user_id: int
    name: str
    role: str
    status: str
    balance: int
    warnings: int
    demoted: bool
    created_at: str


def username_exists(store: JsonStore, name: str) -> bool:
    """True if a user with this username already exists (case-insensitive)."""
    target = (name or "").strip().casefold()
    if not target:
        return False
    users: list[User] = store.read("users", default=[])
    return any(user["name"].casefold() == target for user in users)


def register_account(
    store: JsonStore,
    data_dir: str | Path,
    name: str,
    face_images: list[bytes],
    voice_clips: list[bytes] | None = None,
    faces: FaceRecognizer | None = None,
    voices: VoiceClassifier | None = None,
) -> User:
    """Create a Registered Customer and enroll their face (and voice, if given).

    The username (`name`) must be unique. Raises ValueError when it is blank,
    already taken, or no face image is supplied, and RuntimeError if enrollment
    fails (the new user is rolled back first). `voice_clips` are optional: when
    present they are indexed too; when absent the account is face-only. Pass
    `faces`/`voices` to inject recognizers (tests do); otherwise defaults are
    built on `store`.
    """
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("name is required")
    if not face_images:
        raise ValueError("at least one face image is required")

    users: list[User] = store.read("users", default=[])
    if any(user["name"].casefold() == clean_name.casefold() for user in users):
        raise ValueError("This user already has an account")
    next_id = max((user["user_id"] for user in users), default=0) + 1
    user: User = {
        "user_id": next_id,
        "name": clean_name,
        "role": "RC",
        "status": "Active",
        "balance": 0,
        "warnings": 0,
        "demoted": False,
        "created_at": datetime.now(UTC).isoformat(),
    }
    store.write("users", [*users, user])

    recognizer = faces if faces is not None else FaceRecognizer(store)
    auth = BiometricAuth(store, data_dir, recognizer, voices=voices)
    enrolled = auth.enroll_user(next_id, {"faces": face_images, "voices": voice_clips or []})
    if not enrolled:
        store.write("users", users)  # roll back the orphaned account
        raise RuntimeError("enrollment failed")

    return user
