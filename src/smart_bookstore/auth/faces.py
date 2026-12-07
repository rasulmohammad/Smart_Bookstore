"""Face recognition for enrollment and login (design 1.3, class FaceRecognizer).

The real model is YOLOv8. It is not wired yet: `train_model` is a stub that
accepts the samples so the enrollment pipeline runs end to end, and
`detect_face` / `identify_face` are placeholders for the login slice.
"""


class FaceRecognizer:
    """Detect and identify faces. Model training is stubbed for now."""

    def detect_face(self, image: bytes) -> bytes | None:
        """Find the face in a webcam frame. Placeholder until the login slice."""
        raise NotImplementedError("FaceRecognizer.detect_face lands with the login slice")

    def identify_face(self, face: bytes) -> int | None:
        """Match a face to an enrolled user. Placeholder until the login slice."""
        raise NotImplementedError("FaceRecognizer.identify_face lands with the login slice")

    def train_model(self, samples: list[tuple[int, bytes]]) -> bool:
        """Train the face model on (user_id, image) pairs.

        Stub: real YOLOv8 training is not wired yet. Returns True when there is
        at least one sample so enrollment can complete; False otherwise.
        """
        return bool(samples)
