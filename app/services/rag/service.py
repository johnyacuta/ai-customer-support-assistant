from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeAlias

from app.services.ai.base import AIProvider

if TYPE_CHECKING:
    from app.services.rag.vector_store import VectorStore

MetadataValue: TypeAlias = str | int | float | bool


@dataclass(frozen=True)
class DocumentChunk:
    id: str
    content: str
    metadata: dict[str, MetadataValue]


@dataclass(frozen=True)
class RetrievedChunk:
    id: str
    content: str
    metadata: dict[str, MetadataValue]
    distance: float


class RAGService:
    def __init__(self, provider: AIProvider, vector_store: "VectorStore") -> None:
        self._provider = provider
        self._vector_store = vector_store

    def add_chunks(self, chunks: list[DocumentChunk]) -> None:
        embeddings = self._provider.generate_embeddings([chunk.content for chunk in chunks])
        if len(embeddings) != len(chunks):
            raise ValueError("The provider must return one embedding per document chunk")
        self._vector_store.add_chunks(chunks, embeddings)

    def retrieve(self, query: str, limit: int = 5) -> list[RetrievedChunk]:
        if limit < 1:
            raise ValueError("The retrieval limit must be greater than zero")
        embeddings = self._provider.generate_embeddings([query])
        if len(embeddings) != 1:
            raise ValueError("The provider must return exactly one query embedding")
        return self._vector_store.search(embeddings[0], limit)
