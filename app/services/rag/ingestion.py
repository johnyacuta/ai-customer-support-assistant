import logging
from dataclasses import dataclass
from pathlib import Path

from app.services.ai.base import AIProvider
from app.services.rag.service import DocumentChunk
from app.services.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)
SUPPORTED_SUFFIXES = {".md", ".txt"}


@dataclass(frozen=True)
class KnowledgeDocument:
    source: str
    filename: str
    content: str


@dataclass(frozen=True)
class IngestionIssue:
    source: str
    message: str


@dataclass(frozen=True)
class DocumentLoadResult:
    documents_discovered: int
    documents: tuple[KnowledgeDocument, ...]
    empty_documents: tuple[KnowledgeDocument, ...]
    documents_skipped: int
    errors: tuple[IngestionIssue, ...]


@dataclass(frozen=True)
class IngestionSummary:
    documents_discovered: int
    documents_processed: int
    chunks_generated: int
    chunks_stored: int
    documents_skipped: int
    errors: tuple[IngestionIssue, ...]


def load_documents(directory: str | Path) -> DocumentLoadResult:
    root = Path(directory)
    if not root.is_dir():
        raise FileNotFoundError(f"Knowledge base directory does not exist: {root}")

    paths = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    documents: list[KnowledgeDocument] = []
    empty_documents: list[KnowledgeDocument] = []
    errors: list[IngestionIssue] = []

    for path in paths:
        source = path.relative_to(root).as_posix()
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            issue = IngestionIssue(
                source=source,
                message=f"{type(error).__name__}: {error}",
            )
            logger.exception(
                "Could not read knowledge-base document",
                extra={"source": source},
            )
            errors.append(issue)
            continue
        document = KnowledgeDocument(
            source=source,
            filename=path.name,
            content=content,
        )
        if content.strip():
            documents.append(document)
        else:
            empty_documents.append(document)

    return DocumentLoadResult(
        documents_discovered=len(paths),
        documents=tuple(documents),
        empty_documents=tuple(empty_documents),
        documents_skipped=len(errors) + len(empty_documents),
        errors=tuple(errors),
    )


def split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")
    if not text.strip():
        return []

    step = chunk_size - chunk_overlap
    chunks: list[str] = []
    for start in range(0, len(text), step):
        chunk = text[start : start + chunk_size]
        if chunk.strip():
            chunks.append(chunk)
        if start + chunk_size >= len(text):
            break
    return chunks


class IngestionService:
    def __init__(
        self,
        provider: AIProvider,
        vector_store: VectorStore,
        knowledge_base_directory: str | Path,
        chunk_size: int = 800,
        chunk_overlap: int = 100,
    ) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be greater than zero")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")
        self._provider = provider
        self._vector_store = vector_store
        self._knowledge_base_directory = knowledge_base_directory
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    def ingest(self) -> IngestionSummary:
        loaded = load_documents(self._knowledge_base_directory)
        errors = list(loaded.errors)
        documents_skipped = loaded.documents_skipped
        documents_processed = 0
        chunks_generated = 0
        chunks_stored = 0

        for document in loaded.empty_documents:
            try:
                self._vector_store.replace_source_chunks(document.source, [], [])
            except Exception as error:
                self._record_error(errors, document.source, error)

        for document in loaded.documents:
            chunk_texts = split_text(
                document.content,
                self._chunk_size,
                self._chunk_overlap,
            )
            chunks = [
                DocumentChunk(
                    id=f"{document.source}::{chunk_index}",
                    content=content,
                    metadata={
                        "source": document.source,
                        "chunk_index": chunk_index,
                        "filename": document.filename,
                    },
                )
                for chunk_index, content in enumerate(chunk_texts)
            ]
            chunks_generated += len(chunks)

            try:
                embeddings = self._provider.generate_embeddings(
                    [chunk.content for chunk in chunks]
                )
                if len(embeddings) != len(chunks):
                    raise ValueError("The provider must return one embedding per chunk")
                self._vector_store.replace_source_chunks(
                    document.source,
                    chunks,
                    embeddings,
                )
            except Exception as error:
                documents_skipped += 1
                self._record_error(errors, document.source, error)
                continue

            documents_processed += 1
            chunks_stored += len(chunks)

        return IngestionSummary(
            documents_discovered=loaded.documents_discovered,
            documents_processed=documents_processed,
            chunks_generated=chunks_generated,
            chunks_stored=chunks_stored,
            documents_skipped=documents_skipped,
            errors=tuple(errors),
        )

    @staticmethod
    def _record_error(
        errors: list[IngestionIssue],
        source: str,
        error: Exception,
    ) -> None:
        logger.exception(
            "Could not ingest knowledge-base document",
            extra={"source": source, "error_type": type(error).__name__},
        )
        errors.append(
            IngestionIssue(
                source=source,
                message=f"{type(error).__name__}: {error}",
            )
        )
