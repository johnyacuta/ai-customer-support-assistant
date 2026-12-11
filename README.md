# AI Customer Support Assistant

An MVP customer-support assistant that uses retrieval-augmented generation (RAG) to answer questions from a local knowledge base. It persists conversations and messages, resolves contextual follow-ups, cites supporting documentation, and creates application-managed escalation tickets when support cannot be resolved from the available evidence.

**Status:** Implemented MVP with local FastAPI, Docker Compose, Kind, Helm, conversation context, and human escalation.

## Features

- Ingests Markdown and text knowledge-base documents.
- Retrieves relevant chunks with ChromaDB and explicit Ollama embeddings.
- Generates grounded answers with source citations.
- Returns an insufficient-information response when retrieval evidence is inadequate.
- Persists conversations, messages, citations, and escalation tickets in SQLite.
- Resolves follow-up references using recent conversation history without treating history as factual evidence.
- Supports automatic and customer-requested escalation with ticket status tracking.
- Runs in Docker Compose and a local Kind cluster through Helm.

## Technology Stack

| Area | Technology | Purpose |
|---|---|---|
| Language/API | Python, FastAPI | Application and HTTP API |
| Validation/settings | Pydantic, Pydantic Settings | Request schemas and environment configuration |
| Persistence | SQLAlchemy, SQLite | Conversations, messages, and tickets |
| Vector search | ChromaDB | Persistent embedded knowledge retrieval |
| AI runtime | Ollama | Embeddings and text generation |
| Packaging | Docker, Docker Compose | Reproducible local API runtime |
| Kubernetes | Kind, Helm | Local Kubernetes deployment |
| Tests | pytest | Unit and API regression coverage |

## Architecture

```mermaid
flowchart LR
    Client --> API[FastAPI]
    API --> Conversation[Conversation Service]
    API --> Ask[Stateless Ask]
    Conversation --> Resolver[Context Resolver]
    Conversation --> Answer[Answer Service]
    Ask --> Answer
    Answer --> Retrieval[RAG Retrieval]
    Retrieval --> Chroma[(ChromaDB)]
    Answer --> Ollama[Ollama]
    Conversation --> SQLite[(SQLite)]
    Conversation --> Escalation[Escalation Service]
    Escalation --> SQLite
    Ingestion[Ingestion CLI] --> Chroma
    Ingestion --> Ollama
```

The API coordinates retrieval, answer generation, conversation persistence, and escalation. The knowledge base remains the factual authority; conversation history is used only to interpret intent. See [architecture.md](./docs/architecture.md) for component and data-flow details.

## Key Workflows

**Knowledge-grounded response:** Customer question → semantic retrieval → relevant chunks → Ollama response → source citations.

**Conversation management:** Messages and citations are persisted. Recent history helps resolve follow-up references, but it is never used as a factual source.

**Human escalation:** An insufficient-information answer creates or reuses an unresolved ticket. Customers can also request human assistance explicitly. Ticket status can be tracked through the API.

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Application information |
| `GET` | `/health` | Process health |
| `GET` | `/ready` | SQLite and ChromaDB readiness |
| `POST` | `/ask` | Stateless grounded question |
| `POST` | `/conversations` | Create a conversation |
| `GET` | `/conversations` | List conversations |
| `GET` | `/conversations/{conversation_id}` | Retrieve conversation messages |
| `POST` | `/conversations/{conversation_id}/messages` | Submit a message and receive a persisted answer |
| `POST` | `/conversations/{conversation_id}/escalations` | Request human support |
| `GET` | `/escalations` | List tickets, optionally filtered by status |
| `GET` | `/escalations/{ticket_id}` | Retrieve a ticket |
| `PATCH` | `/escalations/{ticket_id}` | Update ticket status |

Interactive API documentation is available at `/docs` when the application is running.

## Quick Start

Prerequisites:

- Python 3.11-3.14
- [uv](https://docs.astral.sh/uv/)
- Ollama with `nomic-embed-text` and `llama3.2:3b`

```bash
cp .env.example .env
uv sync
ollama pull nomic-embed-text
ollama pull llama3.2:3b
uv run python -m app.scripts.ingest
uv run fastapi dev app/main.py
```

Verify the application:

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/ready
```

For the complete Docker, Kind, Helm, persistence, and end-to-end demonstration, follow [docs/demo.md](./docs/demo.md).

## Testing

```bash
uv run pytest
```

The current suite contains 150 tests and passes without requiring a running Ollama instance.

## Kubernetes Deployment

The application has been validated locally with Docker, Kind, and Helm. The chart deploys one API replica, a ClusterIP Service, a `ReadWriteOnce` PVC, a ConfigMap, ingestion init container, and health probes.

This is a verified local Kind deployment, not an Azure or AKS deployment. See [docs/demo.md](./docs/demo.md) and the [Helm chart README](./helm/ai-customer-support-assistant/README.md).

## Documentation

- [Product Requirements Document](./docs/PRD.md)
- [Architecture and data flows](./docs/architecture.md)
- [Design decisions and security](./docs/design-decisions.md)
- [End-to-End Demo](./docs/demo.md)
- [Submission checklist](./docs/submission-checklist.md)
- [Execution evidence](./docs/evidence/execution-summary.md)
- [Limitations and future work](./docs/limitations-and-future-work.md)
- [Helm chart documentation](./helm/ai-customer-support-assistant/README.md)
