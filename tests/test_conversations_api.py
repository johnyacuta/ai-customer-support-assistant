from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.database.connection import create_session_factory
from app.database.conversations import ConversationStore
from app.database.escalations import EscalationStore
from app.database.models import Message
from app.main import create_app
from app.services.rag.answer import (
    AnswerGenerationError,
    AnswerResult,
    AnswerSource,
)
from app.services.context_resolution import (
    ContextResolution,
    ContextResolutionError,
)
from app.services.escalation import EscalationPersistenceError


class FakeContextResolver:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.resolution: ContextResolution | None = None
        self.error: Exception | None = None
        self.on_resolve = None

    def resolve(self, question, history):
        self.calls.append((question, [message.content for message in history]))
        if self.on_resolve is not None:
            self.on_resolve()
        if self.error is not None:
            raise self.error
        return self.resolution or ContextResolution("question", question)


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
    context_resolver: FakeContextResolver | None = None,
) -> TestClient:
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
        answer_service=answer_service,
        context_resolver=context_resolver or FakeContextResolver(),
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


def test_follow_up_uses_prior_history_and_persists_original_question(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    context_resolver = FakeContextResolver()
    context_resolver.resolution = ContextResolution(
        "question",
        "What should I do if I do not receive the password reset email?",
    )
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
        context_resolver,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "How do I reset my password?"},
        )
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "What if I don't receive the email?"},
        )
        conversation = client.get(f"/conversations/{conversation_id}")

    assert response.status_code == 201
    assert context_resolver.calls[1] == (
        "What if I don't receive the email?",
        [
            "How do I reset my password?",
            "Use the documented process [1].",
        ],
    )
    assert answer_service.calls[-1] == (
        "What should I do if I do not receive the password reset email?"
    )
    assert conversation.json()["messages"][2]["content"] == (
        "What if I don't receive the email?"
    )


def test_user_message_is_persisted_before_context_resolution(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    context_resolver = FakeContextResolver()
    session_factory = create_session_factory(database_engine)

    def assert_user_message_is_persisted() -> None:
        with session_factory() as session:
            messages = session.scalars(select(Message)).all()
        assert [message.content for message in messages] == ["Current question"]

    context_resolver.on_resolve = assert_user_message_is_persisted
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
        context_resolver,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Current question"},
        )

    assert response.status_code == 201


def test_clarification_is_persisted_without_answer_generation(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    context_resolver = FakeContextResolver()
    context_resolver.resolution = ContextResolution(
        "clarification",
        "Which account issue are you referring to?",
    )
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
        context_resolver,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "What about the account?"},
        )

    assert response.status_code == 201
    assert response.json()["assistant_message"]["content"] == (
        "Which account issue are you referring to?"
    )
    assert response.json()["assistant_message"]["sources"] is None
    assert response.json()["assistant_message"]["insufficient_information"] is False
    assert answer_service.calls == []


def test_context_resolution_failure_preserves_user_message(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    context_resolver = FakeContextResolver()
    context_resolver.error = ContextResolutionError("Resolution failed")
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
        context_resolver,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Follow-up"},
        )
        conversation = client.get(f"/conversations/{conversation_id}")

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Unable to process your message at this time."
    }
    assert [message["content"] for message in conversation.json()["messages"]] == [
        "Follow-up"
    ]
    assert answer_service.calls == []


def test_history_is_isolated_between_conversations(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    answer_service = FakeAnswerService()
    context_resolver = FakeContextResolver()
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        answer_service,
        context_resolver,
    )

    with client:
        first_id = client.post("/conversations").json()["id"]
        second_id = client.post("/conversations").json()["id"]
        client.post(
            f"/conversations/{first_id}/messages",
            json={"content": "Password question"},
        )
        client.post(
            f"/conversations/{second_id}/messages",
            json={"content": "Billing question"},
        )

    assert context_resolver.calls[1] == ("Billing question", [])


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


def test_successful_answer_does_not_create_escalation(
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
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Question"},
        )

    assert response.status_code == 201
    assert response.json()["escalation"] is None
    with create_session_factory(database_engine)() as session:
        assert EscalationStore(session).list_tickets() == []


def test_insufficient_answer_creates_and_returns_escalation(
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
            json={"content": "Unsupported billing issue"},
        )

    assert response.status_code == 201
    assert response.json()["escalation"] == {
        "ticket_id": 1,
        "status": "open",
        "reason": "insufficient_information",
    }
    with create_session_factory(database_engine)() as session:
        tickets = EscalationStore(session).list_tickets_for_conversation(
            conversation_id
        )
    assert len(tickets) == 1
    assert tickets[0].reason == "insufficient_information"
    assert tickets[0].description == "Unsupported billing issue"


def test_insufficient_answer_reuses_unresolved_escalation(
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
        first = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "First unsupported issue"},
        )
        second = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Second unsupported issue"},
        )

    assert first.json()["escalation"]["ticket_id"] == second.json()["escalation"]["ticket_id"]


def test_clarification_does_not_create_escalation(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    context_resolver = FakeContextResolver()
    context_resolver.resolution = ContextResolution(
        "clarification",
        "Which account issue are you referring to?",
    )
    client = create_conversation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
        FakeAnswerService(),
        context_resolver,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "What about the account?"},
        )

    assert response.json()["escalation"] is None
    with create_session_factory(database_engine)() as session:
        assert EscalationStore(session).list_tickets() == []


def test_escalation_failure_returns_generic_error_and_preserves_user_message(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
    monkeypatch,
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

    def fail_ticket_creation(*args, **kwargs):
        raise EscalationPersistenceError("database failure")

    monkeypatch.setattr(
        "app.services.escalation.EscalationService.create_ticket",
        fail_ticket_creation,
    )

    with TestClient(client.app, raise_server_exceptions=False) as failing_client:
        conversation_id = failing_client.post("/conversations").json()["id"]
        response = failing_client.post(
            f"/conversations/{conversation_id}/messages",
            json={"content": "Unsupported issue"},
        )
        conversation = failing_client.get(
            f"/conversations/{conversation_id}"
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert [message["content"] for message in conversation.json()["messages"]] == [
        "Unsupported issue"
    ]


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
