from fastapi import APIRouter, HTTPException, Request, status

from app.models.schemas import AnswerSource, AskRequest, AskResponse
from app.services.rag.answer import AnswerGenerationError, AnswerService

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
def ask(request: Request, payload: AskRequest) -> AskResponse:
    answer_service: AnswerService = request.app.state.answer_service
    try:
        result = answer_service.answer(payload.question)
    except AnswerGenerationError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate a grounded answer at this time.",
        ) from error

    return AskResponse(
        answer=result.answer,
        sources=[
            AnswerSource(
                citation_id=source.citation_id,
                source=source.source,
                chunk_index=source.chunk_index,
            )
            for source in result.sources
        ],
        insufficient_information=result.insufficient_information,
    )
