from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.database.connection import create_session_factory
from app.database.conversations import ConversationStore
from app.database.models import Message
from app.main import create_app
from app.services.rag.answer import (
    AnswerGenerationError,
    AnswerResult,
    AnswerSource,
)


class FakeAnswerService:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.result = AnswerResult(
            answer="Use the documented process [1].",
            sources=[
                AnswerSource(
                    citation_id=1,
                    source="password-reset.md",
                    chunk_index=0,
                )
            ],
            insufficient_information=False,
        )
        self.error: Exception | None = None

    def answer(self, question: str) -> AnswerResult:
        self.calls.append(question)
        if self.error is not None:
            raise self.error
        return self.result


def create_conversation_test_app(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
    answer_service: FakeAnswerService,
) -> TestClient:
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
        answer_service=answer_service,
    )
    return TestClient(app)


def test_create_conversation_returns_created_metadata(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        response = client.post("/conversations")

    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["created_at"]
    assert body["updated_at"]
    assert answer_service.calls == []


def test_list_conversations_returns_empty_list(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        FakeAnswerService(),
    )

    with client:
        response = client.get("/conversations")

    assert response.status_code == 200
    assert response.json() == []


def test_list_conversations_returns_most_recently_active_first(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        first = client.post("/conversations").json()
        second = client.post("/conversations").json()
        client.post(
            f"/conversations/{first['id']}/messages",
            json={"content": "Question"},
        )
        response = client.get("/conversations")

    assert response.status_code == 200
    assert [conversation["id"] for conversation in response.json()] == [
        first["id"],
        second["id"],
    ]


def test_get_conversation_returns_messages_in_chronological_order(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        FakeAnswerService(),
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "First question"},
        )
        client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Second question"},
        )
        response = client.get(f"/conversations/{conversation_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == conversation_id
    assert [message["content"] for message in body["messages"]] == [
        "First question",
        "Use the documented process [1].",
        "Second question",
        "Use the documented process [1].",
    ]
    assert body["messages"][1]["sources"] == [
        {
            "citation_id": 1,
            "source": "password-reset.md",
            "chunk_index": 0,
        }
    ]


def test_get_unknown_conversation_returns_not_found(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        FakeAnswerService(),
    )

    with client:
        response = client.get("/conversations/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Conversation not found."}


def test_submit_message_persists_both_messages_and_sources(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "How do I reset my password?"},
        )

    assert response.status_code == 201
    body = response.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "How do I reset my password?"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["sources"] == [
        {
            "citation_id": 1,
            "source": "password-reset.md",
            "chunk_index": 0,
        }
    ]
    assert body["assistant_message"]["insufficient_information"] is False
    assert answer_service.calls == ["How do I reset my password?"]


def test_submit_message_preserves_insufficient_information(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    answer_service.result = AnswerResult(
        answer="I don't have enough information.",
        sources=[],
        insufficient_information=True,
    )
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Unknown policy"},
        )

    assert response.status_code == 201
    assert response.json()["assistant_message"]["sources"] is None
    assert response.json()["assistant_message"]["insufficient_information"] is True


def test_submit_message_rejects_blank_content(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": " \n "},
        )

    assert response.status_code == 422
    assert answer_service.calls == []


def test_submit_message_unknown_conversation_does_not_call_answer_service(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        response = client.post(
            "/conversations/999/messages",
            json={"content": "Question"},
        )

    assert response.status_code == 404
    assert answer_service.calls == []


def test_answer_failure_returns_bad_gateway_and_preserves_user_message(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    answer_service.error = AnswerGenerationError("Ollama unavailable")
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Question"},
        )
        conversation = client.get(f"/conversations/{conversation_id}")

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Unable to generate a grounded answer at this time."
    }
    assert [message["role"] for message in conversation.json()["messages"]] == ["user"]


def test_persistence_failure_returns_generic_error_without_partial_assistant(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
    monkeypatch,
) -> None:
    answer_service = FakeAnswerService()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
    )
    original_save_message = ConversationStore.save_message
    save_calls = 0

    def fail_on_assistant_save(self, *args, **kwargs):
        nonlocal save_calls
        save_calls += 1
        if save_calls == 2:
            raise RuntimeError("database write failed")
        return original_save_message(self, *args, **kwargs)

    monkeypatch.setattr(ConversationStore, "save_message", fail_on_assistant_save)

    with TestClient(client.app, raise_server_exceptions=False) as failing_client:
        conversation_id = failing_client.post("/conversations").json()["id"]
        response = failing_client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Question"},
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}

    session_factory = create_session_factory(database_engine)
    with session_factory() as session:
        messages = session.scalars(
            select(Message).where(Message.conversation_id == conversation_id)
        ).all()

    assert [message.role for message in messages] == ["user"]
