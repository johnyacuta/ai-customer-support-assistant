from collections.abc import Sequence

import pytest

from app.services.rag.service import (
    DocumentChunk,
    RAGService,
    RetrievedChunk,
    RetrievalError,
)


class FakeProvider:
    def __init__(self) -> None:
        self.inputs: list[list[str]] = []
        self.error: Exception | None = None

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        batch = list(texts)
        self.inputs.append(batch)
        if self.error is not None:
            raise self.error
        return [[float(len(text))] for text in batch]

    def generate_response(self, prompt: str, context: str) -> str:
        return f"{prompt}{context}"


class FakeVectorStore:
    def __init__(self) -> None:
        self.added: tuple[list[DocumentChunk], list[list[float]]] | None = None
        self.search_call: tuple[list[float], int] | None = None
        self.results = [
            RetrievedChunk(
                id="chunk-1",
                content="Retrieved content",
                metadata={"source": "faq.md", "chunk_index": 2},
                distance=0.24,
            )
        ]
        self.error: Exception | None = None

    def check_health(self) -> None:
        return None

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        self.added = (chunks, embeddings)

    def search(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        self.search_call = (embedding, top_k)
        if self.error is not None:
            raise self.error
        return self.results


def test_rag_service_embeds_chunks_and_retrieval_query() -> None:
    provider = FakeProvider()
    vector_store = FakeVectorStore()
    service = RAGService(provider, vector_store)
    chunk = DocumentChunk(
        id="chunk-1",
        content="Document content",
        metadata={"source": "faq.md"},
    )

    service.add_chunks([chunk])
    results = service.retrieve("  question  ", top_k=3)

    assert vector_store.added == ([chunk], [[16.0]])
    assert vector_store.search_call == ([8.0], 3)
    assert results[0].content == "Retrieved content"
    assert results[0].text == "Retrieved content"
    assert results[0].source == "faq.md"
    assert results[0].chunk_index == 2
    assert results[0].distance == 0.24
    assert provider.inputs == [["Document content"], ["question"]]


def test_rag_service_uses_default_top_k_and_supports_per_call_override() -> None:
    provider = FakeProvider()
    vector_store = FakeVectorStore()
    service = RAGService(provider, vector_store, default_top_k=4)

    service.retrieve("question")
    assert vector_store.search_call == ([8.0], 4)

    service.retrieve("question", top_k=2)
    assert vector_store.search_call == ([8.0], 2)


@pytest.mark.parametrize("query", ["", " ", "\n\t"])
def test_rag_service_rejects_empty_query_without_calling_dependencies(query: str) -> None:
    provider = FakeProvider()
    vector_store = FakeVectorStore()
    service = RAGService(provider, vector_store)

    with pytest.raises(ValueError, match="query must not be empty"):
        service.retrieve(query)

    assert provider.inputs == []
    assert vector_store.search_call is None


@pytest.mark.parametrize("top_k", [0, -1])
def test_rag_service_rejects_non_positive_top_k(top_k: int) -> None:
    service = RAGService(FakeProvider(), FakeVectorStore())

    with pytest.raises(ValueError, match="top_k must be greater than zero"):
        service.retrieve("question", top_k=top_k)


def test_rag_service_wraps_embedding_failure_and_does_not_query_store() -> None:
    provider = FakeProvider()
    provider.error = ConnectionError("Ollama unavailable")
    vector_store = FakeVectorStore()
    service = RAGService(provider, vector_store)

    with pytest.raises(RetrievalError, match="Could not generate") as error:
        service.retrieve("question")

    assert isinstance(error.value.__cause__, ConnectionError)
    assert vector_store.search_call is None


def test_rag_service_wraps_vector_store_failure() -> None:
    vector_store = FakeVectorStore()
    vector_store.error = RuntimeError("Chroma unavailable")
    service = RAGService(FakeProvider(), vector_store)

    with pytest.raises(RetrievalError, match="Could not query") as error:
        service.retrieve("question")

    assert isinstance(error.value.__cause__, RuntimeError)


def test_rag_service_returns_empty_results_for_empty_collection() -> None:
    vector_store = FakeVectorStore()
    vector_store.results = []
    service = RAGService(FakeProvider(), vector_store)

    assert service.retrieve("question") == []
