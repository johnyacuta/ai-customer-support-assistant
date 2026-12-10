import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_load_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("APP_NAME", "Test Assistant")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test.db")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("KNOWLEDGE_BASE_DIRECTORY", "./test-knowledge")
    monkeypatch.setenv("CHUNK_SIZE", "400")
    monkeypatch.setenv("CHUNK_OVERLAP", "50")
    monkeypatch.setenv("RETRIEVAL_TOP_K", "7")
    monkeypatch.setenv("MAX_RETRIEVAL_DISTANCE", "0.65")
    monkeypatch.setenv("CONVERSATION_HISTORY_LIMIT", "8")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Test Assistant"
    assert settings.database_url == "sqlite:///./test.db"
    assert settings.llm_model == "test-model"
    assert settings.embedding_model == "nomic-embed-text"
    assert settings.knowledge_base_directory == "./test-knowledge"
    assert settings.chunk_size == 400
    assert settings.chunk_overlap == 50
    assert settings.retrieval_top_k == 7
    assert settings.max_retrieval_distance == 0.65
    assert settings.conversation_history_limit == 8


def test_settings_reject_unsupported_provider(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_reject_chunk_overlap_at_or_above_chunk_size() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, chunk_size=100, chunk_overlap=100)


def test_settings_reject_non_positive_retrieval_top_k() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, retrieval_top_k=0)


def test_settings_reject_non_positive_max_retrieval_distance() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_retrieval_distance=0)


def test_settings_reject_non_positive_conversation_history_limit() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, conversation_history_limit=0)
