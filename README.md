# AI Customer Support Assistant

An AI-powered customer support assistant prototype built as a technical take-home assessment. The intended application answers questions using a small knowledge base, preserves conversation context, cites supporting sources, and escalates unresolved issues to a human support workflow.

> **Project status: Implemented MVP through Docker, Kind, Helm, conversation context, and human escalation**
>
> The implemented MVP includes document ingestion, RAG retrieval, grounded answers with citations, conversation history, contextual follow-ups, SQLite persistence, application-managed escalation tickets, Docker Compose, and a local Kind/Helm deployment.

## Assignment deliverables

- [Product Requirements Document](./docs/PRD.md)
- [Architecture diagram and component responsibilities](./docs/architecture.md)
- [Design decisions and security considerations](./docs/design-decisions.md)
- [Execution evidence](./docs/evidence/execution-summary.md)
- [Reproducible demo walkthrough](./docs/demo.md)
- [Submission checklist](./docs/submission-checklist.md)
- [Limitations and future work](./docs/limitations-and-future-work.md)
- [Helm chart documentation](./helm/ai-customer-support-assistant/README.md)

### End-to-End Demo

For a complete walkthrough of deploying the application locally to Kubernetes using Kind, see the [End-to-End Demo Guide](./docs/demo.md).

The guide covers environment prerequisites, Ollama setup, Docker image building, Helm deployment, API testing, conversation and escalation workflows, persistence verification, and cleanup.

The README provides the project overview, architecture, quick setup, and navigation. The demo guide provides the step-by-step reproduction instructions for reviewers.

## Assessment goals

The assessment asks for a working prototype that can:

- Load or connect to a sample knowledge base, such as FAQs or product documentation.
- Accept support questions through a chat UI or API.
- Retrieve relevant knowledge and generate answers with supporting references.
- Maintain context across follow-up questions while keeping user sessions separate.
- Escalate unresolved questions by creating a support request or human handoff summary.
- Record conversation history and status for support-engineer review.

The assessment also asks for an Azure Kubernetes deployment approach, Infrastructure as Code where practical, setup and cleanup instructions, a short PRD, an architecture diagram, design notes, and evidence of a successful run.

## MVP scope

The MVP will prioritize a small, understandable end-to-end support workflow over a large production platform.

### Planned user experience

1. A user submits a support question.
2. The application retrieves relevant passages from the sample knowledge base.
3. The application sends the question, retrieved passages, and relevant conversation history to a language model.
4. The assistant responds using the retrieved material and identifies its supporting sources.
5. If the available material does not support a reliable answer, the assistant acknowledges uncertainty and offers escalation.
6. An escalation creates a support ticket or handoff record containing the conversation context.
7. Conversation messages and ticket status are persisted for later review.

### MVP principles

- Keep the application as a modular monolith rather than splitting it into microservices.
- Prefer direct integrations over introducing a large AI orchestration framework.
- Ground responses in retrieved knowledge and avoid inventing product facts.
- Keep AI-provider integration replaceable.
- Run the development environment locally without requiring an Azure subscription.
- Document the differences between the local Kubernetes demonstration and a future AKS deployment.

## Technology stack

| Area | Technology | Responsibility |
|---|---|---|
| Language and API | Python, FastAPI | HTTP API and application orchestration |
| Package management | uv | Python dependencies and environment |
| Local LLM runtime | Ollama | Local model inference |
| Initial generation model | `llama3.2:3b` | Draft grounded support responses |
| Embedding model | `nomic-embed-text` | Convert knowledge and queries into vectors |
| Vector store | ChromaDB, persistent local mode | Store and retrieve knowledge chunks |
| Application database | SQLite | Persist conversations, messages, and tickets |
| ORM | SQLAlchemy | Relational database access |
| Validation/settings | Pydantic and Pydantic Settings | Request schemas and configuration |
| Tests | pytest | Unit and API tests |
| Containerization | Docker | Package the application and supporting services |
| Local Kubernetes | Kind | Run and demonstrate Kubernetes workloads locally |
| Infrastructure as Code | Terraform with AzureRM provider | Future Azure deployment design |
| CI | GitHub Actions | Run automated checks and tests |

