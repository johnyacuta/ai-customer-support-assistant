import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeAlias

from app.services.ai.base import AIProvider

logger = logging.getLogger(__name__)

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

    @property
    def text(self) -> str:
        return self.content

    @property
    def source(self) -> str | None:
        value = self.metadata.get("source")
        return value if isinstance(value, str) else None

    @property
    def chunk_index(self) -> int | None:
        value = self.metadata.get("chunk_index")
        return value if isinstance(value, int) else None


class RetrievalError(RuntimeError):
    pass


class RAGService:
    def __init__(
        self,
        provider: AIProvider,
        vector_store: "VectorStore",
        default_top_k: int = 5,
    ) -> None:
        if default_top_k < 1:
            raise ValueError("The default retrieval top_k must be greater than zero")
        self._provider = provider
        self._vector_store = vector_store
        self._default_top_k = default_top_k

    def add_chunks(self, chunks: list[DocumentChunk]) -> None:
        embeddings = self._provider.generate_embeddings([chunk.content for chunk in chunks])
        if len(embeddings) != len(chunks):
            raise ValueError("The provider must return one embedding per document chunk")
        self._vector_store.add_chunks(chunks, embeddings)

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        if not query.strip():
            raise ValueError("The retrieval query must not be empty")
        result_limit = self._default_top_k if top_k is None else top_k
        if result_limit < 1:
            raise ValueError("The retrieval top_k must be greater than zero")

        try:
            embeddings = self._provider.generate_embeddings([query.strip()])
        except Exception as error:
            logger.exception(
                "Could not generate an embedding for retrieval query",
                extra={"operation": "query_embedding"},
            )
            raise RetrievalError("Could not generate an embedding for the query") from error
        if len(embeddings) != 1:
            raise RetrievalError("The provider must return exactly one query embedding")
        try:
            return self._vector_store.search(embeddings[0], result_limit)
        except Exception as error:
            logger.exception(
                "Could not query the knowledge-base vector store",
                extra={"operation": "vector_search"},
            )
            raise RetrievalError("Could not query the knowledge-base vector store") from error
