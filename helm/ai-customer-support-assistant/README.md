# AI Customer Support Assistant Helm Chart

This chart deploys the AI Customer Support Assistant API to a local Kind cluster. It is a local demonstration deployment, not a production-ready cloud deployment.

The chart deploys:

- One FastAPI API replica.
- A `ClusterIP` Service on port `8000`.
- A `ReadWriteOnce` PersistentVolumeClaim for SQLite and ChromaDB.
- A ConfigMap for non-sensitive application settings.
- An init container that runs the existing knowledge-base ingestion command before the API starts.
- Liveness and readiness probes for `/health` and `/ready`.

The chart does not deploy Ollama, a container registry, an external database, or a separate ChromaDB service.

## Prerequisites

- Docker Desktop running.
- Kind, kubectl, and Helm installed.
- Ollama running natively on the Windows host.
- `nomic-embed-text` and `llama3.2:3b` available in Ollama.
- The API image built locally as `ai-customer-support-assistant-api:latest`.

## Build and load the image

From the repository root:

```bash
docker build -t ai-customer-support-assistant-api:latest .
kind load docker-image ai-customer-support-assistant-api:latest \
  --name ai-customer-support
```

The chart uses `IfNotPresent`, so Kubernetes uses the image loaded into Kind instead of attempting a remote registry pull.

## Create or reuse the Kind cluster

Create the cluster:

```bash
kind create cluster --name ai-customer-support
```

Reuse it later:

```bash
kubectl config use-context kind-ai-customer-support
```

## Install the chart

Create the namespace and install the release:

```bash
kubectl create namespace ai-customer-support --dry-run=client -o yaml |
  kubectl apply -f -

helm upgrade --install ai-customer-support \
  ./helm/ai-customer-support-assistant \
  --namespace ai-customer-support \
  --wait \
  --timeout=10m
```

The default release name and namespace are:

- Release: `ai-customer-support`
- Namespace: `ai-customer-support`

## Ollama connectivity

The default Ollama URL is:

```yaml
config:
  ollamaBaseUrl: http://host.docker.internal:11434
```

In the validated local setup, `host.docker.internal` resolved from a Kind pod and `/api/tags` was reachable. No Ollama listen-address change or Windows Firewall rule was required.

If your host networking differs, override the URL:

```bash
helm upgrade --install ai-customer-support \
  ./helm/ai-customer-support-assistant \
  --namespace ai-customer-support \
  --set config.ollamaBaseUrl=http://<reachable-host-address>:11434
```

Do not use `localhost` in the pod because it refers to the pod itself.

## Values

| Value | Default | Description |
|---|---|---|
| `replicaCount` | `1` | API replicas. Keep one because SQLite and embedded ChromaDB use a single `ReadWriteOnce` volume. |
| `image.repository` | `ai-customer-support-assistant-api` | Local image repository. |
| `image.tag` | `latest` | Local image tag. |
| `image.pullPolicy` | `IfNotPresent` | Kubernetes image pull policy. |
| `service.type` | `ClusterIP` | Kubernetes Service type. |
| `service.port` | `8000` | Service port exposed to the cluster. |
| `persistence.size` | `1Gi` | PVC capacity. |
| `persistence.accessMode` | `ReadWriteOnce` | PVC access mode. |
| `persistence.storageClass` | `""` | Optional StorageClass. Empty uses the cluster default. |
| `config.appName` | `AI Customer Support Assistant` | Application name. |
| `config.appEnv` | `kubernetes` | Application environment label. |
| `config.llmProvider` | `ollama` | LLM provider. |
| `config.llmModel` | `llama3.2:3b` | Ollama generation model. |
| `config.ollamaBaseUrl` | `http://host.docker.internal:11434` | Ollama endpoint reachable from the pod. |
| `config.embeddingModel` | `nomic-embed-text` | Ollama embedding model. |
| `config.chromaCollectionName` | `knowledge_base` | Chroma collection name. |
| `config.chunkSize` | `"800"` | Document chunk size. |
| `config.chunkOverlap` | `"100"` | Chunk overlap. |
| `config.retrievalTopK` | `"5"` | Retrieval result count. |
| `config.maxRetrievalDistance` | `"0.70"` | MVP retrieval-distance cutoff. |
| `config.conversationHistoryLimit` | `"10"` | Recent messages used for follow-up resolution. |
| `resources.requests.cpu` | `250m` | Requested CPU. |
| `resources.requests.memory` | `512Mi` | Requested memory. |
| `resources.limits.cpu` | `1` | CPU limit. |
| `resources.limits.memory` | `1Gi` | Memory limit. |
| `livenessProbe.*` | See `values.yaml` | `/health` probe settings. |
| `readinessProbe.*` | See `values.yaml` | `/ready` probe settings. |
| `podSecurityContext.*` | UID/GID `10001` | Pod-level non-root security settings. |
| `containerSecurityContext.*` | No privilege escalation; drop all capabilities | Container-level security settings. |

Override values with `--set` or a local values file:

```bash
helm upgrade --install ai-customer-support \
  ./helm/ai-customer-support-assistant \
  --namespace ai-customer-support \
  --set persistence.size=2Gi \
  --set resources.limits.memory=2Gi
```

## Verify the deployment

Inspect resources:

```bash
kubectl -n ai-customer-support get pods,pvc,svc,deployment
```

Wait for the API:

```bash
kubectl -n ai-customer-support wait \
  --for=condition=Ready \
  pod -l app.kubernetes.io/name=ai-customer-support-assistant \
  --timeout=10m
```

Inspect init-container ingestion:

```bash
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c ingest-knowledge-base
```

Inspect API logs and events:

```bash
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c api

kubectl -n ai-customer-support describe pod \
  -l app.kubernetes.io/name=ai-customer-support-assistant
```

Port-forward the Service:

```bash
kubectl -n ai-customer-support port-forward \
  service/ai-customer-support-ai-customer-support-assistant \
  8000:8000
```

Then verify:

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/ready
curl -sS http://127.0.0.1:8000/docs
```

## Validate application behavior

Create a conversation and submit a supported question:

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

Submit an unsupported question to verify insufficient-information handling and automatic escalation:

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"What is the refund policy?"}'
```

List escalation tickets:

```bash
curl -sS http://127.0.0.1:8000/escalations
```

## Persistence

The PVC preserves both:

- SQLite at `/app/data/app.db`.
- ChromaDB at `/app/data/chroma`.

Delete the API pod to verify recreation:

```bash
kubectl -n ai-customer-support delete pod \
  -l app.kubernetes.io/name=ai-customer-support-assistant
```

The Deployment recreates the pod, the init container re-runs ingestion, and existing conversations, tickets, and Chroma data remain available.

## Upgrade and uninstall

Upgrade:

```bash
helm upgrade ai-customer-support \
  ./helm/ai-customer-support-assistant \
  --namespace ai-customer-support
```

Uninstall while retaining the PVC:

```bash
helm uninstall ai-customer-support --namespace ai-customer-support
```

Delete persistent application data intentionally:

```bash
kubectl -n ai-customer-support delete pvc \
  ai-customer-support-ai-customer-support-assistant-data
```

Delete the local cluster when no longer needed:

```bash
kind delete cluster --name ai-customer-support
```

## Limitations

- The chart is for local Kind deployment only.
- One replica is supported because SQLite and embedded ChromaDB are not shared-storage architectures.
- The init container re-runs ingestion on every pod recreation and re-embeds unchanged documents.
- The chart does not deploy Ollama or model weights.
- No Ingress, TLS, authentication, authorization, HPA, external database, external vector database, or container registry is included.
