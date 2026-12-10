from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.event import listens_for
from sqlalchemy.exc import IntegrityError

from app.database.connection import create_session_factory
from app.database.conversations import ConversationNotFoundError
from app.database.escalations import (
    EscalationStore,
    InvalidTicketStatusError,
    TicketNotFoundError,
)
from app.database.models import Conversation, EscalationTicket


def test_ticket_created_and_retrieved_across_sessions(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="ticket-session")
        session.add(conversation)
        session.commit()
        conversation_id = conversation.id

        ticket = EscalationStore(session).create_ticket(
            conversation_id,
            "customer_requested",
            "Please call me.",
        )
        ticket_id = ticket.id

    with session_factory() as session:
        retrieved = EscalationStore(session).get_ticket(ticket_id)

    assert retrieved is not None
    assert retrieved.conversation_id == conversation_id
    assert retrieved.reason == "customer_requested"
    assert retrieved.status == "open"
    assert retrieved.description == "Please call me."


def test_conversation_can_have_multiple_tickets(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="multiple-tickets")
        session.add(conversation)
        session.commit()
        store = EscalationStore(session)

        first = store.create_ticket(conversation.id, "customer_requested")
        store.update_status(first.id, "resolved")
        second = store.create_ticket(conversation.id, "insufficient_information")
        tickets = store.list_tickets_for_conversation(conversation.id)

    assert [ticket.id for ticket in tickets] == [second.id, first.id]


def test_list_tickets_is_newest_first_and_can_filter_status(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    now = datetime.now(timezone.utc)
    with session_factory() as session:
        conversation = Conversation(session_id="ticket-list")
        session.add(conversation)
        session.flush()
        older = EscalationTicket(
            conversation_id=conversation.id,
            reason="customer_requested",
            status="resolved",
            created_at=now - timedelta(hours=1),
        )
        newer = EscalationTicket(
            conversation_id=conversation.id,
            reason="insufficient_information",
            status="open",
            created_at=now,
        )
        session.add_all([older, newer])
        session.commit()
        store = EscalationStore(session)

        all_tickets = store.list_tickets()
        open_tickets = store.list_tickets(status="open")

    assert [ticket.id for ticket in all_tickets] == [newer.id, older.id]
    assert [ticket.id for ticket in open_tickets] == [newer.id]


def test_update_status_updates_timestamp(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    old_timestamp = datetime.now(timezone.utc) - timedelta(days=1)
    with session_factory() as session:
        conversation = Conversation(session_id="status-update")
        session.add(conversation)
        session.flush()
        ticket = EscalationTicket(
            conversation_id=conversation.id,
            reason="customer_requested",
            updated_at=old_timestamp,
        )
        session.add(ticket)
        session.commit()

        updated = EscalationStore(session).update_status(ticket.id, "in_progress")

    assert updated.status == "in_progress"
    assert updated.updated_at > old_timestamp


def test_invalid_status_is_rejected(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        with pytest.raises(InvalidTicketStatusError):
            EscalationStore(session).update_status(999, "closed")


def test_unknown_ticket_is_rejected(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        with pytest.raises(TicketNotFoundError):
            EscalationStore(session).update_status(999, "open")


def test_unknown_ticket_lookup_returns_none(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        assert EscalationStore(session).get_ticket(999) is None


def test_invalid_status_filter_is_rejected(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        with pytest.raises(InvalidTicketStatusError):
            EscalationStore(session).list_tickets(status="closed")


def test_create_ticket_rejects_unknown_conversation(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        with pytest.raises(ConversationNotFoundError):
            EscalationStore(session).create_ticket(999, "customer_requested")


def test_database_rejects_invalid_reason_and_status(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="invalid-ticket")
        session.add(conversation)
        session.commit()
        session.add(
            EscalationTicket(
                conversation_id=conversation.id,
                reason="unknown",
                status="open",
            )
        )

        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        session.add(
            EscalationTicket(
                conversation_id=conversation.id,
                reason="customer_requested",
                status="closed",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_deleting_conversation_cascades_to_tickets(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="cascade")
        session.add(conversation)
        session.commit()
        ticket = EscalationStore(session).create_ticket(
            conversation.id,
            "customer_requested",
        )
        ticket_id = ticket.id
        session.delete(conversation)
        session.commit()

    with session_factory() as session:
        assert EscalationStore(session).get_ticket(ticket_id) is None


def test_failed_ticket_write_rolls_back(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="rollback")
        session.add(conversation)
        session.commit()
        store = EscalationStore(session)

        def fail_before_commit(_session) -> None:
            raise RuntimeError("forced commit failure")

        listens_for(session, "before_commit", once=True)(fail_before_commit)
        with pytest.raises(RuntimeError, match="forced commit failure"):
            store.create_ticket(conversation.id, "customer_requested")

        assert store.list_tickets_for_conversation(conversation.id) == []
