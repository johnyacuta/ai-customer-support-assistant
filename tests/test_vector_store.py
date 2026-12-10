from typing import Any

import chromadb

from app.services.rag.service import DocumentChunk
from app.services.rag.vector_store import ChromaVectorStore


class FakeCollection:
    def __init__(self) -> None:
        self.upsert_call: dict[str, Any] | None = None
        self.query_call: dict[str, Any] | None = None

    def upsert(self, **kwargs: Any) -> None:
        self.upsert_call = kwargs

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.query_call = kwargs
        return {
            "ids": [["chunk-1"]],
            "documents": [["Chunk content"]],
            "metadatas": [[{"source": "faq.md"}]],
            "distances": [[0.25]],
        }


class FakeChromaClient:
    def __init__(self) -> None:
        self.collection = FakeCollection()
        self.collection_options: dict[str, Any] | None = None

    def get_or_create_collection(self, **kwargs: Any) -> FakeCollection:
        self.collection_options = kwargs
        return self.collection

    def heartbeat(self) -> int:
        return 1

    def close(self) -> None:
        return None


def test_chroma_uses_explicit_embeddings_and_no_default_function(monkeypatch, tmp_path) -> None:
    client = FakeChromaClient()

    def persistent_client(**kwargs: Any) -> FakeChromaClient:
        assert kwargs == {"path": str(tmp_path / "chroma")}
        return client

    monkeypatch.setattr(chromadb, "PersistentClient", persistent_client)
    store = ChromaVectorStore(str(tmp_path / "chroma"))
    chunk = DocumentChunk("chunk-1", "Chunk content", {"source": "faq.md"})

    store.add_chunks([chunk], [[0.1, 0.2]])
    results = store.search([0.3, 0.4], limit=2)
    store.check_health()

    assert client.collection_options == {
        "name": "knowledge_base",
        "embedding_function": None,
    }
    assert client.collection.upsert_call["embeddings"] == [[0.1, 0.2]]
    assert client.collection.query_call["query_embeddings"] == [[0.3, 0.4]]
    assert results[0].id == "chunk-1"
    assert results[0].metadata == {"source": "faq.md"}


def test_chroma_rejects_chunk_embedding_count_mismatch(monkeypatch, tmp_path) -> None:
    client = FakeChromaClient()

    def persistent_client(**kwargs: Any) -> FakeChromaClient:
        assert kwargs == {"path": str(tmp_path / "chroma")}
        return client

    monkeypatch.setattr(chromadb, "PersistentClient", persistent_client)
    store = ChromaVectorStore(str(tmp_path / "chroma"))

    try:
        store.add_chunks([DocumentChunk("chunk-1", "Text", {})], [])
    except ValueError as error:
        assert "one embedding" in str(error)
    else:
        raise AssertionError("Expected chunk/embedding mismatch to raise ValueError")


def test_persistent_chroma_stores_and_retrieves_explicit_embeddings(tmp_path) -> None:
    store = ChromaVectorStore(
        persist_directory=str(tmp_path / "chroma"),
        collection_name="integration_test",
    )
    chunk = DocumentChunk("chunk-1", "Support content", {"source": "faq.md"})

    try:
        store.add_chunks([chunk], [[0.1, 0.2]])
        results = store.search([0.1, 0.2], limit=1)
    finally:
        store.close()

    assert len(results) == 1
    assert results[0].content == "Support content"
    assert results[0].metadata == {"source": "faq.md"}
