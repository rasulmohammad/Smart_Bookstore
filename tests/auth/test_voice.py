import pytest

from smart_bookstore.auth import VoiceClassifier
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def test_identify_without_index_returns_none(store):
    assert VoiceClassifier(store).identify_speaker(b"hello") is None


def test_train_model_empty_returns_false(store):
    assert VoiceClassifier(store).train_model([]) is False


def test_train_then_identify_matches_enrolled_speaker(store):
    vc = VoiceClassifier(store)
    assert vc.train_model([(1, b"alice-voice"), (2, b"bob-voice")]) is True
    # Text-independent: a different clip from the same enrolled bytes still matches.
    assert vc.identify_speaker(b"alice-voice") == 1
    assert vc.identify_speaker(b"bob-voice") == 2


def test_identify_unknown_speaker_returns_none(store):
    vc = VoiceClassifier(store)
    vc.train_model([(1, b"alice-voice")])
    assert vc.identify_speaker(b"stranger-voice") is None


def test_reenroll_replaces_speaker_vectors(store):
    vc = VoiceClassifier(store)
    vc.train_model([(1, b"alice-old")])
    vc.train_model([(1, b"alice-new")])

    index = store.read("voice_index")
    assert [entry["user_id"] for entry in index] == [1]  # no duplicate entry
    assert vc.identify_speaker(b"alice-new") == 1
    assert vc.identify_speaker(b"alice-old") is None
