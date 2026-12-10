from dataclasses import dataclass

from app.database.conversations import ConversationStore
from app.database.models import Conversation, Message
from app.services.context_resolution import ContextResolver
from app.services.escalation import EscalationService
from app.services.rag.answer import AnswerService


@dataclass(frozen=True)
class MessageSubmission:
    user_message: Message
    assistant_message: Message
    insufficient_information: bool
    escalation: "EscalationSummary | None"


@dataclass(frozen=True)
class EscalationSummary:
    ticket_id: int
    status: str
    reason: str


class ConversationService:
    def __init__(
        self,
        store: ConversationStore,
        answer_service: AnswerService,
        context_resolver: ContextResolver,
        history_limit: int,
        escalation_service: EscalationService,
    ) -> None:
        if history_limit < 1:
            raise ValueError("history_limit must be greater than zero")
        self._store = store
        self._answer_service = answer_service
        self._context_resolver = context_resolver
        self._history_limit = history_limit
        self._escalation_service = escalation_service

    def create_conversation(self) -> Conversation:
        return self._store.create_conversation()

    def list_conversations(self) -> list[Conversation]:
        return self._store.list_conversations()

    def get_conversation(self, conversation_id: int) -> Conversation | None:
        return self._store.get_conversation(conversation_id)

    def list_messages(self, conversation_id: int) -> list[Message]:
        return self._store.list_messages(conversation_id)

    def submit_message(
        self,
        conversation_id: int,
        content: str,
    ) -> MessageSubmission:
        history = self._store.list_messages(conversation_id)[-self._history_limit :]
        user_message = self._store.save_message(
            conversation_id,
            "user",
            content,
        )
        resolution = self._context_resolver.resolve(content, history)
        if resolution.kind == "clarification":
            assistant_message = self._store.save_message(
                conversation_id,
                "assistant",
                resolution.text,
            )
            return MessageSubmission(
                user_message=user_message,
                assistant_message=assistant_message,
                insufficient_information=False,
                escalation=None,
            )

        answer = self._answer_service.answer(resolution.text)
        escalation = None
        if answer.insufficient_information:
            ticket = self._escalation_service.create_ticket(
                conversation_id,
                "insufficient_information",
                content,
            )
            escalation = EscalationSummary(
                ticket_id=ticket.id,
                status=ticket.status,
                reason=ticket.reason,
            )

        assistant_message = self._store.save_message(
            conversation_id,
            "assistant",
            answer.answer,
            sources=[
                {
                    "citation_id": source.citation_id,
                    "source": source.source,
                    "chunk_index": source.chunk_index,
                }
                for source in answer.sources
            ],
        )
        return MessageSubmission(
            user_message=user_message,
            assistant_message=assistant_message,
            insufficient_information=answer.insufficient_information,
            escalation=escalation,
        )
