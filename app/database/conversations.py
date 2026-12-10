from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Conversation, Message, utc_now

CitationMetadata = dict[str, str | int | None]


@dataclass(frozen=True)
class ConversationNotFoundError(Exception):
    conversation_id: int

    def __str__(self) -> str:
        return f"Conversation {self.conversation_id} was not found"


class InvalidMessageRoleError(ValueError):
    pass


class ConversationStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_conversation(self, session_id: str | None = None) -> Conversation:
        conversation = Conversation(session_id=session_id or uuid4().hex)
        self._session.add(conversation)
        self._commit()
        self._session.refresh(conversation)
        return conversation

    def get_conversation(self, conversation_id: int) -> Conversation | None:
        return self._session.get(Conversation, conversation_id)

    def list_conversations(self) -> list[Conversation]:
        statement = select(Conversation).order_by(
            Conversation.updated_at.desc(),
            Conversation.id.desc(),
        )
        return list(self._session.scalars(statement).all())

    def save_message(
        self,
        conversation_id: int,
        role: str,
        content: str,
        sources: list[CitationMetadata] | None = None,
    ) -> Message:
        if role not in {"user", "assistant"}:
            raise InvalidMessageRoleError(
                "Message role must be either 'user' or 'assistant'"
            )

        conversation = self._session.get(Conversation, conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)

        message = Message(
            conversation_id=conversation.id,
            role=role,
            content=content,
            sources=sources,
        )
        conversation.updated_at = utc_now()
        self._session.add(message)
        self._commit()
        self._session.refresh(message)
        return message

    def list_messages(self, conversation_id: int) -> list[Message]:
        conversation = self._session.get(Conversation, conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)

        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        return list(self._session.scalars(statement).all())

    def _commit(self) -> None:
        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
