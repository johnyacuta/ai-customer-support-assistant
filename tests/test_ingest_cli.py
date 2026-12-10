from types import SimpleNamespace

import pytest

from app.scripts import ingest as ingest_cli
from app.services.rag.ingestion import IngestionIssue, IngestionSummary


@pytest.mark.parametrize(
    ("errors", "expected_exit_code"),
    [
        ((), 0),
        ((IngestionIssue("faq.md", "RuntimeError: embedding failed"),), 1),
    ],
)
def test_ingestion_cli_prints_summary_and_returns_status(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    errors: tuple[IngestionIssue, ...],
    expected_exit_code: int,
) -> None:
    summary = IngestionSummary(
        documents_discovered=1,
        documents_processed=1 if not errors else 0,
        chunks_generated=2,
        chunks_stored=2 if not errors else 0,
        documents_skipped=1 if errors else 0,
        errors=errors,
    )

    class FakeVectorStore:
        def __init__(self, **kwargs) -> None:
            self.options = kwargs

        def close(self) -> None:
            return None

    class FakeProvider:
        def __init__(self, **kwargs) -> None:
            self.options = kwargs

    class FakeIngestionService:
        def __init__(self, **kwargs) -> None:
            self.options = kwargs

        def ingest(self) -> IngestionSummary:
            return summary

    monkeypatch.setattr(
        ingest_cli,
        "get_settings",
        lambda: SimpleNamespace(
            chroma_persist_directory="./data/chroma",
            chroma_collection_name="knowledge_base",
            ollama_base_url="http://localhost:11434",
            llm_model="llama3.2:3b",
            embedding_model="nomic-embed-text",
            knowledge_base_directory="./knowledge_base",
            chunk_size=800,
            chunk_overlap=100,
        ),
    )
    monkeypatch.setattr(ingest_cli, "ChromaVectorStore", FakeVectorStore)
    monkeypatch.setattr(ingest_cli, "OllamaProvider", FakeProvider)
    monkeypatch.setattr(ingest_cli, "IngestionService", FakeIngestionService)

    exit_code = ingest_cli.main()
    captured = capsys.readouterr()

    assert exit_code == expected_exit_code
    assert "Documents discovered: 1" in captured.out
    assert "Chunks generated: 2" in captured.out
    assert f"Errors: {len(errors)}" in captured.out
    if errors:
        assert "Error [faq.md]: RuntimeError: embedding failed" in captured.err
