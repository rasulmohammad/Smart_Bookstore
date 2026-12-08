"""Shared test fakes for the auth suite.

The real face backend needs torch + model weights + a camera, so every auth test
runs against FakeFaceBackend instead (installed automatically by the autouse
fixture). It treats the whole image as the face and maps bytes to a one-hot
vector, so identical bytes match and different bytes do not.
"""

import hashlib

import pytest

from smart_bookstore.auth.faces import FaceRecognizer

_DIM = 1024


class FakeFaceBackend:
    """Deterministic, ML-free stand-in for MtcnnFacenetBackend."""

    def detect(self, image: bytes) -> bytes | None:
        return image or None

    def embed(self, face: bytes) -> list[float]:
        index = int.from_bytes(hashlib.blake2s(face, digest_size=2).digest(), "big") % _DIM
        vector = [0.0] * _DIM
        vector[index] = 1.0
        return vector


@pytest.fixture(autouse=True)
def fake_face_backend(monkeypatch):
    """Make every FaceRecognizer default to the fake backend (no ML, no network)."""
    monkeypatch.setattr(FaceRecognizer, "_default_backend", lambda self: FakeFaceBackend())
