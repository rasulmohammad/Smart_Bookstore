import pytest

from smart_bookstore.rag_inventory import OllamaUnavailable, VectorIndex
from smart_bookstore.rag_inventory.access_policy import ADMIN, CUSTOMER, PUBLIC, VIP
from smart_bookstore.rag_inventory.vector_index import (
    MAX_PASSAGE_CHARS,
    load_documents,
    split_passages,
)


def test_load_documents_sets_levels_from_folders_and_skips_other_files(documents, tmp_path):
    docs = load_documents(documents)

    assert [(d["source_path"], d["access_level"], d["title"]) for d in docs] == [
        ("public/guide.md", "public", "Store guide"),
        ("customer/money.md", "customer", "Money"),
        ("vip/perks.md", "vip", "VIP perks"),
        ("admin/admin.md", "admin", "Admin"),
    ]
    assert load_documents(tmp_path / "missing") == []


def test_split_passages_starts_a_passage_at_each_heading():
    text = "# Title\n\nIntro.\n\n## A\n\nFirst.\n\nMore A.\n\n## B\n\nSecond.\n\n## Empty"
    assert split_passages(text) == [
        "# Title\n\nIntro.",
        "## A\n\nFirst.\n\nMore A.",
        "## B\n\nSecond.",
    ]


def test_split_passages_keeps_paragraphs_whole_within_the_limit():
    long = "x" * (MAX_PASSAGE_CHARS - 10)
    huge = "y" * (MAX_PASSAGE_CHARS + 50)
    assert split_passages(f"## H\n\n{long}\n\nshort\n\n{huge}") == [
        f"## H\n\n{long}",
        "short",
        huge,
    ]


def test_build_index_reuses_embeddings_of_unchanged_documents(store, ollama, documents):
    index = VectorIndex(store, ollama)
    assert index.build_index(load_documents(documents)) == 5
    first = len(ollama.embedded)

    assert index.build_index(load_documents(documents)) == 5
    assert len(ollama.embedded) == first

    (documents / "vip" / "perks.md").write_text("# VIP perks\n\nNow 15% discount.", "utf-8")
    (documents / "admin" / "admin.md").unlink()
    assert index.build_index(load_documents(documents)) == 4
    assert len(ollama.embedded) == first + 1
    assert index.document_count() == 3


def test_failed_build_leaves_the_index_unchanged(store, ollama, documents):
    index = VectorIndex(store, ollama)
    index.build_index(load_documents(documents))
    before = store.read("documents"), store.read("vector_index")

    (documents / "public" / "new.md").write_text("# New\n\nText.", "utf-8")
    ollama.online = False
    with pytest.raises(OllamaUnavailable):
        index.build_index(load_documents(documents))
    assert (store.read("documents"), store.read("vector_index")) == before


def test_search_ranks_by_similarity_and_hides_higher_levels(store, ollama, documents):
    index = VectorIndex(store, ollama)
    index.build_index(load_documents(documents))

    best = index.search("vip discount", 1)[0]
    assert best["title"] == "VIP perks"
    assert best["score"] > 0.8

    titles = {p["title"] for p in index.search("vip discount", 10, max_level=CUSTOMER)}
    assert titles == {"Store guide", "Money"}
    assert {p["title"] for p in index.search("x", 10, max_level=PUBLIC)} == {"Store guide"}
    assert len(index.search("x", 10, max_level=ADMIN)) == 5
    assert index.search("x", 0) == []


def test_empty_index_does_not_call_ollama(store, ollama):
    assert VectorIndex(store, ollama).search("anything", 3) == []
    assert ollama.embedded == []


def test_match_keywords_works_offline(store, ollama, documents):
    index = VectorIndex(store, ollama)
    index.build_index(load_documents(documents))
    ollama.online = False

    best = index.match_keywords("What does an overdraft cost?", 1, max_level=VIP)[0]
    assert "overdraft costs a fine" in best["text"]
    assert best["score"] == 1.0
    assert index.match_keywords("overdraft", 3, max_level=PUBLIC) == []
    assert index.match_keywords("the and", 3) == []
