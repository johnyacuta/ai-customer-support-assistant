# End-to-End Kind Demo Walkthrough

This guide starts with a fresh repository checkout and demonstrates the application in a local Kind cluster. It uses the existing Docker image, Helm chart, Ollama models, API routes, and persistent volume.

The application runs in Kubernetes. Ollama runs separately on the Windows host. The API image does not contain Ollama or model weights.

## Prerequisites

Install and verify:

- Docker Desktop with Linux containers.
- Kind.
- kubectl.
- Helm.
- uv.
- Ollama.
- jq.

```bash
docker --version
docker compose version
kind version
kubectl version --client
helm version --short
uv --version
ollama --version
jq --version
```

Run commands from the repository root unless stated otherwise.

## Shell Environment

This walkthrough uses **Bash** syntax.

- **Windows:** Use Git Bash (included with Git for Windows) or WSL.
- **macOS/Linux:** Use your preferred Bash-compatible terminal.

Commands are written for Bash and may not work if pasted directly into PowerShell or Command Prompt.

The examples use `jq` to pretty-print JSON responses. Install `jq` before starting and verify it is available:

```bash
bash --version
jq --version
```

## Start and verify Ollama

Start Ollama if it is not already running:

```bash
ollama serve
```

In another terminal, pull and verify the configured models:

```bash
ollama pull nomic-embed-text
ollama pull llama3.2:3b
ollama list
```

Verify the local Ollama API:

```bash
curl -sS http://127.0.0.1:11434/api/tags | jq .
```

The chart defaults to `http://host.docker.internal:11434`. A Kind pod uses that endpoint to reach host-native Ollama. Host-to-container networking varies by operating system and Docker configuration. If the pod cannot reach Ollama, check DNS, TCP connectivity, the Ollama listen address, and Windows Firewall settings. Do not assume `localhost` from inside the pod refers to the host.

## Create or reuse the Kind cluster

Create the project cluster:

```bash
kind create cluster --name ai-customer-support
```

Verify it:

```bash
kind get clusters
kubectl config use-context kind-ai-customer-support
kubectl cluster-info
```

If the cluster already exists, skip `kind create cluster` and use the existing context.

## Build and load the API image

Build the image from the repository root:

```bash
docker build -t ai-customer-support-assistant-api:latest .
```

Load it into Kind:

```bash
kind load docker-image ai-customer-support-assistant-api:latest \
  --name ai-customer-support
```

Verify the image is available on the node if needed:

```bash
docker exec ai-customer-support-control-plane \
  crictl images | grep ai-customer-support-assistant-api
```

Loading the local image avoids publishing it to a container registry.

## Install with Helm

Create the namespace and install the chart:

```bash
kubectl create namespace ai-customer-support --dry-run=client -o yaml |
  kubectl apply -f -

helm upgrade --install ai-customer-support \
  ./helm/ai-customer-support-assistant \
  --namespace ai-customer-support \
  --wait \
  --timeout=10m
```

Inspect the release and resources:

```bash
helm status ai-customer-support --namespace ai-customer-support
kubectl -n ai-customer-support get pods,pvc,svc,deployment
```

Wait for the API pod:

```bash
kubectl -n ai-customer-support wait \
  --for=condition=Ready \
  pod -l app.kubernetes.io/name=ai-customer-support-assistant \
  --timeout=10m
```

The init container runs `uv run --no-sync python -m app.scripts.ingest` before the API starts. It may take time while embeddings are generated. Verify completion:

```bash
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c ingest-knowledge-base
```

Expected output includes two discovered documents, three generated/stored chunks, and no errors when the repository's current knowledge base is present.

## Access and verify the API

Keep this command running in a separate terminal:

```bash
kubectl -n ai-customer-support port-forward \
  service/ai-customer-support-ai-customer-support-assistant \
  8000:8000
```

In another terminal:

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/ready
curl -sS http://127.0.0.1:8000/docs
```

`/health` reports process health. `/ready` verifies SQLite and ChromaDB availability.

## Demonstrate the support workflow

The commands in this section assume Bash, such as Git Bash on Windows. They use Bash syntax including command substitution and quoted variables; they are not PowerShell-compatible.

### A. Create a conversation

```bash
conversation_id=$(
  curl -sS -X POST http://127.0.0.1:8000/conversations |
  jq -r '.id'
)

echo "Conversation ID: $conversation_id"
```

The ID is generated dynamically; do not assume a fixed value.

### B. Ask a supported question

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"How do I reset my password?"}' |
  jq .
```

The answer should cite `password-reset.md`.

### C. Ask a contextual follow-up

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"What if I do not receive the email?"}' |
  jq .
```

The follow-up should resolve the implied password-reset email and remain grounded in the knowledge base.

### D. Ask outside the knowledge base

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"What is the refund policy?"}' |
  jq .
```

The response should have `insufficient_information: true`, no sources, and an escalation summary. Capture the ticket ID dynamically:

