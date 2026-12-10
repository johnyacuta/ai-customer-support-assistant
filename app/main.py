import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from app.api.routers import ask, conversations, escalations, health, info
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.database.connection import (
    create_database_engine,
    create_session_factory,
)
from app.database.models import Base
from app.services.ai.base import AIProvider
from app.services.ai.ollama import OllamaProvider
from app.services.context_resolution import ContextResolver, OllamaContextResolver
from app.services.rag.answer import AnswerService
from app.services.rag.service import RAGService
from app.services.rag.vector_store import ChromaVectorStore, VectorStore

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    database_engine: Engine | None = None,
    vector_store: VectorStore | None = None,
    ai_provider: AIProvider | None = None,
    answer_service: AnswerService | None = None,
    context_resolver: ContextResolver | None = None,
) -> FastAPI:
    configure_logging()
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        engine = (
            database_engine
            if database_engine is not None
            else create_database_engine(resolved_settings.database_url)
        )
        active_vector_store: VectorStore | None = None
        try:
            Base.metadata.create_all(bind=engine)
            application.state.settings = resolved_settings
            application.state.engine = engine
            application.state.session_factory = create_session_factory(engine)
            active_vector_store = (
                vector_store
                if vector_store is not None
                else ChromaVectorStore(
                    persist_directory=resolved_settings.chroma_persist_directory,
                    collection_name=resolved_settings.chroma_collection_name,
                )
            )
            application.state.vector_store = active_vector_store
            active_ai_provider = (
                ai_provider
                if ai_provider is not None
                else OllamaProvider(
                    base_url=resolved_settings.ollama_base_url,
                    generation_model=resolved_settings.llm_model,
                    embedding_model=resolved_settings.embedding_model,
                )
            )
            application.state.ai_provider = active_ai_provider
            application.state.rag_service = RAGService(
                active_ai_provider,
                active_vector_store,
                default_top_k=resolved_settings.retrieval_top_k,
            )
            application.state.answer_service = (
                answer_service
                if answer_service is not None
                else AnswerService(
                    active_ai_provider,
                    application.state.rag_service,
                    max_retrieval_distance=resolved_settings.max_retrieval_distance,
                )
            )
            application.state.context_resolver = (
                context_resolver
                if context_resolver is not None
                else OllamaContextResolver(
                    active_ai_provider,
                    history_limit=resolved_settings.conversation_history_limit,
                )
            )
            yield
        finally:
            if active_vector_store is not None:
                active_vector_store.close()
            if database_engine is None:
                engine.dispose()

    application = FastAPI(title=resolved_settings.app_name, lifespan=lifespan)
    application.include_router(info.router)
    application.include_router(health.router)
    application.include_router(ask.router)
    application.include_router(conversations.router)
    application.include_router(escalations.router)

    @application.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exception: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled application error",
            extra={
                "path": request.url.path,
                "error_type": type(exception).__name__,
            },
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    return application


app = create_app()
