from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.conversations import ConversationNotFoundError
from app.database.models import Conversation, EscalationTicket, utc_now

VALID_STATUSES = {"open", "in_progress", "resolved"}


@dataclass(frozen=True)
class TicketNotFoundError(Exception):
    ticket_id: int

    def __str__(self) -> str:
        return f"Escalation ticket {self.ticket_id} was not found"


class InvalidTicketStatusError(ValueError):
    pass


class EscalationStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_ticket(
        self,
        conversation_id: int,
        reason: str,
        description: str | None = None,
    ) -> EscalationTicket:
        conversation = self._session.get(Conversation, conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)

        ticket = EscalationTicket(
            conversation_id=conversation.id,
            reason=reason,
            description=description,
            status="open",
        )
        self._session.add(ticket)
        self._commit()
        self._session.refresh(ticket)
        return ticket

    def get_ticket(self, ticket_id: int) -> EscalationTicket | None:
        return self._session.get(EscalationTicket, ticket_id)

    def list_tickets(self, status: str | None = None) -> list[EscalationTicket]:
        if status is not None and status not in VALID_STATUSES:
            raise InvalidTicketStatusError(
                "Ticket status must be open, in_progress, or resolved"
            )

        statement = select(EscalationTicket)
        if status is not None:
            statement = statement.where(EscalationTicket.status == status)
        statement = statement.order_by(
            EscalationTicket.created_at.desc(),
            EscalationTicket.id.desc(),
        )
        return list(self._session.scalars(statement).all())

    def list_tickets_for_conversation(
        self,
        conversation_id: int,
    ) -> list[EscalationTicket]:
        if self._session.get(Conversation, conversation_id) is None:
            raise ConversationNotFoundError(conversation_id)
        statement = (
            select(EscalationTicket)
            .where(EscalationTicket.conversation_id == conversation_id)
            .order_by(
                EscalationTicket.created_at.desc(),
                EscalationTicket.id.desc(),
            )
        )
        return list(self._session.scalars(statement).all())

    def update_status(self, ticket_id: int, status: str) -> EscalationTicket:
        if status not in VALID_STATUSES:
            raise InvalidTicketStatusError(
                "Ticket status must be open, in_progress, or resolved"
            )
        ticket = self._session.get(EscalationTicket, ticket_id)
        if ticket is None:
            raise TicketNotFoundError(ticket_id)

        ticket.status = status
        ticket.updated_at = utc_now()
        self._commit()
        self._session.refresh(ticket)
        return ticket

    def _commit(self) -> None:
        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