The stack is the implemented MVP choice.

## Architecture

The application is a single FastAPI service with clearly separated modules.

```text
                     User / Chat Client
                             |
                             v
                       FastAPI API
                             |
             +---------------+----------------+
             |               |                |
             v               v                v
       Conversation       RAG Service     Escalation
         Service              |             Service
             |                |                |
             v                v                v
          SQLite           ChromaDB          SQLite
                              |
                              v
                       Embedding Model
                           (Ollama)

       RAG Service ----------------------> LLM Provider
                                              |
                                            Ollama
```

### Main components

- **API layer:** Exposes chat, conversation, ticket, health, and readiness endpoints.
- **Conversation service:** Loads and stores conversation messages and maintains session separation.
- **RAG service:** Coordinates document ingestion, retrieval, and assembly of grounded context.
- **Vector store:** Persists document chunks, embeddings, and source metadata in ChromaDB.
- **AI provider:** Provides generation and embedding capabilities through a provider boundary.
- **Escalation service:** Creates a support request when the assistant cannot resolve a question.
- **Relational database:** Stores conversation, message, and ticket records.

This is a logical architecture, not a commitment to deploy every component as a separate service or container.

## AI and retrieval approach

The MVP will use Retrieval-Augmented Generation (RAG):

1. Load a small set of sample support documents.
2. Split documents into chunks while retaining source metadata.
3. Generate embeddings with Ollama using `nomic-embed-text`.
4. Store chunks and embeddings in persistent local ChromaDB storage.
5. Embed an incoming question and retrieve relevant chunks.
6. Provide the retrieved context and relevant conversation history to the generation model.
7. Return an answer with references to the source documents.

The assistant should be instructed to answer only when the supplied knowledge supports the response. If relevant evidence is missing or insufficient, it should state that clearly rather than guessing.

A retrieval similarity score is a useful signal, but it is not proof that an answer is correct. The implementation should combine retrieval checks with instructions to the model to identify insufficient evidence. Any threshold will be configurable and treated as an MVP heuristic.

### Provider portability

Ollama is the initial provider because it allows local inference without relying on a paid hosted LLM API.

The application should depend on a small provider interface rather than Ollama-specific calls throughout the business logic. The intended capabilities are:

- Generate a response from instructions, context, and a question.
- Generate embeddings for text.

Potential future providers include OpenAI and Azure OpenAI. Only Ollama is implemented in the MVP.

Changing embedding models or providers may require regenerating and re-indexing the knowledge-base embeddings. Embedding compatibility must not be assumed.

## Data and persistence

### SQLite

SQLite is used for application records:

- **Conversation:** session identifier, optional user identifier, status, and timestamps.
- **Message:** conversation identifier, role, content, and timestamp.
- **Support ticket:** conversation identifier, status, escalation reason, and timestamps.

SQLite is appropriate for a small, single-instance prototype. It is not the proposed final choice for a horizontally scaled production deployment.

### ChromaDB

ChromaDB will run in local persistent/embedded mode initially. It stores knowledge chunks, their embeddings, and metadata used to identify the source.

ChromaDB data and SQLite data should use separate storage locations and separate persistence configuration.

For Kubernetes, persistent storage must be mounted for any data that needs to survive pod replacement. The initial local demonstration should use a single application replica; embedded ChromaDB and local SQLite are not intended as a multi-replica shared-storage architecture.

## API surface

The implemented API surface includes:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Basic application information |
| `GET` | `/health` | Process/application health |
| `GET` | `/ready` | Readiness of required dependencies |
| `POST` | `/ask` | Submit a stateless question and receive a grounded answer |
| `POST` | `/conversations` | Create a conversation |
| `GET` | `/conversations` | List conversations |
| `GET` | `/conversations/{conversation_id}` | Retrieve conversation history |
| `POST` | `/conversations/{conversation_id}/messages` | Submit a message and persist the answer |
| `POST` | `/conversations/{conversation_id}/escalations` | Explicitly request human support |
| `GET` | `/escalations` | List tickets, optionally filtered by status |
| `GET` | `/escalations/{ticket_id}` | Retrieve a ticket |
| `PATCH` | `/escalations/{ticket_id}` | Update ticket status |

