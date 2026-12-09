import pytest

from smart_bookstore.auth import FaceRecognizer
from smart_bookstore.storage import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def test_detect_passes_image_through(store):
    assert FaceRecognizer(store).detect_face(b"frame") == b"frame"
    assert FaceRecognizer(store).detect_face(b"") is None


def test_identify_without_index_returns_none(store):
    assert FaceRecognizer(store).identify_face(b"alice") is None


def test_train_model_empty_returns_false(store):
    assert FaceRecognizer(store).train_model([]) is False


def test_train_then_identify_matches_enrolled_user(store):
    fr = FaceRecognizer(store)
    assert fr.train_model([(1, b"alice"), (2, b"bob")]) is True
    assert fr.identify_face(b"alice") == 1
    assert fr.identify_face(b"bob") == 2


def test_identify_unknown_face_returns_none(store):
    fr = FaceRecognizer(store)
    fr.train_model([(1, b"alice")])
    assert fr.identify_face(b"stranger") is None


def test_reenroll_replaces_user_vectors(store):
    fr = FaceRecognizer(store)
    fr.train_model([(1, b"alice-old")])
    fr.train_model([(1, b"alice-new")])

    index = store.read("face_index")
    assert [entry["user_id"] for entry in index] == [1]  # no duplicate entry
    assert fr.identify_face(b"alice-new") == 1
    assert fr.identify_face(b"alice-old") is None
