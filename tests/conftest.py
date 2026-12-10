from collections.abc import Iterator, Sequence

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.core.config import Settings
from app.database.connection import create_database_engine
from app.main import create_app
from app.services.rag.service import DocumentChunk, RetrievedChunk


class FakeVectorStore:
    def __init__(self) -> None:
        self.healthy = True
        self.added_chunks: tuple[list[DocumentChunk], list[list[float]]] | None = None
        self.search_request: tuple[list[float], int] | None = None
        self.replaced_sources: list[str] = []

    def check_health(self) -> None:
        if not self.healthy:
            raise RuntimeError("Chroma is unavailable")

    def close(self) -> None:
        return None

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        self.added_chunks = (chunks, embeddings)

    def replace_source_chunks(
        self,
        source: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        self.replaced_sources.append(source)
        self.add_chunks(chunks, embeddings)

    def search(self, embedding: list[float], limit: int) -> list[RetrievedChunk]:
        self.search_request = (embedding, limit)
        return []


class FakeAIProvider:
    def generate_response(self, prompt: str, context: str) -> str:
        return f"{prompt}{context}"

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(index)] for index, _ in enumerate(texts)]


@pytest.fixture
def database_engine() -> Iterator[Engine]:
    engine = create_database_engine("sqlite:///:memory:")
    yield engine
    engine.dispose()


@pytest.fixture
def fake_vector_store() -> FakeVectorStore:
    return FakeVectorStore()


@pytest.fixture
def fake_ai_provider() -> FakeAIProvider:
    return FakeAIProvider()


@pytest.fixture
def test_client(
    database_engine: Engine,
    fake_vector_store: FakeVectorStore,
    fake_ai_provider: FakeAIProvider,
) -> Iterator[TestClient]:
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )
    with TestClient(app) as client:
        yield client
