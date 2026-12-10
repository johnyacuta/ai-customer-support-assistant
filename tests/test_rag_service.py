from collections.abc import Sequence

from app.services.rag.service import DocumentChunk, RAGService, RetrievedChunk


class FakeProvider:
    def __init__(self) -> None:
        self.inputs: list[list[str]] = []

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        self.inputs.append(texts)
        return [[float(len(text))] for text in texts]

    def generate_response(self, prompt: str, context: str) -> str:
        return f"{prompt}{context}"


class FakeVectorStore:
    def __init__(self) -> None:
        self.added: tuple[list[DocumentChunk], list[list[float]]] | None = None
        self.search_call: tuple[list[float], int] | None = None

    def check_health(self) -> None:
        return None

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        self.added = (chunks, embeddings)

    def search(self, embedding: list[float], limit: int) -> list[RetrievedChunk]:
        self.search_call = (embedding, limit)
        return [
            RetrievedChunk(
                id="chunk-1",
                content="Retrieved content",
                metadata={"source": "faq.md"},
                distance=0.1,
            )
        ]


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
    results = service.retrieve("question", limit=3)

    assert vector_store.added == ([chunk], [[16.0]])
    assert vector_store.search_call == ([8.0], 3)
    assert results[0].content == "Retrieved content"
    assert provider.inputs == [["Document content"], ["question"]]


def test_rag_service_rejects_non_positive_retrieval_limit() -> None:
    service = RAGService(FakeProvider(), FakeVectorStore())

    try:
        service.retrieve("question", limit=0)
    except ValueError as error:
        assert str(error) == "The retrieval limit must be greater than zero"
    else:
        raise AssertionError("Expected invalid retrieval limit to raise ValueError")
