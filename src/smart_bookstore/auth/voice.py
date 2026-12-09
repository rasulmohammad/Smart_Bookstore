"""Speaker recognition for enrollment and login (design 1.3, class VoiceClassifier).

Pretrained, text-independent inference, no model training (mirrors the face
decision in issue #5). A pretrained speaker encoder turns any spoken clip into an
embedding vector; a new clip is matched to an enrolled user by cosine similarity
over the vectors saved in `voice_index.json`. Text-independent means the user may
say anything; we match the voice, not the words. "train_model" builds that vector
index; it does not train a network.

The heavy model loads lazily through a `backend`, so this module imports with no
ML libraries installed and the tests inject a fake backend.
"""

from dataclasses import dataclass
from typing import Protocol

from smart_bookstore.storage import JsonStore

# Cosine similarity above which two clips are treated as the same speaker.
# Tune on real data; 0.75 is a reasonable start for a d-vector encoder.
VOICE_MATCH_THRESHOLD = 0.70


@dataclass(frozen=True)
class VoiceMatch:
    """A detailed match result for the auth log.

    `user_id` is the matched speaker, or None when nothing clears the
    threshold. `best_score` and `runner_up_score` are the top two cosine
    similarities, so the auth log keeps the margin even on a rejection.
    """

    user_id: int | None
    best_score: float
    runner_up_score: float


class VoiceBackend(Protocol):
    """Turns a spoken clip into a speaker embedding."""

    def embed(self, audio: bytes) -> list[float]: ...


class VoiceClassifier:
    """Enroll (index) and identify speakers by embedding similarity."""

    def __init__(self, store: JsonStore, backend: VoiceBackend | None = None) -> None:
        self._store = store
        self._backend = backend

    def extract_features(self, audio: bytes) -> list[float]:
        """Turn a clip into its speaker embedding vector."""
        return self._resolve_backend().embed(audio)

    def identify_speaker(self, audio: bytes) -> int | None:
        """Match a clip to an enrolled user, or None if none is close enough."""
        return self._match(audio).user_id

    def _match(self, audio: bytes) -> VoiceMatch:
        """Identify a speaker and keep the scores and runner-up for the auth log.

        `identify_speaker` is a thin wrapper over this; `login` uses the full
        result so each decision record carries the scores and the margin.
        """
        index = self._store.read("voice_index", default=[])
        if not index:
            return VoiceMatch(user_id=None, best_score=0.0, runner_up_score=0.0)
        vector = self.extract_features(audio)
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
        user_id = best_user if best_score >= VOICE_MATCH_THRESHOLD else None
        return VoiceMatch(user_id=user_id, best_score=best_score, runner_up_score=runner_up_score)

    def train_model(self, samples: list[tuple[int, bytes]]) -> bool:
        """Build the embedding index for the given users (no network training).

        Embeds each clip. Re-enrolling a user replaces that user's old vectors.
        Returns False if no sample produced a usable embedding.
        """
        if not samples:
            return False
        user_ids = {user_id for user_id, _ in samples}
        index = self._store.read("voice_index", default=[])
        index = [entry for entry in index if entry["user_id"] not in user_ids]

        added = 0
        for user_id, clip in samples:
            vector = self.extract_features(clip)
            index.append({"user_id": user_id, "vector": vector})
            added += 1
        if added == 0:
            return False
        self._store.write("voice_index", index)
        return True

    def _resolve_backend(self) -> VoiceBackend:
        if self._backend is None:
            self._backend = self._default_backend()
        return self._backend

    def _default_backend(self) -> VoiceBackend:
        """The real speaker-embedding backend. Imported lazily (needs the voice extra)."""
        from smart_bookstore.auth.voice_backend import ResemblyzerBackend

        return ResemblyzerBackend()


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
