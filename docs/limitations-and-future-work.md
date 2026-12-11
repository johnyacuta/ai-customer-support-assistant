# Limitations and Future Work

## Current limitations

- SQLite and embedded ChromaDB are single-instance stores and do not support horizontal scaling.
- The retrieval threshold is a heuristic and may exclude relevant chunks or retain weak matches.
- Citation validation verifies identifiers, not semantic claim-to-source coverage.
- The context resolver depends on local model output and may still misunderstand ambiguous intent.
- The init container re-runs ingestion and re-embeds unchanged documents on every pod recreation.
- Removed knowledge-base files are not automatically deleted from ChromaDB.
- Authentication, authorization, rate limiting, TLS, network policies, and audit logging are absent.
- The application-managed escalation workflow does not notify or assign a human agent.
- Ollama is host-native in the local deployment and requires host networking configuration.
- No Azure/AKS infrastructure was deployed or tested.

## Recommended future work

- Add migration tooling when the database schema requires evolution.
- Add content hashing or ingestion metadata to avoid unnecessary re-embedding.
- Add retrieval evaluation datasets and tune the relevance cutoff.
- Add structured citation/claim verification where required.
- Replace SQLite and embedded ChromaDB with managed or shared production services.
- Add authentication, authorization, and per-conversation access control.
- Add secret management, TLS, network policies, audit logging, and monitoring.
- Add external ticketing integration, notifications, assignment, SLA, and status workflows.
- Add Azure deployment infrastructure and managed identity/workload identity.
- Add a hosted inference option or separately managed model-serving endpoint.
