"""Tests for the voice re-enroll helper's add mode (no mic, fake encoder)."""

import pytest

from smart_bookstore.auth.record_voice import add_voice_clips
from smart_bookstore.auth.voice import VoiceClassifier
from smart_bookstore.storage import JsonStore


class FakeBackend:
    def embed(self, audio: bytes) -> list[float]:
        return [float(len(audio)), 1.0]


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def test_add_voice_clips_keeps_existing_vectors(store):
    classifier = VoiceClassifier(store, backend=FakeBackend())
    classifier.train_model([(1, b"old-a"), (1, b"old-b"), (2, b"other")])

    added = add_voice_clips(store, 1, [b"new-clip-1", b"new-clip-22"], classifier)

    assert added == 2
    index = store.read("voice_index")
    assert [e["user_id"] for e in index].count(1) == 4  # 2 old + 2 new
    assert [e["user_id"] for e in index].count(2) == 1  # other user untouched


def test_add_voice_clips_with_no_clips_changes_nothing(store):
    classifier = VoiceClassifier(store, backend=FakeBackend())
    classifier.train_model([(1, b"old")])

    assert add_voice_clips(store, 1, [], classifier) == 0
    assert len(store.read("voice_index")) == 1
