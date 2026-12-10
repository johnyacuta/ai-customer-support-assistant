from pathlib import Path
from typing import Protocol

import chromadb

from app.services.rag.service import DocumentChunk, RetrievedChunk


class VectorStore(Protocol):
    def check_health(self) -> None:
        ...

    def close(self) -> None:
        ...

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        ...

    def search(self, embedding: list[float], limit: int) -> list[RetrievedChunk]:
        ...


class ChromaVectorStore:
    def __init__(
        self,
        persist_directory: str,
        collection_name: str = "knowledge_base",
    ) -> None:
        self._client = chromadb.PersistentClient(path=str(Path(persist_directory)))
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=None,
        )

    def check_health(self) -> None:
        self._client.heartbeat()

    def close(self) -> None:
        self._client.close()

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Each document chunk must have exactly one embedding")
        self._collection.upsert(
            ids=[chunk.id for chunk in chunks],
            documents=[chunk.content for chunk in chunks],
            metadatas=[chunk.metadata for chunk in chunks],
            embeddings=embeddings,
        )

    def search(self, embedding: list[float], limit: int) -> list[RetrievedChunk]:
        result = self._collection.query(
            query_embeddings=[embedding],
            n_results=limit,
            include=["documents", "metadatas", "distances"],
        )
        ids = result["ids"][0]
        documents = result["documents"][0]
        metadatas = result["metadatas"][0]
        distances = result["distances"][0]
        return [
            RetrievedChunk(
                id=chunk_id,
                content=content,
                metadata=metadata,
                distance=distance,
            )
            for chunk_id, content, metadata, distance in zip(
                ids,
                documents,
                metadatas,
                distances,
                strict=True,
            )
        ]
