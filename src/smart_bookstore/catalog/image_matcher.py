"""Compare catalog covers and figures using a local image encoder."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from io import BytesIO
from math import hypot, isfinite
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING

from smart_bookstore.storage import JsonStore

if TYPE_CHECKING:
    from PIL.Image import Image as PillowImage

    from smart_bookstore.catalog.search_service import Book

MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_IMAGE_PIXELS = 25_000_000
Vector = tuple[float, ...]


class ImageSearchError(ValueError):
    """An image search cannot complete."""


class _UnreadableImage(ImageSearchError):
    """An individual image cannot be decoded or encoded."""


def _normalized(vector: Sequence[float]) -> Vector:
    magnitude = hypot(*vector)
    if magnitude == 0 or not isfinite(magnitude):
        raise _UnreadableImage("This image could not be compared.")
    return tuple(value / magnitude for value in vector)


class ImageMatcher:
    """Rank each book by its most similar catalog image."""

    def __init__(
        self,
        store: JsonStore,
        *,
        encode_image: Callable[[bytes], Sequence[float]] | None = None,
    ) -> None:
        self._store = store
        self._data_dir = store.data_dir.resolve()
        self._encode_image = self._encode_locally if encode_image is None else encode_image
        self._model_encoder: Callable[[PillowImage], Sequence[float]] | None = None
        self._cache: dict[Path, tuple[int, int, Vector | None]] = {}
        self._lock = RLock()

    def embed_image(self, image: bytes) -> Vector:
        """Embed an uploaded image and normalize the result for cosine similarity."""
        if not image:
            raise _UnreadableImage("Choose a readable image.")
        if len(image) > MAX_IMAGE_BYTES:
            raise _UnreadableImage("Choose an image of 10 MiB or less.")
        with self._lock:
            return _normalized(self._encode_image(image))

    def find_similar(self, vector: Sequence[float], k: int, *, books: Sequence[Book]) -> list[int]:
        """Return up to k book IDs, ordered by their best image match."""
        if k <= 0 or not books:
            return []

        query = _normalized(vector)
        scores = {}
        for book_id, paths in self._image_paths(books).items():
            for path in paths:
                embedding = self._catalog_embedding(path)
                if embedding is None or len(embedding) != len(query):
                    continue
                score = sum(left * right for left, right in zip(query, embedding, strict=True))
                scores[book_id] = max(scores.get(book_id, -1.0), score)

        return sorted(scores, key=lambda book_id: (-scores[book_id], book_id))[:k]

    def _image_paths(self, books: Sequence[Book]) -> dict[int, set[str]]:
        covers = {book["book_id"]: book.get("cover_path") for book in books}
        paths = {book_id: {cover} if cover else set() for book_id, cover in covers.items()}
        index_error = "Check data/image_index.json. It must contain a list of image records."
        try:
            records = self._store.read("image_index", default=[])
        except (OSError, ValueError) as error:
            raise ImageSearchError(index_error) from error
        if not isinstance(records, list):
            raise ImageSearchError(index_error)
        for record in records:
            if not isinstance(record, dict):
                continue
            book_id = record.get("book_id")
            image_path = record.get("image_path")
            kind = record.get("kind")
            if type(book_id) is not int or book_id not in paths or not isinstance(image_path, str):
                continue
            if kind == "figure" or (kind == "cover" and not covers[book_id]):
                paths[book_id].add(image_path)
        return paths

    def _catalog_embedding(self, image_path: str) -> Vector | None:
        local_path = Path(image_path)
        if local_path.is_absolute():
            return None

        try:
            path = (self._data_dir / local_path).resolve(strict=True)
            if not path.is_relative_to(self._data_dir) or not path.is_file():
                return None
            stat = path.stat()
        except (OSError, RuntimeError, ValueError):
            return None

        if stat.st_size > MAX_IMAGE_BYTES:
            return None
        version = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            cached = self._cache.get(path)
            if cached is not None and cached[:2] == version:
                return cached[2]
            try:
                with path.open("rb") as source:
                    embedding = self.embed_image(source.read(MAX_IMAGE_BYTES + 1))
            except (OSError, _UnreadableImage):
                embedding = None
            self._cache[path] = (*version, embedding)
            return embedding

    def _encode_locally(self, image: bytes) -> Sequence[float]:
        try:
            from PIL import Image, ImageOps
        except ImportError as error:
            raise ImageSearchError(
                "Install image search support with `uv sync --extra image`."
            ) from error

        try:
            with Image.open(BytesIO(image)) as source:
                if source.width * source.height > _MAX_IMAGE_PIXELS:
                    raise _UnreadableImage("Choose an image that is 25 megapixels or smaller.")
                rgb = ImageOps.exif_transpose(source).convert("RGB")
        except _UnreadableImage:
            raise
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise _UnreadableImage("Choose a readable image.") from error

        with rgb:
            if self._model_encoder is None:
                self._model_encoder = self._load_model()
            return self._model_encoder(rgb)

    def _load_model(self) -> Callable[[PillowImage], Sequence[float]]:
        checkpoint = self._data_dir / "models" / "open_clip_model.safetensors"
        if not checkpoint.is_file():
            raise ImageSearchError(
                "Image search needs the local checkpoint at "
                "data/models/open_clip_model.safetensors."
            )
        try:
            import open_clip
            import torch
        except ImportError as error:
            raise ImageSearchError(
                "Install image search support with `uv sync --extra image`."
            ) from error

        try:
            model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained=str(checkpoint), device="cpu", pretrained_text=False
            )
            model.eval()
        except Exception as error:
            raise ImageSearchError("The local OpenCLIP checkpoint could not be loaded.") from error

        def encode(image: PillowImage) -> Sequence[float]:
            with torch.inference_mode():
                return model.encode_image(preprocess(image).unsqueeze(0))[0].tolist()

        return encode
