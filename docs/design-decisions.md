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
