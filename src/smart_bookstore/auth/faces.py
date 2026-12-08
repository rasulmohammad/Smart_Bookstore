"""Face recognition for enrollment and login (design 1.3, class FaceRecognizer).

Pretrained inference, no model training (team decision, issue #5): MTCNN finds
and crops the face, facenet-pytorch turns the crop into an embedding vector, and
a new face is matched to an enrolled user by cosine similarity over the vectors
stored in `face_index.json`. `train_model` builds that vector index; it does not
train a network.

The heavy models load lazily through a `backend`, so this module imports with no
ML libraries installed and the tests inject a fake backend.
"""

from dataclasses import dataclass
from typing import Protocol

from smart_bookstore.storage import JsonStore

# Cosine similarity above which two faces are treated as the same person.
# Tune on real data; 0.6 is a reasonable start for facenet (vggface2).
FACE_MATCH_THRESHOLD = 0.6


@dataclass(frozen=True)
class FaceMatch:
    """A detailed match result for the auth log.

    `user_id` is the matched user, or None when nothing clears the threshold.
    `best_score` and `runner_up_score` are the top two cosine similarities, so
    the auth log keeps the margin even on a rejection.
    """

    user_id: int | None
    best_score: float
    runner_up_score: float


class FaceBackend(Protocol):
    """Finds a face in an image and turns a face crop into an embedding."""

    def detect(self, image: bytes) -> bytes | None: ...

    def embed(self, face: bytes) -> list[float]: ...


class FaceRecognizer:
    """Detect, enroll (index), and identify faces by embedding similarity."""

    def __init__(self, store: JsonStore, backend: FaceBackend | None = None) -> None:
        self._store = store
        self._backend = backend

    def detect_face(self, image: bytes) -> bytes | None:
        """Find and crop the face in a frame. Returns None if no face is found."""
        return self._resolve_backend().detect(image)

    def identify_face(self, face: bytes) -> int | None:
        """Match a face crop to an enrolled user, or None if none is close enough."""
        return self._match(face).user_id

    def _match(self, face: bytes) -> FaceMatch:
        """Identify a face and keep the scores and runner-up for the auth log.

        `identify_face` is a thin wrapper over this; `login` uses the full
        result so each decision record carries the scores and the margin.
        """
        index = self._store.read("face_index", default=[])
        if not index:
            return FaceMatch(user_id=None, best_score=0.0, runner_up_score=0.0)
        vector = self._resolve_backend().embed(face)
        best_user: int | None = None
        best_score = 0.0
        runner_up_score = 0.0
        for entry in index:
            score = _cosine(vector, entry["vector"])
            if score > best_score:
                runner_up_score = best_score
                best_score = score
                best_user = entry["user_id"]
            elif score > runner_up_score:
                runner_up_score = score
        user_id = best_user if best_score >= FACE_MATCH_THRESHOLD else None
        return FaceMatch(user_id=user_id, best_score=best_score, runner_up_score=runner_up_score)

    def train_model(self, samples: list[tuple[int, bytes]]) -> bool:
        """Build the embedding index for the given users (no network training).

        Detects and embeds each sample image. Re-enrolling a user replaces that
        user's old vectors. Returns False if no sample produced a usable face.
        """
        if not samples:
            return False
        backend = self._resolve_backend()
        user_ids = {user_id for user_id, _ in samples}
        index = self._store.read("face_index", default=[])
        index = [entry for entry in index if entry["user_id"] not in user_ids]

        added = 0
        for user_id, image in samples:
            face = backend.detect(image)
            if face is None:
                continue
            index.append({"user_id": user_id, "vector": backend.embed(face)})
            added += 1
        if added == 0:
            return False
        self._store.write("face_index", index)
        return True

    def _resolve_backend(self) -> FaceBackend:
        if self._backend is None:
            self._backend = self._default_backend()
        return self._backend

    def _default_backend(self) -> FaceBackend:
        """The real MTCNN + facenet backend. Imported lazily (needs the ML extra)."""
        from smart_bookstore.auth.face_backend import MtcnnFacenetBackend

        return MtcnnFacenetBackend()


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
