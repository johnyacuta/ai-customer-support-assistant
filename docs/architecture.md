# Architecture

## Current architecture

```mermaid
flowchart LR
    Client[API Client] --> API[FastAPI]
    API --> Health[Health and Readiness]
    API --> Conversation[Conversation Service]
    API --> Ask[Stateless Ask Service]
    API --> EscalationAPI[Escalation API]
    Conversation --> Resolver[Context Resolver]
    Resolver --> Provider[AI Provider]
    Conversation --> Answer[Answer Service]
    Ask --> Answer
    Answer --> Retrieval[RAG Retrieval]
    Retrieval --> Chroma[(Embedded ChromaDB)]
    Answer --> Provider
    Conversation --> SQLite[(SQLite)]
    Conversation --> Escalation[Escalation Service]
    Escalation --> SQLite
    Provider --> Ollama[Host Ollama]
    Ingest[Ingestion CLI] --> Chroma
    Ingest --> Provider
    EscalationAPI --> Escalation
    Docker[Docker Image] --> API
    Helm[Helm Chart] --> K8s[Kubernetes Deployment]
    K8s --> Docker
    K8s --> PVC[(PersistentVolumeClaim)]
    PVC --> SQLite
    PVC --> Chroma
    Init[Ingestion Init Container] --> Ingest
    K8s --> Init
```

## Responsibilities

- **FastAPI:** HTTP validation, routing, dependency injection, health/readiness, and error mapping.
- **Conversation service:** Persists original messages, resolves follow-up intent, invokes answer generation, and creates automatic escalation when appropriate.
- **Context resolver:** Converts ambiguous follow-ups into standalone questions or clarification responses using recent messages as intent context only.
- **Answer service:** Retrieves knowledge, filters by distance, constructs grounded prompts, generates answers, and validates citations.
- **AI provider:** Separates application logic from Ollama generation and embedding calls.
- **SQLite:** Stores conversations, messages, and escalation tickets.
- **ChromaDB:** Stores document chunks, embeddings, and source metadata.
- **Escalation service:** Applies duplicate prevention and ticket status rules.
- **Docker image:** Packages the application, runtime dependencies, and knowledge-base source files without Ollama or model weights.
- **Helm deployment:** Provides ConfigMap, Deployment, init container, Service, PVC, probes, and non-root security settings for local Kind.

## Local deployment

Docker Compose runs the API as one container with a named volume for `/app/data`. The Helm chart deploys the same image to Kind with one replica, a ConfigMap, a `ReadWriteOnce` PVC, an ingestion init container, a ClusterIP Service, and health probes.

The chart's init container runs `uv run --no-sync python -m app.scripts.ingest` before the API container starts. It re-runs on pod recreation.

The Docker image and Helm chart are deployment artifacts, not application behavior changes. The chart uses one replica because SQLite and embedded ChromaDB are local single-instance stores.

## Persistence boundary

SQLite and embedded ChromaDB share `/app/data` in the local MVP. This is appropriate for one replica but not for horizontally scaled replicas.
