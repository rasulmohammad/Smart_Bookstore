"""Local document search for the chat assistant (design 1.7, UC-12).

Documents live as Markdown or text files in the documents folder, one subfolder per access
level (`public`, `customer`, `vip`, `admin`). `build_index` splits them into passages and
stores an Ollama embedding for each one in `vector_index.json`, with the document list in
`documents.json` (design section 3). Unchanged documents keep their stored embeddings, so
rebuilding is cheap.
"""

import hashlib
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TypedDict

from smart_bookstore.rag_inventory.access_policy import ADMIN, LEVEL_NAMES
from smart_bookstore.storage import JsonStore

MAX_PASSAGE_CHARS = 800
_DOCUMENT_SUFFIXES = (".md", ".txt")
# nomic-embed-text is trained with these task prefixes; other models ignore them.
_DOCUMENT_PREFIX = "search_document: "
_QUERY_PREFIX = "search_query: "
_STOPWORDS = frozenset(
    [
        "the",
        "and",
        "for",
        "are",
        "you",
        "your",
        "can",
        "how",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "does",
        "with",
        "this",
        "that",
        "from",
        "have",
        "has",
        "was",
        "were",
        "will",
        "would",
        "about",
        "into",
        "than",
        "then",
        "them",
        "they",
        "their",
        "there",
        "not",
        "any",
        "all",
    ]
)


class Embedder(Protocol):
    """The OllamaClient members this class uses."""

    embed_model: str

    def embed(self, text: str) -> list[float]: ...


class Document(TypedDict):
    """One source document, before it is split into passages."""

    title: str
    source_path: str
    access_level: str  # one of LEVEL_NAMES
    text: str


class Passage(TypedDict):
    """A search result."""

    doc_id: int
    title: str
    text: str
    score: float


