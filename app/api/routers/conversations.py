from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.connection import get_db_session
from app.database.conversations import ConversationNotFoundError, ConversationStore
from app.database.escalations import EscalationStore
from app.database.models import Message
from app.models.schemas import (
    AnswerSource,
    ConversationDetailResponse,
    ConversationResponse,
    EscalationSummary,
    MessageRequest,
    MessageResponse,
    MessageSubmissionResponse,
)
from app.services.conversation import ConversationService
from app.services.context_resolution import ContextResolutionError
from app.services.escalation import EscalationService
from app.services.rag.answer import AnswerGenerationError

router = APIRouter(prefix="/conversations", tags=["conversations"])


def get_conversation_service(
    request: Request,
    session: Session = Depends(get_db_session),
) -> ConversationService:
    return ConversationService(
        ConversationStore(session),
        request.app.state.answer_service,
        request.app.state.context_resolver,
        request.app.state.settings.conversation_history_limit,
        EscalationService(EscalationStore(session)),
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ConversationResponse)
def create_conversation(
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationResponse:
    conversation = service.create_conversation()
    return ConversationResponse(
        id=conversation.id,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    service: ConversationService = Depends(get_conversation_service),
) -> list[ConversationResponse]:
    return [
        ConversationResponse(
            id=conversation.id,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )
        for conversation in service.list_conversations()
    ]


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: int,
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationDetailResponse:
    conversation = service.get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    messages = service.list_messages(conversation_id)
    return ConversationDetailResponse(
        id=conversation.id,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[_to_message_response(message) for message in messages],
    )


@router.post(
    "/{conversation_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=MessageSubmissionResponse,
)
def submit_message(
    conversation_id: int,
    payload: MessageRequest,
    service: ConversationService = Depends(get_conversation_service),
) -> MessageSubmissionResponse:
    try:
        submission = service.submit_message(conversation_id, payload.content)
    except ConversationNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from error
    except AnswerGenerationError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate a grounded answer at this time.",
        ) from error
    except ContextResolutionError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to process your message at this time.",
        ) from error

    return MessageSubmissionResponse(
        user_message=_to_message_response(submission.user_message),
        assistant_message=_to_message_response(
            submission.assistant_message,
            insufficient_information=submission.insufficient_information,
        ),
        escalation=(
            EscalationSummary(
                ticket_id=submission.escalation.ticket_id,
                status=submission.escalation.status,
                reason=submission.escalation.reason,
            )
            if submission.escalation is not None
            else None
        ),
    )


def _to_message_response(
    message: Message,
    *,
    insufficient_information: bool | None = None,
) -> MessageResponse:
    sources = (
        [
            AnswerSource(
                citation_id=source["citation_id"],
                source=source["source"],
                chunk_index=source["chunk_index"],
            )
            for source in message.sources
        ]
        if message.sources
        else None
    )
    return MessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        created_at=message.created_at,
        sources=sources,
        insufficient_information=insufficient_information,
    )
