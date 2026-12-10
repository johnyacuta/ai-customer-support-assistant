from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.event import listens_for

from app.database.conversations import (
    ConversationNotFoundError,
    ConversationStore,
    InvalidMessageRoleError,
)
from app.database.connection import create_session_factory
from app.database.models import Conversation, Message


def test_create_and_get_conversation(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        store = ConversationStore(session)

        created = store.create_conversation(session_id="session-1")
        retrieved = store.get_conversation(created.id)

        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.session_id == "session-1"
        assert retrieved.created_at.tzinfo is not None
        assert retrieved.updated_at.tzinfo is not None


def test_get_unknown_conversation_returns_none(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        assert ConversationStore(session).get_conversation(999) is None


def test_list_conversations_orders_by_most_recently_updated(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    now = datetime.now(timezone.utc)
    with session_factory() as session:
        first = Conversation(
            session_id="first",
            created_at=now - timedelta(hours=2),
            updated_at=now - timedelta(hours=2),
        )
        second = Conversation(
            session_id="second",
            created_at=now - timedelta(hours=1),
            updated_at=now - timedelta(hours=1),
        )
        session.add_all([first, second])
        session.commit()

        conversations = ConversationStore(session).list_conversations()

    assert [conversation.session_id for conversation in conversations] == [
        "second",
        "first",
    ]


def test_save_user_and_assistant_messages_with_citations(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    citations = [
        {
            "citation_id": 1,
            "source": "password-reset.md",
            "chunk_index": 0,
        }
    ]
    with session_factory() as session:
        store = ConversationStore(session)
        conversation = store.create_conversation(session_id="messages")

        user_message = store.save_message(conversation.id, "user", "Help")
        assistant_message = store.save_message(
            conversation.id,
            "assistant",
            "Reset your password.",
            sources=citations,
        )
        conversation_id = conversation.id
        user_role = user_message.role
        user_sources = user_message.sources
        assistant_sources = assistant_message.sources
        session.expunge_all()
        persisted_messages = store.list_messages(conversation_id)

        assert user_role == "user"
        assert user_sources is None
        assert assistant_sources == citations
        assert persisted_messages[1].sources == citations


def test_messages_are_retrieved_in_deterministic_chronological_order(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    now = datetime.now(timezone.utc)
    with session_factory() as session:
        conversation = Conversation(session_id="ordering")
        session.add(conversation)
        session.flush()
        session.add_all(
            [
                Message(
                    id=1,
                    conversation_id=conversation.id,
                    role="user",
                    content="First",
                    created_at=now,
                ),
                Message(
                    id=2,
                    conversation_id=conversation.id,
                    role="assistant",
                    content="Second",
                    created_at=now,
                ),
            ]
        )
        session.commit()

        messages = ConversationStore(session).list_messages(conversation.id)

    assert [message.content for message in messages] == ["First", "Second"]


def test_message_updates_parent_conversation_timestamp(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    old_timestamp = datetime.now(timezone.utc) - timedelta(days=1)
    with session_factory() as session:
        conversation = Conversation(
            session_id="activity",
            updated_at=old_timestamp,
        )
        session.add(conversation)
        session.commit()

        store = ConversationStore(session)
        store.save_message(conversation.id, "user", "Hello")
        session.refresh(conversation)

        assert conversation.updated_at > old_timestamp


def test_timestamps_survive_session_close_as_utc_aware(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = ConversationStore(session).create_conversation(
            session_id="utc-round-trip"
        )
        conversation_id = conversation.id
        created_at = conversation.created_at
        updated_at = conversation.updated_at

    with session_factory() as session:
        retrieved = session.get(Conversation, conversation_id)

        assert retrieved is not None
        assert retrieved.created_at == created_at
        assert retrieved.updated_at == updated_at
        assert retrieved.created_at.tzinfo is not None
        assert retrieved.updated_at.tzinfo is not None
        assert retrieved.created_at.utcoffset() == timedelta(0)
        assert retrieved.updated_at.utcoffset() == timedelta(0)


def test_message_and_activity_update_roll_back_together(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    old_timestamp = datetime.now(timezone.utc) - timedelta(days=1)
    with session_factory() as session:
        conversation = Conversation(
            session_id="atomic-save",
            updated_at=old_timestamp,
        )
        session.add(conversation)
        session.commit()
        conversation_id = conversation.id

        def fail_before_commit(_session) -> None:
            raise RuntimeError("forced commit failure")

        listens_for(session, "before_commit", once=True)(fail_before_commit)
        with pytest.raises(RuntimeError, match="forced commit failure"):
            ConversationStore(session).save_message(
                conversation_id,
                "user",
                "This must roll back",
            )

    with session_factory() as session:
        persisted_conversation = session.get(Conversation, conversation_id)
        persisted_messages = ConversationStore(session).list_messages(conversation_id)

        assert persisted_conversation is not None
        assert persisted_conversation.updated_at == old_timestamp
        assert persisted_messages == []


def test_message_isolated_to_its_conversation(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        store = ConversationStore(session)
        first = store.create_conversation(session_id="first")
        second = store.create_conversation(session_id="second")
        store.save_message(first.id, "user", "First conversation")
        store.save_message(second.id, "assistant", "Second conversation")

        first_messages = store.list_messages(first.id)
        second_messages = store.list_messages(second.id)

    assert [message.content for message in first_messages] == ["First conversation"]
    assert [message.content for message in second_messages] == ["Second conversation"]


def test_save_message_rejects_unknown_conversation(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        with pytest.raises(ConversationNotFoundError):
            ConversationStore(session).save_message(999, "user", "Hello")


def test_list_messages_rejects_unknown_conversation(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        with pytest.raises(ConversationNotFoundError):
            ConversationStore(session).list_messages(999)


def test_save_message_rejects_invalid_role(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = ConversationStore(session).create_conversation()

        with pytest.raises(InvalidMessageRoleError):
            ConversationStore(session).save_message(
                conversation.id,
                "system",
                "Not allowed",
            )


def test_conversation_message_relationship(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        store = ConversationStore(session)
        conversation = store.create_conversation(session_id="relationship")
        store.save_message(conversation.id, "user", "Hello")

        stored = session.scalars(
            select(Conversation).where(Conversation.id == conversation.id)
        ).one()
        relationship_contents = [message.content for message in stored.messages]

    assert relationship_contents == ["Hello"]