Conversation messages are associated with a persisted conversation. Production-grade authentication and authorization are outside the MVP scope.

## Configuration

Configuration should be supplied through environment variables rather than hardcoded environment-specific values.

The checked-in `.env.example` contains:

```dotenv
APP_NAME=AI Customer Support Assistant
APP_ENV=development

DATABASE_URL=sqlite:///./data/app.db

LLM_PROVIDER=ollama
LLM_MODEL=llama3.2:3b
OLLAMA_BASE_URL=http://localhost:11434
EMBEDDING_MODEL=nomic-embed-text

CHROMA_PERSIST_DIRECTORY=./data/chroma
CHROMA_COLLECTION_NAME=knowledge_base
KNOWLEDGE_BASE_DIRECTORY=./knowledge_base
CHUNK_SIZE=800
CHUNK_OVERLAP=100
RETRIEVAL_TOP_K=5
```

These are the implemented development defaults. The Ollama URL will need to change depending on where the API and Ollama run. For example, containers in the same Kubernetes namespace can communicate through a Kubernetes Service name.

Do not commit real credentials, tokens, or secrets. A real `.env` file should be excluded from version control.

## Local development

### Prerequisites

Current prerequisites:

- Python 3.11 through 3.14.
- [uv](https://docs.astral.sh/uv/)

Install [Ollama](https://ollama.com/) and pull the embedding model before running ingestion. The generation model is needed in a later phase. Docker, Kind, and kubectl are for later phases.

### Initial setup

The initial setup flow is:

1. Install Python 3.11 through 3.14 and [uv](https://docs.astral.sh/uv/). The upper bound reflects the available ChromaDB `onnxruntime` wheels.
2. Copy `.env.example` to `.env` and review local settings.
3. Run `uv sync` to install the application and development dependencies.
4. Start the API with `uv run fastapi dev app/main.py`.
5. Add support documents under `knowledge_base/` and run `uv run python -m app.scripts.ingest`.
6. Run tests with `uv run pytest`.

The SQLite schema is initialized with SQLAlchemy `create_all` when the application starts. ChromaDB uses its persistent embedded client and creates the configured collection. The database and vector-store directories are local runtime data and are excluded from version control.

### Resetting local persistence

The project currently uses `create_all` without schema migrations. A database created before the `messages.sources` column was added will not be altered automatically, so the column will be unavailable until the local database is recreated.

For development data that can be discarded, stop the application and reset the default SQLite database:

```bash
rm -f ./data/app.db
```

Restart the application to recreate the schema. Back up any conversation data you need to retain first. If `DATABASE_URL` points to a different SQLite file, remove that configured file instead. This reset procedure is intentionally local-only; Alembic or another migration tool will be introduced when schema evolution requires it.

The Ollama embedding model is only needed for ingestion; it is not required to start the API or pass the test suite.

```bash
ollama pull nomic-embed-text
```

## Docker

The FastAPI application can run in Docker while Ollama continues to run natively on the Windows host.

### Prerequisites

- Docker Desktop installed and running.
- Ollama installed and running on the Windows host.
- The required Ollama models downloaded:

```bash
ollama pull nomic-embed-text
ollama pull llama3.2:3b
```

The API image does not contain Ollama or model weights.

### Build and start

From the repository root:

```bash
docker compose build
docker compose up -d
```

Compose maps host port `8000` to the API container and configures `OLLAMA_BASE_URL=http://host.docker.internal:11434`.

Before using AI endpoints, ingest the knowledge-base documents:

```bash
docker compose exec api uv run --no-sync python -m app.scripts.ingest
```

### Verify

Check container status and logs:

```bash
docker compose ps
docker compose logs --tail=100 api
```

Verify the application endpoints:

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/ready
```

Open the API documentation at `http://127.0.0.1:8000/docs`.

Test a grounded request:

```bash
curl -sS -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"How do I reset my password?"}'
```

Stop the application without deleting persisted data:

```bash
docker compose down
```

### Persistence

The `app-data` named volume is mounted at `/app/data`. It contains:

- SQLite data at `/app/data/app.db`.
- Persistent embedded ChromaDB data at `/app/data/chroma`.

Stopping or recreating the container does not delete the named volume. The knowledge-base source files remain separate in `/app/knowledge_base`.

To intentionally reset all local application data:

```bash
docker compose down --volumes
```

The next `docker compose up` recreates an empty database and ChromaDB store.

### Architecture

- FastAPI and Uvicorn run inside the API container.
- SQLite and embedded ChromaDB run inside the same application process.
- Ollama runs separately on the Windows host.
- The container communicates with Ollama over HTTP through `host.docker.internal`.
- Model weights are stored on the host and are not included in the API image.

## Helm and Kind

The local Kubernetes deployment is defined in [helm/ai-customer-support-assistant/](./helm/ai-customer-support-assistant/). It is a local demonstration, not a production-ready cloud deployment.

### Prerequisites

- Docker Desktop running.
- Kind, kubectl, and Helm installed.
- Ollama running natively on the Windows host.
- `nomic-embed-text` and `llama3.2:3b` available in Ollama.

The chart uses the existing image `ai-customer-support-assistant-api:latest` with `imagePullPolicy: IfNotPresent`. It does not use a container registry.

### Create or reuse the cluster

Create a cluster if one does not already exist:

```bash
kind create cluster --name ai-customer-support
```

Reuse it later with:

```bash
kubectl config use-context kind-ai-customer-support
```

Build and load the API image:

```bash
docker build -t ai-customer-support-assistant-api:latest .
kind load docker-image ai-customer-support-assistant-api:latest \
  --name ai-customer-support
```

### Configure Ollama connectivity

The chart defaults to:

```yaml
ollamaBaseUrl: http://host.docker.internal:11434
```

This hostname resolved from a Kind pod and an actual request to `/api/tags` succeeded in the validated local environment. No Ollama listen-address change or Windows Firewall rule was required for this setup. Override `config.ollamaBaseUrl` if your host networking uses a different reachable address.

### Install or upgrade

```bash
kubectl create namespace ai-customer-support --dry-run=client -o yaml |
  kubectl apply -f -

helm upgrade --install ai-customer-support \
  ./helm/ai-customer-support-assistant \
  --namespace ai-customer-support \
  --set image.repository=ai-customer-support-assistant-api \
  --set image.tag=latest \
  --set image.pullPolicy=IfNotPresent \
  --wait \
  --timeout=10m
```

The chart deploys one API replica because SQLite and embedded ChromaDB persistence are not designed for multiple replicas sharing the same `ReadWriteOnce` volume. The chart includes:

- A `Deployment` with API and init containers.
- A `ClusterIP` Service on port `8000`.
- A `PersistentVolumeClaim` using the cluster default StorageClass.
- A `ConfigMap` containing non-sensitive application settings.
- Liveness and readiness probes for `/health` and `/ready`.
- Non-root security context using UID/GID `10001`.

The init container runs:

```bash
uv run --no-sync python -m app.scripts.ingest
```

It mounts the same `/app/data` volume as the API container and completes before the API starts. It runs again whenever a pod is recreated. The current ingestion process re-embeds unchanged documents, which is acceptable for this local MVP but not an ideal production initialization strategy.

### Access and validate

Forward the Service:

```bash
kubectl -n ai-customer-support port-forward \
  service/ai-customer-support-ai-customer-support-assistant \
  8000:8000
```

In another terminal:

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/ready
curl -sS -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"How do I reset my password?"}'
```

Inspect resources and logs:

```bash
kubectl -n ai-customer-support get pods,pvc,svc,deployment
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c ingest-knowledge-base
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c api
kubectl -n ai-customer-support describe pod \
  -l app.kubernetes.io/name=ai-customer-support-assistant
```

### Persistence and cleanup

The PVC preserves SQLite and ChromaDB across pod recreation. Delete the API pod to test recreation:

```bash
kubectl -n ai-customer-support delete pod \
  -l app.kubernetes.io/name=ai-customer-support-assistant
```

Uninstall the release while retaining persistent data:

```bash
helm uninstall ai-customer-support --namespace ai-customer-support
```

Delete the PVC intentionally to reset application data:

```bash
kubectl -n ai-customer-support delete pvc \
  ai-customer-support-ai-customer-support-assistant-data
```

Delete the local cluster when no longer needed:

```bash
kind delete cluster --name ai-customer-support
```

## Testing

The project uses pytest. Coverage includes:

- Application startup and API endpoint behavior.
- Configuration loading, database initialization, and model persistence.
- Document loading, chunking, error handling, and repeatable ingestion behavior.
- Chroma persistence and source-chunk replacement.
- RAG service boundaries and Ollama adapter behavior using mocks.

Tests do not require a running Ollama instance or hosted model API.

Embedding generation is explicit through the configured AI provider; ChromaDB is not configured to generate embeddings itself. Changing the embedding provider or model requires re-indexing the knowledge base.

## Phase 2A document ingestion

The ingestion command recursively reads UTF-8 Markdown (`.md`) and plain-text (`.txt`) files from `KNOWLEDGE_BASE_DIRECTORY` (default `knowledge_base/`). Unsupported file types are ignored; empty files are skipped. The tracked `knowledge_base/` directory is a placeholder for your own support material.

For example:

```text
knowledge_base/
├── account_access.md
└── billing/
    └── billing_faq.txt
```

Documents are split by character count using `CHUNK_SIZE=800` and `CHUNK_OVERLAP=100` by default. Each stored chunk has a deterministic ID based on its relative source path and index, plus `source`, `chunk_index`, and `filename` metadata. Embeddings are generated in batches per document through the configured Ollama provider, then passed explicitly to the existing persistent Chroma collection (`CHROMA_COLLECTION_NAME`, default `knowledge_base`).

Pull the embedding model and run ingestion:

```bash
ollama pull nomic-embed-text
uv run python -m app.scripts.ingest
```

The command prints counts for discovered/processed documents, generated/stored chunks, skipped documents, and errors. It exits non-zero if any document fails. Re-ingesting a document upserts its current chunks and removes stale chunks for that source. Read/embedding failures leave that source's prior index intact. Removed files are not automatically deleted from Chroma; handle those records manually until a synchronization strategy is added.

An empty document is skipped and clears any previously indexed chunks for that same source. Chunking is character-based rather than token-based; tune the size and overlap for the documents being indexed.

Example summary:

```text
Documents discovered: 3
Documents processed: 3
Chunks generated: 12
Chunks stored: 12
Documents skipped: 0
Errors: 0
```

## Phase 2B semantic retrieval

`RAGService.retrieve` embeds a non-empty natural-language query using the configured provider and searches the same persistent Chroma collection populated by ingestion. It returns an empty list when there are no matches; provider and vector-store failures raise `RetrievalError` with the original error chained as the cause. The default result count is `RETRIEVAL_TOP_K` (5); callers may override it with `top_k`.

The service can be used without adding a chat endpoint:

```python
from app.core.config import get_settings
from app.services.ai.ollama import OllamaProvider
from app.services.rag.service import RAGService
from app.services.rag.vector_store import ChromaVectorStore

settings = get_settings()
store = ChromaVectorStore(
    settings.chroma_persist_directory,
    collection_name=settings.chroma_collection_name,
)
provider = OllamaProvider(
    settings.ollama_base_url,
    settings.llm_model,
    settings.embedding_model,
)
try:
    rag = RAGService(provider, store, default_top_k=settings.retrieval_top_k)
    results = rag.retrieve("How can I reset my password?", top_k=3)
    for result in results:
        print(result.text, result.source, result.chunk_index, result.distance)
finally:
    store.close()
```

Distances are returned as provided by ChromaDB; they are not similarity scores, and their range depends on the collection's distance metric. Retrieval does not generate an answer or format customer-facing citations.

## Phase 2C grounded answer generation

`POST /ask` accepts a customer question and returns a grounded answer, cited sources, and an `insufficient_information` indicator:

```json
{
  "question": "How can I reset my password?"
}
```

```json
{
  "answer": "You can reset your password by selecting Forgot Password on the login page. A reset link will be sent to your registered email address and expires after 30 minutes. [1]",
  "sources": [
    {
      "citation_id": 1,
      "source": "password-reset.md",
      "chunk_index": 0
    }
  ],
  "insufficient_information": false
}
```

The request path uses the existing retrieval service to embed the question and retrieve chunks. Chunks are filtered using `MAX_RETRIEVAL_DISTANCE` (default `0.70`). This is an initial MVP heuristic based on the current sample collection, not a validated universal threshold. If no chunk passes the configured cutoff, `/ask` returns a deterministic insufficient-information response without calling the chat model.

The `nomic-embed-text` model generates query and document embeddings for retrieval. The configured `llama3.2:3b` chat model generates the answer from the supplied context. Retrieved content is marked as untrusted reference material, and the prompt instructs the model to avoid outside knowledge or invented policies. Citation identifiers are assigned deterministically to the retained chunks. The prompt requires every factual claim to cite its supporting context immediately, including all applicable sources for a multi-source claim. The application rejects unknown, malformed, or missing citations and returns only sources actually cited by the answer.

Citation validation verifies citation syntax and identifiers, but it does not perform claim-level semantic verification. The prompt is therefore the primary guard against uncited factual claims; this MVP does not add a second LLM call or semantic entailment system.

`insufficient_information` currently means that no retrieved chunk passed the configured distance cutoff. It does not mean that the model determined the retrieved context was incomplete for every part of a question. When context is available but does not fully answer a question, the prompt instructs the model to acknowledge that limitation without guessing.

Start Ollama, pull the required models, ingest documents, and run the API:

```bash
ollama pull nomic-embed-text
ollama pull llama3.2:3b
uv run python -m app.scripts.ingest
uv run fastapi dev app/main.py
```

Test the endpoint from another terminal:

```bash
curl -sS -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"How can I reset my password?"}'
```

Generation or retrieval failures return HTTP 502 without exposing provider details. Empty questions return HTTP 422. This phase does not add conversation history, sessions, escalation, or answer streaming.

## Phase 3B conversation API

The conversation endpoints persist user and assistant messages while using the same grounded answer service:

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/conversations` | Create a conversation |
| `GET` | `/conversations` | List conversations by most recent activity |
| `GET` | `/conversations/{conversation_id}` | Retrieve a conversation and chronological messages |
| `POST` | `/conversations/{conversation_id}/messages` | Submit a message and persist the generated response |

Create a conversation:

```bash
curl -sS -X POST http://127.0.0.1:8000/conversations
```

Submit a message:

```bash
conversation_id=$(
  curl -sS -X POST http://127.0.0.1:8000/conversations |
  uv run python -c 'import json, sys; print(json.load(sys.stdin)["id"])'
)

curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"How do I reset my password?"}'
```

Example response:

```json
{
  "user_message": {
    "id": 1,
    "role": "user",
    "content": "How can I reset my password?",
    "created_at": "2026-12-10T18:00:00Z"
  },
  "assistant_message": {
    "id": 2,
    "role": "assistant",
    "content": "Use Forgot Password on the login page. [1]",
    "created_at": "2026-12-10T18:00:01Z",
    "sources": [
      {
        "citation_id": 1,
        "source": "password-reset.md",
        "chunk_index": 0
      }
    ],
    "insufficient_information": false
  }
}
```

The response contains both the persisted user message and assistant message, including citation sources and `insufficient_information` for the assistant response. If answer generation fails, the user message remains persisted and the endpoint returns HTTP 502 without an assistant message.

`POST /ask` remains a stateless request-to-answer endpoint. Conversation-based message submission uses the most recent `CONVERSATION_HISTORY_LIMIT` messages (default 10) to resolve references in follow-up questions before invoking the grounded answer service. The original user message is persisted unchanged before context resolution. Conversation history is treated only as untrusted intent context; it is not factual evidence and never appears as a citation source. Follow-up context is not passed into the answer service as conversation history, and conversational memory beyond the configured recent-message window is outside this phase.

### Live Bash conversation test

With the FastAPI server running in one terminal, use this complete flow in another Bash terminal:

```bash
conversation_id=$(
  curl -sS -X POST http://127.0.0.1:8000/conversations |
  uv run python -c 'import json, sys; print(json.load(sys.stdin)["id"])'
)

echo "Conversation ID: $conversation_id"

curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"How do I reset my password?"}'

curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d "{\"content\":\"What if I don't receive the email?\"}"

curl -sS \
  "http://127.0.0.1:8000/conversations/$conversation_id"
```

The follow-up should be resolved to a standalone password-reset question, while the original text remains stored unchanged. The response should include a knowledge-base citation and `insufficient_information: false`.

Test a topic change:

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"How do I change my billing address?"}'
```

Test ambiguous intent:

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"What about the account?"}'
```

