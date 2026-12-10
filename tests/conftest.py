from collections.abc import Iterator, Sequence

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.core.config import Settings
from app.database.connection import create_database_engine
from app.database.models import Base
from app.main import create_app
from app.services.rag.service import DocumentChunk, RetrievedChunk


class FakeVectorStore:
    def __init__(self) -> None:
        self.healthy = True
        self.added_chunks: tuple[list[DocumentChunk], list[list[float]]] | None = None
        self.search_request: tuple[list[float], int] | None = None
        self.replaced_sources: list[str] = []
        self.results: list[RetrievedChunk] = []
        self.error: Exception | None = None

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

    def search(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        self.search_request = (embedding, top_k)
        if self.error is not None:
            raise self.error
        return self.results


class FakeAIProvider:
    def __init__(self) -> None:
        self.response = "Answer [1]"
        self.generation_calls: list[tuple[str, str]] = []
        self.generation_error: Exception | None = None

    def generate_response(self, prompt: str, context: str) -> str:
        self.generation_calls.append((prompt, context))
        if self.generation_error is not None:
            raise self.generation_error
        return self.response

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(index)] for index, _ in enumerate(texts)]


@pytest.fixture
def database_engine() -> Iterator[Engine]:
    engine = create_database_engine("sqlite:///:memory:")
    yield engine
    engine.dispose()


@pytest.fixture
def initialized_database_engine(database_engine: Engine) -> Engine:
    Base.metadata.create_all(bind=database_engine)
    return database_engine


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
