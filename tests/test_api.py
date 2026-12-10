from fastapi.testclient import TestClient

from app.core.config import Settings
from app.database.connection import create_session_factory
from app.database.escalations import EscalationStore
from app.main import create_app
from app.services.rag.service import RetrievedChunk


def test_root_returns_application_information(test_client: TestClient) -> None:
    response = test_client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "name": "AI Customer Support Assistant",
        "environment": "development",
    }


def test_health_reports_process_health(test_client: TestClient) -> None:
    response = test_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_checks_sqlite_and_chroma(test_client: TestClient) -> None:
    response = test_client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "dependencies": {"sqlite": "available", "chroma": "available"},
    }


def test_readiness_returns_service_unavailable_when_chroma_is_down(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.healthy = False
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )
    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "dependencies": {"sqlite": "available", "chroma": "unavailable"},
    }


def test_app_configures_rag_service_with_retrieval_default(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    app = create_app(
        Settings(_env_file=None, retrieval_top_k=2),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )
    with TestClient(app):
        app.state.rag_service.retrieve("question")

    assert fake_vector_store.search_request == ([0.0], 2)


def test_ask_returns_grounded_answer_and_cited_source(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.results = [
        RetrievedChunk(
            id="password-reset.md::0",
            content="Reset instructions",
            metadata={"source": "password-reset.md", "chunk_index": 0},
            distance=0.40,
        )
    ]
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "How do I reset my password?"})

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Answer [1]",
        "sources": [
            {
                "citation_id": 1,
                "source": "password-reset.md",
                "chunk_index": 0,
            }
        ],
        "insufficient_information": False,
    }


def test_ask_returns_all_sources_cited_by_combined_answer(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.results = [
        RetrievedChunk(
            id="account-lockout.md::0",
            content="Wait 15 minutes before attempting to log in again.",
            metadata={"source": "account-lockout.md", "chunk_index": 0},
            distance=0.35,
        ),
        RetrievedChunk(
            id="password-reset.md::0",
            content='Use "Forgot Password" to receive a reset link.',
            metadata={"source": "password-reset.md", "chunk_index": 0},
            distance=0.40,
        ),
    ]
    fake_ai_provider.response = (
        "Wait 15 minutes before trying again [1]. "
        'Use "Forgot Password" to receive a reset link [2].'
    )
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post(
            "/ask",
            json={
                "question": (
                    "I forgot my password, but my account is also locked. "
                    "What should I do?"
                )
            },
        )

    assert response.status_code == 200
    assert response.json()["sources"] == [
        {
            "citation_id": 1,
            "source": "account-lockout.md",
            "chunk_index": 0,
        },
        {
            "citation_id": 2,
            "source": "password-reset.md",
            "chunk_index": 0,
        },
    ]


def test_ask_returns_insufficient_information_without_generation(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.results = [
        RetrievedChunk(
            id="refund.md::0",
            content="Refund details",
            metadata={"source": "refund.md", "chunk_index": 0},
            distance=0.71,
        )
    ]
    app = create_app(
        Settings(_env_file=None, max_retrieval_distance=0.70),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "What is the refund policy?"})

    assert response.status_code == 200
    assert response.json()["insufficient_information"] is True
    assert response.json()["sources"] == []
    assert fake_ai_provider.generation_calls == []


def test_ask_rejects_empty_question(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "   "})

    assert response.status_code == 422


def test_ask_maps_provider_failure_to_bad_gateway(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.results = [
        RetrievedChunk(
            id="faq.md::0",
            content="FAQ",
            metadata={"source": "faq.md", "chunk_index": 0},
            distance=0.40,
        )
    ]
    fake_ai_provider.generation_error = RuntimeError("Ollama unavailable")
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "Question"})

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Unable to generate a grounded answer at this time."
    }


def test_ask_maps_retrieval_failure_to_bad_gateway(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.error = RuntimeError("Chroma unavailable")
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "Question"})

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Unable to generate a grounded answer at this time."
    }


def test_ask_does_not_create_escalation(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    fake_vector_store.results = [
        RetrievedChunk(
            id="faq.md::0",
            content="FAQ",
            metadata={"source": "faq.md", "chunk_index": 0},
            distance=0.40,
        )
    ]
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )

    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "Question"})

    assert response.status_code == 200
    with create_session_factory(database_engine)() as session:
        assert EscalationStore(session).list_tickets() == []