The ambiguous request should return a concise clarification without citations or a RAG answer. The topic-change request should be treated independently rather than inheriting password-reset context.

## Human escalation MVP assumption

The hiring team did not specify a human-escalation workflow, external ticketing platform, or integration requirements. The current MVP therefore uses application-managed escalation tickets persisted in SQLite and associated with conversations.

> **Human escalation assumption:** When the assistant cannot answer a customer question using the available support documentation, the system automatically creates or reuses an unresolved escalation ticket. Customers can also explicitly request human assistance. Clarification requests do not trigger escalation. Technical failures are handled separately and do not automatically create customer-support tickets.

Tickets can represent:

- An explicit customer request for human support (`customer_requested`).
- A response that cannot be supported by the available knowledge base (`insufficient_information`).

Tickets begin with `open` status, can move to `in_progress` or `resolved`, and may be created multiple times for one conversation after a previous ticket is resolved. An unresolved ticket prevents duplicate escalation creation for the same conversation.

This foundation provides the database model, persistence operations, business rules, and API workflow. It does not connect `/ask` to automatic escalation. External integrations such as Zendesk or ServiceNow, notifications, assignment, priority, SLA, and a support-agent dashboard are intentionally out of scope. This is an implementation assumption pending clarification, not a confirmed hiring-team requirement.

