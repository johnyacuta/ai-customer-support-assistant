from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.escalation import EscalationPersistenceError


def create_escalation_test_app(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> TestClient:
    app = create_app(
        Settings(_env_file=None),
        database_engine=database_engine,
        vector_store=fake_vector_store,
        ai_provider=fake_ai_provider,
    )
    return TestClient(app)


def test_explicit_escalation_creates_ticket(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={"description": "Please contact me."},
        )

    assert response.status_code == 201
    assert response.json()["reason"] == "customer_requested"
    assert response.json()["status"] == "open"
    assert response.json()["description"] == "Please contact me."


def test_explicit_escalation_description_is_optional(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={},
        )

    assert response.status_code == 201
    assert response.json()["description"] is None


def test_explicit_escalation_reuses_unresolved_ticket(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        first = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={},
        )
        second = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={"description": "Still needs help."},
        )

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


def test_explicit_escalation_cannot_override_reason(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        response = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={"reason": "insufficient_information"},
        )

    assert response.status_code == 201
    assert response.json()["reason"] == "customer_requested"


def test_explicit_escalation_unknown_conversation_returns_not_found(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        response = client.post(
            "/conversations/999/escalations",
            json={},
        )

    assert response.status_code == 404


def test_explicit_escalation_persistence_failure_returns_server_error(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
    monkeypatch,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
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
            f"/conversations/{conversation_id}/escalations",
            json={},
        )

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Unable to create an escalation ticket."
    }


def test_list_escalations_filters_and_returns_empty(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        assert client.get("/escalations").json() == []
        conversation_id = client.post("/conversations").json()["id"]
        client.post(
            f"/conversations/{conversation_id}/escalations",
            json={},
        )
        all_tickets = client.get("/escalations")
        open_tickets = client.get("/escalations?status=open")
        resolved_tickets = client.get("/escalations?status=resolved")

    assert all_tickets.status_code == 200
    assert len(all_tickets.json()) == 1
    assert len(open_tickets.json()) == 1
    assert resolved_tickets.json() == []


def test_invalid_status_filter_returns_unprocessable(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        response = client.get("/escalations?status=closed")

    assert response.status_code == 422


def test_get_escalation_and_unknown_ticket(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        ticket_id = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={},
        ).json()["id"]
        found = client.get(f"/escalations/{ticket_id}")
        missing = client.get("/escalations/999")

    assert found.status_code == 200
    assert found.json()["id"] == ticket_id
    assert missing.status_code == 404


def test_update_escalation_status_updates_timestamp(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        ticket = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={},
        ).json()
        response = client.patch(
            f"/escalations/{ticket['id']}",
            json={"status": "in_progress"},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert response.json()["updated_at"] != ticket["updated_at"]


def test_invalid_status_update_returns_unprocessable(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        conversation_id = client.post("/conversations").json()["id"]
        ticket_id = client.post(
            f"/conversations/{conversation_id}/escalations",
            json={},
        ).json()["id"]
        response = client.patch(
            f"/escalations/{ticket_id}",
            json={"status": "closed"},
        )

    assert response.status_code == 422


def test_unknown_ticket_update_returns_not_found(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        response = client.patch(
            "/escalations/999",
            json={"status": "resolved"},
        )

    assert response.status_code == 404


def test_escalation_routes_are_present_in_openapi(
    database_engine,
    fake_vector_store,
    fake_ai_provider,
) -> None:
    client = create_escalation_test_app(
        database_engine,
        fake_vector_store,
        fake_ai_provider,
    )

    with client:
        paths = client.get("/openapi.json").json()["paths"]

    assert "/conversations/{conversation_id}/escalations" in paths
    assert "/escalations" in paths
    assert "/escalations/{ticket_id}" in paths
    assert {"200", "201"} <= set(
        paths["/conversations/{conversation_id}/escalations"]["post"]["responses"]
    )
