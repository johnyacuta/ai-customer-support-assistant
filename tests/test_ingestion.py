from collections.abc import Sequence
from pathlib import Path

import pytest

from app.services.rag.ingestion import (
    IngestionService,
    load_documents,
    split_text,
)
from app.services.rag.service import DocumentChunk, RetrievedChunk


class FakeProvider:
    def __init__(self) -> None:
        self.embedding_batches: list[list[str]] = []

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        batch = list(texts)
        self.embedding_batches.append(batch)
        if any("provider-failure" in text for text in batch):
            raise RuntimeError("Embedding provider unavailable")
        return [[float(len(text)), 1.0] for text in batch]

    def generate_response(self, prompt: str, context: str) -> str:
        return f"{prompt}{context}"


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.records: dict[str, tuple[DocumentChunk, list[float]]] = {}
        self.search_requests: list[tuple[list[float], int]] = []

    def check_health(self) -> None:
        return None

    def close(self) -> None:
        return None

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            self.records[chunk.id] = (chunk, embedding)

    def replace_source_chunks(
        self,
        source: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        self.records = {
            chunk_id: record
            for chunk_id, record in self.records.items()
            if record[0].metadata["source"] != source
        }
        self.add_chunks(chunks, embeddings)

    def search(self, embedding: list[float], limit: int) -> list[RetrievedChunk]:
        self.search_requests.append((embedding, limit))
        return []


def test_load_documents_supports_markdown_text_and_skips_empty_or_unsupported(
    tmp_path: Path,
) -> None:
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "answer.md").write_text("Markdown answer", encoding="utf-8")
    (tmp_path / "notes.TXT").write_text("Plain text", encoding="utf-8")
    (tmp_path / "empty.md").write_text(" \n\t", encoding="utf-8")
    (tmp_path / "ignored.csv").write_text("not loaded", encoding="utf-8")

    result = load_documents(tmp_path)

    assert result.documents_discovered == 3
    assert result.documents_skipped == 1
    assert [(document.source, document.filename) for document in result.documents] == [
        ("nested/answer.md", "answer.md"),
        ("notes.TXT", "notes.TXT"),
    ]
    assert [document.source for document in result.empty_documents] == ["empty.md"]


def test_load_documents_reports_invalid_utf8_and_continues(tmp_path: Path) -> None:
    (tmp_path / "valid.txt").write_text("Valid", encoding="utf-8")
    (tmp_path / "invalid.txt").write_bytes(b"\xff")

    result = load_documents(tmp_path)

    assert result.documents_discovered == 2
    assert [document.source for document in result.documents] == ["valid.txt"]
    assert result.documents_skipped == 1
    assert result.errors[0].source == "invalid.txt"
    assert result.errors[0].message.startswith("UnicodeDecodeError:")


def test_load_documents_reports_read_errors_and_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "readable.md").write_text("Readable", encoding="utf-8")
    (tmp_path / "unreadable.md").write_text("Unreadable", encoding="utf-8")
    original_read_text = Path.read_text

    def read_text(path: Path, *args, **kwargs) -> str:
        if path.name == "unreadable.md":
            raise PermissionError("access denied")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    result = load_documents(tmp_path)

    assert [document.source for document in result.documents] == ["readable.md"]
    assert result.documents_skipped == 1
    assert result.errors[0].source == "unreadable.md"


def test_split_text_applies_overlap_and_handles_short_or_empty_text() -> None:
    assert split_text("abcdefghij", chunk_size=6, chunk_overlap=2) == [
        "abcdef",
        "efghij",
    ]
    assert split_text("short", chunk_size=10, chunk_overlap=2) == ["short"]
    assert split_text(" \n ", chunk_size=10, chunk_overlap=2) == []


def test_split_text_rejects_invalid_chunk_configuration() -> None:
    with pytest.raises(ValueError, match="chunk_size"):
        split_text("text", chunk_size=0, chunk_overlap=0)
    with pytest.raises(ValueError, match="chunk_overlap"):
        split_text("text", chunk_size=4, chunk_overlap=4)


def test_ingestion_stores_deterministic_chunks_and_clears_blank_documents(
    tmp_path: Path,
) -> None:
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "answer.md").write_text("abcdefghij", encoding="utf-8")
    (tmp_path / "brief.txt").write_text("ok", encoding="utf-8")
    (tmp_path / "blank.md").write_text("  \n", encoding="utf-8")
    provider = FakeProvider()
    vector_store = InMemoryVectorStore()
    old_chunk = DocumentChunk("blank.md::0", "previous content", {"source": "blank.md"})
    vector_store.add_chunks([old_chunk], [[1.0, 1.0]])
    service = IngestionService(
        provider,
        vector_store,
        tmp_path,
        chunk_size=6,
        chunk_overlap=2,
    )

    summary = service.ingest()
    first_ids = set(vector_store.records)
    repeated_summary = service.ingest()

    assert summary.documents_discovered == 3
    assert summary.documents_processed == 2
    assert summary.chunks_generated == 3
    assert summary.chunks_stored == 3
    assert summary.documents_skipped == 1
    assert summary.errors == ()
    assert first_ids == {
        "nested/answer.md::0",
        "nested/answer.md::1",
        "brief.txt::0",
    }
    assert set(vector_store.records) == first_ids
    assert repeated_summary.chunks_stored == 3
    first_chunk = vector_store.records["nested/answer.md::0"][0]
    assert first_chunk.content == "abcdef"
    assert first_chunk.metadata == {
        "source": "nested/answer.md",
        "chunk_index": 0,
        "filename": "answer.md",
    }
    assert provider.embedding_batches[:2] == [["ok"], ["abcdef", "efghij"]]


def test_ingestion_continues_after_embedding_failure_and_preserves_old_source(
    tmp_path: Path,
) -> None:
    (tmp_path / "good.txt").write_text("good", encoding="utf-8")
    (tmp_path / "bad.txt").write_text("provider-failure", encoding="utf-8")
    vector_store = InMemoryVectorStore()
    old_chunk = DocumentChunk("bad.txt::0", "old indexed text", {"source": "bad.txt"})
    vector_store.add_chunks([old_chunk], [[1.0, 1.0]])
    service = IngestionService(FakeProvider(), vector_store, tmp_path, 20, 2)

    summary = service.ingest()

    assert summary.documents_processed == 1
    assert summary.documents_skipped == 1
    assert summary.errors[0].source == "bad.txt"
    assert summary.errors[0].message.startswith("RuntimeError:")
    assert set(vector_store.records) == {"good.txt::0", "bad.txt::0"}
    assert vector_store.records["bad.txt::0"][0].content == "old indexed text"


def test_ingestion_requires_existing_knowledge_base_directory(tmp_path: Path) -> None:
    service = IngestionService(FakeProvider(), InMemoryVectorStore(), tmp_path / "missing")

    with pytest.raises(FileNotFoundError, match="Knowledge base directory"):
        service.ingest()
