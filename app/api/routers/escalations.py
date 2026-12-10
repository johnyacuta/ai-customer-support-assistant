from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.database.connection import get_db_session
from app.database.conversations import ConversationNotFoundError
from app.database.escalations import (
    EscalationStore,
    InvalidTicketStatusError,
    TicketNotFoundError,
)
from app.database.models import EscalationTicket
from app.models.schemas import (
    EscalationCreateRequest,
    EscalationStatusUpdateRequest,
    EscalationTicketResponse,
)
from app.services.escalation import EscalationPersistenceError, EscalationService

router = APIRouter(tags=["escalations"])


def get_escalation_service(
    session: Session = Depends(get_db_session),
) -> EscalationService:
    return EscalationService(EscalationStore(session))


@router.post(
    "/conversations/{conversation_id}/escalations",
    response_model=EscalationTicketResponse,
    responses={
        200: {"description": "Existing unresolved escalation ticket reused"},
        201: {"description": "Escalation ticket created"},
    },
)
def create_escalation(
    conversation_id: int,
    payload: EscalationCreateRequest,
    response: Response,
    service: EscalationService = Depends(get_escalation_service),
) -> EscalationTicketResponse:
    try:
        existing = service.list_tickets_for_conversation(conversation_id)
        unresolved = next(
            (
                ticket
                for ticket in existing
                if ticket.status in {"open", "in_progress"}
            ),
            None,
        )
        ticket = (
            unresolved
            if unresolved is not None
            else service.create_ticket(
                conversation_id,
                "customer_requested",
                payload.description,
            )
        )
    except ConversationNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from error
    except EscalationPersistenceError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create an escalation ticket.",
        ) from error

    response.status_code = (
        status.HTTP_200_OK
        if unresolved is not None
        else status.HTTP_201_CREATED
    )
    return _to_ticket_response(ticket)


@router.get("/escalations", response_model=list[EscalationTicketResponse])
def list_escalations(
    status_filter: str | None = Query(default=None, alias="status"),
    service: EscalationService = Depends(get_escalation_service),
) -> list[EscalationTicketResponse]:
    try:
        tickets = service.list_tickets(status_filter)
    except InvalidTicketStatusError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid escalation status.",
        ) from error
    except EscalationPersistenceError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to list escalation tickets.",
        ) from error
    return [_to_ticket_response(ticket) for ticket in tickets]


@router.get("/escalations/{ticket_id}", response_model=EscalationTicketResponse)
def get_escalation(
    ticket_id: int,
    service: EscalationService = Depends(get_escalation_service),
) -> EscalationTicketResponse:
    try:
        ticket = service.get_ticket(ticket_id)
    except EscalationPersistenceError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve the escalation ticket.",
        ) from error
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Escalation ticket not found.",
        )
    return _to_ticket_response(ticket)


@router.patch("/escalations/{ticket_id}", response_model=EscalationTicketResponse)
def update_escalation(
    ticket_id: int,
    payload: EscalationStatusUpdateRequest,
    service: EscalationService = Depends(get_escalation_service),
) -> EscalationTicketResponse:
    try:
        ticket = service.update_status(ticket_id, payload.status)
    except TicketNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Escalation ticket not found.",
        ) from error
    except InvalidTicketStatusError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid escalation status.",
        ) from error
    except EscalationPersistenceError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update the escalation ticket.",
        ) from error
    return _to_ticket_response(ticket)


def _to_ticket_response(ticket: EscalationTicket) -> EscalationTicketResponse:
    return EscalationTicketResponse(
        id=ticket.id,
        conversation_id=ticket.conversation_id,
        reason=ticket.reason,
        status=ticket.status,
        description=ticket.description,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )
