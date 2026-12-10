import sys

from app.core.config import get_settings
from app.services.ai.ollama import OllamaProvider
from app.services.rag.ingestion import IngestionService, IngestionSummary
from app.services.rag.vector_store import ChromaVectorStore


def print_summary(summary: IngestionSummary) -> None:
    print(f"Documents discovered: {summary.documents_discovered}")
    print(f"Documents processed: {summary.documents_processed}")
    print(f"Chunks generated: {summary.chunks_generated}")
    print(f"Chunks stored: {summary.chunks_stored}")
    print(f"Documents skipped: {summary.documents_skipped}")
    print(f"Errors: {len(summary.errors)}")
    for error in summary.errors:
        print(f"Error [{error.source}]: {error.message}", file=sys.stderr)


def main() -> int:
    settings = get_settings()
    vector_store: ChromaVectorStore | None = None
    try:
        vector_store = ChromaVectorStore(
            persist_directory=settings.chroma_persist_directory,
            collection_name=settings.chroma_collection_name,
        )
        provider = OllamaProvider(
            base_url=settings.ollama_base_url,
            generation_model=settings.llm_model,
            embedding_model=settings.embedding_model,
        )
        summary = IngestionService(
            provider=provider,
            vector_store=vector_store,
            knowledge_base_directory=settings.knowledge_base_directory,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        ).ingest()
        print_summary(summary)
        return 1 if summary.errors else 0
    except Exception as error:
        print(f"Ingestion failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    finally:
        if vector_store is not None:
            vector_store.close()


if __name__ == "__main__":
    raise SystemExit(main())
