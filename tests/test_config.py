import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_load_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("APP_NAME", "Test Assistant")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test.db")
    monkeypatch.setenv("LLM_MODEL", "test-model")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Test Assistant"
    assert settings.database_url == "sqlite:///./test.db"
    assert settings.llm_model == "test-model"
    assert settings.embedding_model == "nomic-embed-text"


def test_settings_reject_unsupported_provider(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
