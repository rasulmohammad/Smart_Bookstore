"""Shared test fakes for the auth suite.

The real face backend needs torch + model weights + a camera, so every auth test
runs against FakeFaceBackend instead (installed automatically by the autouse
fixture). It treats the whole image as the face and maps bytes to a one-hot
vector, so identical bytes match and different bytes do not.
"""

import hashlib

import pytest

from smart_bookstore.auth.faces import FaceRecognizer
from smart_bookstore.auth.voice import VoiceClassifier

_DIM = 1024


def _one_hot(data: bytes) -> list[float]:
    """Map bytes to a deterministic one-hot vector: equal bytes match, others do not."""
    index = int.from_bytes(hashlib.blake2s(data, digest_size=2).digest(), "big") % _DIM
    vector = [0.0] * _DIM
    vector[index] = 1.0
    return vector


class FakeFaceBackend:
    """Deterministic, ML-free stand-in for MtcnnFacenetBackend."""

    def detect(self, image: bytes) -> bytes | None:
        return image or None

    def embed(self, face: bytes) -> list[float]:
        return _one_hot(face)


class FakeVoiceBackend:
    """Deterministic, ML-free stand-in for ResemblyzerBackend."""

    def embed(self, audio: bytes) -> list[float]:
        return _one_hot(audio)


@pytest.fixture(autouse=True)
def fake_biometric_backends(monkeypatch):
    """Make FaceRecognizer and VoiceClassifier default to fakes (no ML, no network)."""
    monkeypatch.setattr(FaceRecognizer, "_default_backend", lambda self: FakeFaceBackend())
    monkeypatch.setattr(VoiceClassifier, "_default_backend", lambda self: FakeVoiceBackend())