class VectorIndex:
    """Store passage embeddings and find the passages closest to a question."""

    def __init__(self, store: JsonStore, embedder: Embedder) -> None:
        self._store = store
        self._embedder = embedder

    def build_index(self, docs: list[Document]) -> int:
        """Replace the index with `docs` and return the number of passages.

        Documents whose text, title, level and embedding model are unchanged reuse their
        stored embeddings. Raises OllamaUnavailable if a new embedding cannot be made; the
        stored index is then left as it was.
        """
        old_docs = {d["digest"]: d for d in self._store.read("documents", default=[])}
        old_chunks: dict[int, list[dict]] = {}
        for chunk in self._store.read("vector_index", default=[]):
            old_chunks.setdefault(chunk["doc_id"], []).append(chunk)

        documents, chunks = [], []
        for doc_id, doc in enumerate(docs, start=1):
            digest = self._digest(doc)
            old = old_docs.get(digest)
            if old is not None:
                pieces = [(c["text"], c["embedding"]) for c in old_chunks.get(old["doc_id"], [])]
                updated_at = old["updated_at"]
            else:
                pieces = [
                    (text, self._embedder.embed(f"{_DOCUMENT_PREFIX}{doc['title']}\n{text}"))
                    for text in split_passages(doc["text"])
                ]
                updated_at = datetime.now(UTC).isoformat()
            documents.append(
                {
                    "doc_id": doc_id,
                    "title": doc["title"],
                    "source_path": doc["source_path"],
                    "access_level": doc["access_level"],
                    "updated_at": updated_at,
                    "digest": digest,
                }
            )
            for text, embedding in pieces:
                chunks.append(
                    {
                        "chunk_id": len(chunks) + 1,
                        "doc_id": doc_id,
                        "text": text,
                        "embedding": embedding,
                    }
                )

        # Passages first: if the document list then fails to save, its old digests no longer
        # match, so the next build embeds again instead of trusting missing passages.
        self._store.write("vector_index", chunks)
        self._store.write("documents", documents)
        return len(chunks)

    def search(self, query: str, k: int, *, max_level: int = ADMIN) -> list[Passage]:
        """Return up to `k` passages closest to `query`, best first.

        Only passages from documents at `max_level` or below are considered, so a passage the
        user may not see is never returned. Raises OllamaUnavailable if the query cannot be
        embedded.
        """
        candidates = self._allowed_chunks(max_level)
        if not candidates or k <= 0:
            return []
        query_vector = self._embedder.embed(_QUERY_PREFIX + query)
        scored = [
            _passage(chunk, title, _cosine(query_vector, chunk["embedding"]))
            for chunk, title in candidates
        ]
        return sorted(scored, key=lambda p: -p["score"])[:k]

    def match_keywords(self, query: str, k: int, *, max_level: int = ADMIN) -> list[Passage]:
        """Offline search: rank passages by the share of the query's words they contain.

        Used only when Ollama is not running. Passages with no matching word are left out.
        """
        words = _keywords(query)
        if not words or k <= 0:
            return []
        scored = []
        for chunk, title in self._allowed_chunks(max_level):
            found = len(words & _keywords(f"{title} {chunk['text']}"))
            if found:
                scored.append(_passage(chunk, title, found / len(words)))
        return sorted(scored, key=lambda p: -p["score"])[:k]

    def document_count(self) -> int:
        """Return the number of indexed documents."""
        return len(self._store.read("documents", default=[]))

    def _allowed_chunks(self, max_level: int) -> list[tuple[dict, str]]:
        allowed = {
            d["doc_id"]: d["title"]
            for d in self._store.read("documents", default=[])
            if _level(d["access_level"]) <= max_level
        }
        return [
            (chunk, allowed[chunk["doc_id"]])
            for chunk in self._store.read("vector_index", default=[])
            if chunk["doc_id"] in allowed
        ]

    def _digest(self, doc: Document) -> str:
        parts = (self._embedder.embed_model, doc["title"], doc["access_level"], doc["text"])
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def load_documents(folder: str | Path) -> list[Document]:
    """Read every .md and .txt file in the access level subfolders of `folder`.

    The first subfolder sets the access level (`documents/vip/perks.md` is VIP). Files
    anywhere else, such as a README directly in `folder`, are not indexed, so a misplaced
    file is never shown to the wrong users. A missing folder gives an empty list.
    """
    root = Path(folder)
    docs: list[Document] = []
    for level in LEVEL_NAMES:
        for path in sorted((root / level).rglob("*")):
            if path.suffix.lower() not in _DOCUMENT_SUFFIXES or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            heading = re.match(r"#\s+(.+)", text)
            docs.append(
                {
                    "title": heading.group(1).strip() if heading else path.stem,
                    "source_path": path.relative_to(root).as_posix(),
                    "access_level": level,
                    "text": text,
                }
            )
    return docs


def split_passages(text: str) -> list[str]:
    """Split text into passages of whole paragraphs, each up to MAX_PASSAGE_CHARS.

    Each heading starts a new passage and stays with the paragraphs after it, so a passage
    covers one topic. A single paragraph longer than the limit becomes its own passage
    rather than being cut mid-sentence.
    """
    passages: list[str] = []
    current = ""
    for paragraph in (p.strip() for p in re.split(r"\n\s*\n", text)):
        if not paragraph:
            continue
        too_long = len(current) + 2 + len(paragraph) > MAX_PASSAGE_CHARS
        if current and not _is_heading_only(current) and (paragraph[0] == "#" or too_long):
            passages.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current and not _is_heading_only(current):
        passages.append(current)
    return passages


def _is_heading_only(text: str) -> bool:
    return bool(text) and all(line.startswith("#") for line in text.splitlines())


def _level(name: str) -> int:
    return LEVEL_NAMES.index(name) if name in LEVEL_NAMES else ADMIN


def _passage(chunk: dict, title: str, score: float) -> Passage:
    return {"doc_id": chunk["doc_id"], "title": title, "text": chunk["text"], "score": score}


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return {w.rstrip("s") or w for w in words if len(w) >= 3 and w not in _STOPWORDS}
