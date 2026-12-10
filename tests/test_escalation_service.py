import pytest
from sqlalchemy.event import listens_for
from sqlalchemy.exc import OperationalError

from app.database.connection import create_session_factory
from app.database.conversations import ConversationNotFoundError
from app.database.escalations import EscalationStore, InvalidTicketStatusError
from app.database.models import Conversation
from app.services.escalation import (
    EscalationPersistenceError,
    EscalationService,
    InvalidEscalationReasonError,
)


def test_create_ticket_for_existing_conversation(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="service-create")
        session.add(conversation)
        session.commit()
        service = EscalationService(EscalationStore(session))

        ticket = service.create_ticket(
            conversation.id,
            "customer_requested",
            "Please help.",
        )

    assert ticket.status == "open"
    assert ticket.description == "Please help."


def test_create_ticket_for_unknown_conversation_fails(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        service = EscalationService(EscalationStore(session))

        with pytest.raises(ConversationNotFoundError):
            service.create_ticket(999, "customer_requested")


def test_invalid_reason_is_rejected(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        service = EscalationService(EscalationStore(session))

        with pytest.raises(InvalidEscalationReasonError):
            service.create_ticket(999, "unsupported")


@pytest.mark.parametrize("status", ["open", "in_progress"])
def test_unresolved_ticket_prevents_duplicate_creation(
    initialized_database_engine,
    status: str,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id=f"duplicate-{status}")
        session.add(conversation)
        session.commit()
        service = EscalationService(EscalationStore(session))
        existing = service.create_ticket(
            conversation.id,
            "customer_requested",
        )
        service.update_status(existing.id, status)

        duplicate = service.create_ticket(
            conversation.id,
            "insufficient_information",
        )

    assert duplicate.id == existing.id


def test_resolved_ticket_does_not_prevent_new_ticket(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="resolved-ticket")
        session.add(conversation)
        session.commit()
        service = EscalationService(EscalationStore(session))
        existing = service.create_ticket(
            conversation.id,
            "customer_requested",
        )
        service.update_status(existing.id, "resolved")

        replacement = service.create_ticket(
            conversation.id,
            "insufficient_information",
        )
        existing_id = existing.id
        replacement_id = replacement.id
        replacement_status = replacement.status

    assert replacement_id != existing_id
    assert replacement_status == "open"


def test_service_retrieves_and_lists_tickets(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="service-list")
        session.add(conversation)
        session.commit()
        service = EscalationService(EscalationStore(session))
        ticket = service.create_ticket(conversation.id, "customer_requested")

        assert service.get_ticket(ticket.id).id == ticket.id
        assert service.list_tickets(status="open")[0].id == ticket.id
        assert service.list_tickets_for_conversation(conversation.id)[0].id == ticket.id


def test_service_updates_status_and_rejects_invalid_status(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="service-status")
        session.add(conversation)
        session.commit()
        service = EscalationService(EscalationStore(session))
        ticket = service.create_ticket(conversation.id, "customer_requested")

        updated = service.update_status(ticket.id, "resolved")

        assert updated.status == "resolved"
        with pytest.raises(InvalidTicketStatusError):
            service.update_status(ticket.id, "closed")


def test_service_wraps_persistence_failure(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="persistence-error")
        session.add(conversation)
        session.commit()
        store = EscalationStore(session)

        def fail_before_commit(_session) -> None:
            raise OperationalError("forced failure", {}, Exception("database failure"))

        listens_for(session, "before_commit", once=True)(fail_before_commit)
        service = EscalationService(store)

        with pytest.raises(EscalationPersistenceError):
            service.create_ticket(conversation.id, "customer_requested")
