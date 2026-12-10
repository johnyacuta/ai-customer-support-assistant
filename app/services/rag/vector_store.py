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

    def replace_source_chunks(
        self,
        source: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        ...

    def search(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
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

    def replace_source_chunks(
        self,
        source: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Each document chunk must have exactly one embedding")
        if any(chunk.metadata.get("source") != source for chunk in chunks):
            raise ValueError("All replacement chunks must belong to the specified source")

        if chunks:
            self.add_chunks(chunks, embeddings)

        existing_ids = self._collection.get(
            where={"source": source},
            include=["metadatas"],
        )["ids"]
        current_ids = {chunk.id for chunk in chunks}
        stale_ids = sorted(set(existing_ids) - current_ids)
        if stale_ids:
            self._collection.delete(ids=stale_ids)

    def search(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        if top_k < 1:
            raise ValueError("The retrieval top_k must be greater than zero")
        result = self._collection.query(
            query_embeddings=[embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
        result_ids = result.get("ids") or [[]]
        if not result_ids or not result_ids[0]:
            return []
        ids = result_ids[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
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
