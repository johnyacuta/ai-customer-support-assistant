# Design Decisions

## Azure and Kubernetes evolution

The implemented and validated deployment is a local Kind cluster using the Helm chart. The chart provides portable Kubernetes resources and configuration, but it does not represent an AKS or Azure deployment.

The current MVP uses:

- One API replica.
- SQLite for conversations, messages, and tickets.
- Embedded persistent ChromaDB.
- A `ReadWriteOnce` PVC.
- Host-native Ollama reachable through `host.docker.internal`.

This design keeps the assessment small and reproducible. It is not suitable for horizontally scaled production use because SQLite and embedded ChromaDB are local single-instance stores.

For AKS:

- Replace SQLite with Azure Database for PostgreSQL or another managed relational database.
- Replace embedded ChromaDB with a managed or separately deployed vector service appropriate to the workload.
- Use Azure Key Vault and workload identity/managed identity instead of ConfigMaps for secrets.
- Use Azure-managed persistent storage only where a stateful component still requires it.
- Deploy Ollama as a separately managed workload with persistent model storage or replace it with Azure OpenAI/another hosted provider.
- Use Kubernetes Secrets or external secret injection for sensitive configuration, plus network policies and restricted ingress.
- Add backups, observability, autoscaling, rollout strategies, and operational runbooks.

Potential Azure components include AKS, Azure Database for PostgreSQL, Azure Key Vault, managed identity/workload identity, Azure Container Registry, Azure Monitor/Application Insights, and Azure-managed storage or a managed vector search service.

## Major implementation decisions

### Modular monolith

The application remains a single FastAPI process with separate API, database, provider, RAG, conversation, and escalation modules. This keeps the two-day MVP understandable and avoids the operational cost of microservices. The tradeoff is that independent scaling and deployment are not available; production could split out compute-intensive inference or storage if measurements justify it.

### FastAPI and dependency injection

FastAPI provides typed request/response models, route organization, and request-scoped database sessions. The application uses app-state services and existing session factories rather than a general dependency-injection framework. This is sufficient for the MVP and keeps test overrides straightforward.

### Ollama and local model execution

Ollama provides local embeddings and generation without requiring a hosted API or credentials. The provider protocol keeps application logic independent of Ollama-specific calls. The tradeoff is local hardware dependence and model availability; a hosted provider could replace the adapter while preserving the application interface.

### ChromaDB and embedding consistency

The application uses persistent embedded ChromaDB and explicitly generates embeddings through the configured provider. The same embedding model must be used for ingestion and query embedding. Changing the model or provider requires re-indexing; this is documented rather than hidden by a default embedding function.

### Retrieval threshold and citations

The `0.70` distance cutoff is a conservative MVP heuristic based on local sample results, not a validated universal threshold. Answers require citation identifiers that refer to supplied chunks, but semantic claim coverage is not mechanically verified. A production system would need evaluation datasets and potentially a separate verification or judging stage.

### SQLite persistence

SQLite preserves conversations, messages, and escalation tickets with minimal infrastructure. It is appropriate for a single local replica and supports foreign keys, UTC timestamps, and transaction rollback. It is not suitable for horizontally scaled application replicas; production would use a managed relational database.

### Conversation context resolution

Recent persisted messages are used only to resolve references and intent. They are not factual evidence and are not passed to the answer service as support context. The resolver returns constrained JSON or clarification; failures preserve the original user message and return a generic error.

### Escalation

Escalation tickets are application-managed SQLite records. The service prevents duplicate unresolved tickets and allows a new ticket after resolution. Automatic escalation occurs only for completed insufficient-information answers; clarification and technical failures do not create tickets. External ticketing, assignment, notifications, and SLA behavior remain future work.

### Docker and Helm

The Docker image uses a non-root runtime user, a locked production environment, and a mounted `/app/data` volume. The Helm chart uses a one-replica Deployment, ConfigMap, ClusterIP Service, PVC, init-container ingestion, and probes. This supports local Kind validation but is not a production AKS architecture.

## Security

Implemented protections:

- Container processes run as non-root UID/GID `10001`.
- The container drops all Linux capabilities and disables privilege escalation.
- Configuration is supplied through environment variables and a ConfigMap rather than baked into the image.
- No secrets are committed to the repository.
- Retrieved documents and user questions are explicitly treated as untrusted prompt input.
- Conversation history is used only to resolve intent; it is not treated as factual authority or a citation source.
- The API image does not contain Ollama model weights or credentials.

Current limitations:

- Authentication and authorization are not implemented.
- Publicly exposed endpoints would permit unauthorized conversation and ticket operations.
- The ConfigMap contains non-sensitive configuration only; production secrets require a secure secret-management mechanism.
- Application logs should avoid recording sensitive message content or credentials.
- Network policies, restricted ingress, TLS, rate limiting, and audit logging are not implemented.
- Prompt instructions reduce but cannot eliminate prompt-injection or unsupported-claim risks.

For production, add authenticated APIs, authorization policies, secret injection, TLS, network restrictions, input/output logging controls, audit trails, and monitoring.
