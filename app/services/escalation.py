from dataclasses import dataclass

from sqlalchemy.exc import SQLAlchemyError

from app.database.escalations import EscalationStore
from app.database.models import EscalationTicket

VALID_REASONS = {"customer_requested", "insufficient_information"}
UNRESOLVED_STATUSES = {"open", "in_progress"}


@dataclass(frozen=True)
class InvalidEscalationReasonError(ValueError):
    reason: str

    def __str__(self) -> str:
        return f"Invalid escalation reason: {self.reason}"


class EscalationPersistenceError(RuntimeError):
    pass


class EscalationService:
    def __init__(self, store: EscalationStore) -> None:
        self._store = store

    def create_ticket(
        self,
        conversation_id: int,
        reason: str,
        description: str | None = None,
    ) -> EscalationTicket:
        if reason not in VALID_REASONS:
            raise InvalidEscalationReasonError(reason)

        try:
            existing_tickets = self._store.list_tickets_for_conversation(
                conversation_id
            )
            for ticket in existing_tickets:
                if ticket.status in UNRESOLVED_STATUSES:
                    return ticket

            return self._store.create_ticket(
                conversation_id,
                reason,
                description,
            )
        except SQLAlchemyError as error:
            raise EscalationPersistenceError(
                "Could not persist the escalation ticket"
            ) from error

    def get_ticket(self, ticket_id: int) -> EscalationTicket | None:
        try:
            return self._store.get_ticket(ticket_id)
        except SQLAlchemyError as error:
            raise EscalationPersistenceError(
                "Could not retrieve the escalation ticket"
            ) from error

    def list_tickets(self, status: str | None = None) -> list[EscalationTicket]:
        try:
            return self._store.list_tickets(status)
        except SQLAlchemyError as error:
            raise EscalationPersistenceError(
                "Could not list escalation tickets"
            ) from error

    def list_tickets_for_conversation(
        self,
        conversation_id: int,
    ) -> list[EscalationTicket]:
        try:
            return self._store.list_tickets_for_conversation(conversation_id)
        except SQLAlchemyError as error:
            raise EscalationPersistenceError(
                "Could not list escalation tickets"
            ) from error

    def update_status(
        self,
        ticket_id: int,
        status: str,
    ) -> EscalationTicket:
        try:
            return self._store.update_status(ticket_id, status)
        except SQLAlchemyError as error:
            raise EscalationPersistenceError(
                "Could not update the escalation ticket"
            ) from error
