from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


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