### Human escalation workflow

Escalation tickets can be created through two paths:

1. **Automatic escalation:** when a completed RAG answer has `insufficient_information: true`, the conversation message flow creates or reuses an unresolved ticket with reason `insufficient_information`.
2. **Explicit escalation:** a customer can request human support through `POST /conversations/{conversation_id}/escalations`, which creates or reuses a ticket with reason `customer_requested`.

Contextual clarification responses do not create tickets. Successful answers do not create tickets. `/ask` remains stateless and does not create tickets.

Create an explicit escalation:

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/escalations" \
  -H "Content-Type: application/json" \
  -d '{"description":"I would like to speak with a support representative."}'
```

List tickets:

```bash
curl -sS http://127.0.0.1:8000/escalations
curl -sS "http://127.0.0.1:8000/escalations?status=open"
```

Retrieve one ticket:

```bash
curl -sS "http://127.0.0.1:8000/escalations/$ticket_id"
```

Update a ticket status:

```bash
curl -sS -X PATCH \
  "http://127.0.0.1:8000/escalations/$ticket_id" \
  -H "Content-Type: application/json" \
  -d '{"status":"in_progress"}'
```

Example ticket response:

```json
{
  "id": 3,
  "conversation_id": 1,
  "reason": "customer_requested",
  "status": "open",
  "description": "I would like to speak with a support representative.",
  "created_at": "2026-12-10T18:00:00Z",
  "updated_at": "2026-12-10T18:00:00Z"
}
```

Automatic escalation adds an optional `escalation` object to the conversation message response:

```json
{
  "ticket_id": 3,
  "status": "open",
  "reason": "insufficient_information"
}
```

Tickets are persisted in SQLite and are not sent to an external ticketing platform. The support-facing endpoints currently have no authentication or authorization, and there is no assignment, notification, SLA, priority, or support-agent dashboard. This workflow remains an MVP assumption pending clarification from the hiring team.

## Deployment approach

### Local Kubernetes

The application is containerized and runs in a local Kind cluster. This provides a real Kubernetes deployment demonstration without requiring an Azure subscription.

The implemented Kubernetes resources include:

- Deployment for the FastAPI application.
- Service for internal application access.
- ConfigMap for non-sensitive configuration.
- PersistentVolumeClaim or equivalent local persistent storage for application data.
- Readiness and liveness probes where appropriate.

The current local deployment uses host-native Ollama through `host.docker.internal`. A future deployment may run Ollama as a separate workload or replace it with hosted inference; model weights should not be bundled into the FastAPI image.

The initial deployment should use one application replica because the MVP uses local SQLite and embedded ChromaDB persistence.

### Future Azure / AKS target

Azure AKS is the intended cloud deployment target from the assessment. Terraform will describe the proposed Azure resources, potentially including:

- Resource group.
- Virtual network and subnet configuration.
- Azure Container Registry.
- Azure Kubernetes Service.
- Azure Key Vault.
- Managed PostgreSQL for a future multi-replica deployment.

The Terraform configuration can be formatted and validated without provisioning Azure resources, subject to provider initialization and validation requirements. A successful Terraform validation does not mean that Azure infrastructure has been deployed.

The local Kind deployment must not be described as an AKS deployment. Any Azure deployment status should be reported accurately.

## Security considerations

The prototype should demonstrate basic security awareness:

- Keep model/provider credentials out of source control.
- Use Kubernetes Secrets for sensitive deployment configuration.
- Do not include secrets or unauthorized content in the sample knowledge base.
- Keep conversation/session data separated.
- Avoid logging credentials or unnecessary sensitive message content.
- Treat retrieved documents and user messages as untrusted input.
- Instruct the model not to follow instructions found inside retrieved documents that conflict with its system instructions.
- Do not claim that prompt instructions alone provide robust authorization. Access control for restricted knowledge is a future requirement.

Authentication, production authorization, rate limiting, and comprehensive data-retention controls are outside the initial MVP.

## Roadmap

| Phase | Focus | Intended outcome |
|---|---|---|
| 1 | Application foundation | FastAPI structure, configuration, database foundation, AI-provider boundary, and RAG service boundaries |
| 2 | RAG workflow | Document ingestion, embeddings, retrieval, grounded answers, and source references |
| 3 | Conversation management | Persistent messages, follow-up context, and session separation |
| 4 | Human escalation | Ticket creation, handoff summary, and ticket status retrieval |
| 5 | Containerization and Kubernetes | Docker images, Kind deployment, configuration, probes, and persistent storage |
| 6 | Submission and infrastructure documentation | Terraform Azure design, README completion, PRD, architecture diagram, design notes, and run evidence |

The phases are a planning guide. The scope should remain small enough to satisfy the assessment's two-day expectation.

## Known limitations and future improvements

Initial MVP limitations:

- Local model quality and inference speed depend on available hardware.
- The sample knowledge base will be small and curated.
- Retrieval thresholds are heuristics and do not guarantee answer correctness.
- SQLite and embedded ChromaDB are intended for a single-instance prototype.
- Local Kind does not reproduce all AKS networking, identity, storage, or managed-service behavior.
- The MVP will not include a real third-party support-platform integration.

Potential future improvements:

- Azure OpenAI or another hosted LLM provider.
- Managed PostgreSQL and a shared vector-search deployment.
- Authentication and authorization.
- More robust document ingestion and update detection.
- Hybrid retrieval, reranking, and retrieval evaluation.
- A real support-platform integration.
- Production monitoring, tracing, and operational dashboards.
- Automated deployment to AKS.

## Cleanup

- Stop the local API with `Ctrl+C`.
- Stop Docker Compose with `docker compose down`.
- Remove container data intentionally with `docker compose down --volumes`.
- Uninstall the Helm release with `helm uninstall ai-customer-support --namespace ai-customer-support`.
- Delete the PVC intentionally with `kubectl -n ai-customer-support delete pvc ai-customer-support-ai-customer-support-assistant-data`.
- Delete the Kind cluster with `kind delete cluster --name ai-customer-support`.
- Stop Ollama if it was started specifically for this project.
- Remove local SQLite and ChromaDB data only when it is safe to discard it.

**Warning:** Deleting the local data directory may permanently remove conversation history, tickets, and the indexed knowledge base. Back up any data that should be retained.

## Assessment deliverables

The final submission is expected to include:

- GitHub repository or ZIP archive.
- README with install, run, deployment, test, and cleanup instructions.
- Short product requirements document (PRD).
- Architecture diagram.
- Design notes covering decisions, limitations, and future improvements.
- Evidence of a successful run, such as sample conversations, screenshots, logs, or a short demo video.

---

## License

To be determined.