```bash
ticket_id=$(
  curl -sS -X POST \
    "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
    -H "Content-Type: application/json" \
    -d '{"content":"What is the refund policy?"}' |
  jq -r '.escalation.ticket_id'
)

echo "Ticket ID: $ticket_id"
```

This repeats the unsupported request and creates or reuses the same unresolved ticket. If you already submitted the unsupported question, use the returned ticket ID from that response instead.

### E. Retrieve and update the escalation

```bash
curl -sS "http://127.0.0.1:8000/escalations/$ticket_id" | jq .

curl -sS -X PATCH \
  "http://127.0.0.1:8000/escalations/$ticket_id" \
  -H "Content-Type: application/json" \
  -d '{"status":"in_progress"}' |
  jq .
```

The API uses `open`, `in_progress`, and `resolved` statuses.

### F. Confirm persistence

Delete only the API pod, not the Helm release or PVC:

```bash
kubectl -n ai-customer-support delete pod \
  -l app.kubernetes.io/name=ai-customer-support-assistant
```

Wait for the replacement:

```bash
kubectl -n ai-customer-support wait \
  --for=condition=Ready \
  pod -l app.kubernetes.io/name=ai-customer-support-assistant \
  --timeout=10m
```

The existing port-forward may disconnect when the pod changes. Restart it if needed:

```bash
kubectl -n ai-customer-support port-forward \
  service/ai-customer-support-ai-customer-support-assistant \
  8000:8000
```

Verify persisted records:

```bash
curl -sS "http://127.0.0.1:8000/conversations/$conversation_id" | jq .
curl -sS "http://127.0.0.1:8000/escalations/$ticket_id" | jq .
```

Optionally verify RAG again:

```bash
curl -sS -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"How do I reset my password?"}' |
  jq .
```

The init container runs again during pod recreation and may re-embed unchanged documents. Do not delete the PVC before completing this check.

## Troubleshooting

### Ollama is unreachable from the pod

Check DNS and TCP connectivity from the API pod:

```bash
pod_name=$(
  kubectl -n ai-customer-support get pods \
    -l app.kubernetes.io/name=ai-customer-support-assistant \
    -o jsonpath='{.items[0].metadata.name}'
)

kubectl -n ai-customer-support exec "$pod_name" -- \
  getent hosts host.docker.internal

kubectl -n ai-customer-support exec "$pod_name" -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags', timeout=10).status)"
```

Likely causes include Ollama not running, an unreachable host address, or host firewall/network restrictions. The validated local setup used `host.docker.internal:11434`.

### Docker image is unavailable to Kind

```bash
docker image inspect ai-customer-support-assistant-api:latest
kind load docker-image ai-customer-support-assistant-api:latest \
  --name ai-customer-support
```

If the pod reports `ErrImagePull` or `ImagePullBackOff`, verify that the image was loaded and that `image.pullPolicy` is `IfNotPresent`.

### PVC is Pending

```bash
kubectl -n ai-customer-support describe pvc \
  ai-customer-support-ai-customer-support-assistant-data
kubectl get storageclass
```

The chart uses the cluster default StorageClass when `persistence.storageClass` is empty.

### Init container fails or retries

```bash
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c ingest-knowledge-base \
  --previous

kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c ingest-knowledge-base
```

Kubernetes retries init containers. A transient Ollama or storage failure can be followed by a successful completion. Inspect current and previous logs before changing configuration.

### API pod is not Ready

```bash
kubectl -n ai-customer-support get pods
kubectl -n ai-customer-support describe pod \
  -l app.kubernetes.io/name=ai-customer-support-assistant
kubectl -n ai-customer-support logs \
  -l app.kubernetes.io/name=ai-customer-support-assistant \
  -c api
```

Check init-container completion, `/ready` dependencies, Ollama reachability, and PVC mount/write access.

### Port-forward fails

```bash
kubectl -n ai-customer-support get svc
kubectl -n ai-customer-support get pods
```

Verify the Service name and that the API pod is Ready. Stop an existing port-forward before starting another on port `8000`.

## Cleanup

Stop port-forwarding with `Ctrl+C`.

Uninstall the release:

```bash
helm uninstall ai-customer-support --namespace ai-customer-support
```

Delete the PVC only when intentionally resetting persistent data:

```bash
kubectl -n ai-customer-support delete pvc \
  ai-customer-support-ai-customer-support-assistant-data
```

Delete the cluster:

```bash
kind delete cluster --name ai-customer-support
```

Deleting the cluster destroys the local cluster and its persistent volume data.

## Supporting documentation

- [Main README](../README.md)
- [Product Requirements Document](./PRD.md)
- [Architecture](./architecture.md)
- [Design Decisions](./design-decisions.md)
- [Limitations and Future Work](./limitations-and-future-work.md)
- [Execution Evidence](./evidence/execution-summary.md)
