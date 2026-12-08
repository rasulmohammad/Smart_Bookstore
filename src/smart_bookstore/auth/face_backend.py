"""Real face backend: MTCNN (detect) + facenet-pytorch (embed).

Isolated here so `faces.py` imports without the ML stack. Needs the optional
`face` extra (`uv sync --extra face`); all heavy imports are lazy.

NOTE: this path needs a camera and downloaded model weights, so it is exercised
by hand, not by the unit tests (those inject a fake backend). See the local test
steps in the PR / README.
"""

from functools import cached_property

import cv2
import numpy as np

# facenet's InceptionResnetV1 expects a 160x160 aligned face.
_FACE_SIZE = 160


class MtcnnFacenetBackend:
    """Detect a face with MTCNN and embed it with a pretrained facenet model."""

    @cached_property
    def _models(self):
        import torch
        from facenet_pytorch import MTCNN, InceptionResnetV1

        device = "cuda" if torch.cuda.is_available() else "cpu"
        mtcnn = MTCNN(keep_all=False, device=device)
        resnet = InceptionResnetV1(pretrained="vggface2").eval().to(device)
        return torch, mtcnn, resnet, device

    def detect(self, image: bytes) -> bytes | None:
        """Find the largest face and return it cropped, re-encoded as PNG bytes."""
        _torch, mtcnn, _resnet, _device = self._models
        frame = _decode_rgb(image)
        if frame is None:
            return None
        boxes, _probs = mtcnn.detect(frame)
        if boxes is None or len(boxes) == 0:
            return None
        x1, y1, x2, y2 = (int(v) for v in boxes[0])
        x1, y1 = max(x1, 0), max(y1, 0)
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return None
        ok, buffer = cv2.imencode(".png", cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
        return buffer.tobytes() if ok else None

    def embed(self, face: bytes) -> list[float]:
        """Turn a face crop into a 512-d facenet embedding vector."""
        torch, _mtcnn, resnet, device = self._models
        frame = _decode_rgb(face)
        if frame is None:
            raise ValueError("could not decode face image")
        resized = cv2.resize(frame, (_FACE_SIZE, _FACE_SIZE))
        # facenet fixed image standardization: (pixel - 127.5) / 128.
        tensor = torch.from_numpy(resized).float()
        tensor = (tensor - 127.5) / 128.0
        tensor = tensor.permute(2, 0, 1).unsqueeze(0).to(device)
        with torch.no_grad():
            vector = resnet(tensor)[0].cpu().numpy()
        return vector.tolist()


def _decode_rgb(image: bytes):
    array = np.frombuffer(image, dtype=np.uint8)
    frame = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if frame is None:
        return None
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
