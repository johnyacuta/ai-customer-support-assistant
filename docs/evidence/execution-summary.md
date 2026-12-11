# Execution Evidence

The following evidence was captured from actual executions of the running local Kind deployment. Values are sanitized and contain no credentials or machine-specific paths.

## Kubernetes deployment

Observed resources:

```text
pod: ai-customer-support-ai-customer-support-assistant-... 
pod ready: true
deployment ready: 1/1
image: ai-customer-support-assistant-api:latest
pvc: ai-customer-support-ai-customer-support-assistant-data
pvc phase: Bound
```

Init-container ingestion:

```text
Documents discovered: 2
Documents processed: 2
Chunks generated: 3
Chunks stored: 3
Documents skipped: 0
Errors: 0
```

The knowledge base contains `account-lockout.md` and `password-reset.md`.

## Supported question

Request:

```json
{"question":"How do I reset my password?"}
```

Response summary:

```json
{
  "answer": "To reset your password, visit the login page and select \"Forgot Password\". A password reset link will be sent to your registered email address. The link expires after 30 minutes.",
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

## Contextual follow-up

Request:

```json
{"content":"What if I do not receive the email?"}
```

The response cited `password-reset.md` and explained checking spam/junk, verifying the registered email address, and contacting support if the issue persists. The original user message remained unchanged in conversation history.

## Unsupported question and automatic escalation

Request:

```json
{"content":"What is the refund policy?"}
```

Response summary:

```json
{
  "assistant_message": {
    "content": "I couldn't find enough information in the available support documentation to answer that question. Please contact customer support for assistance.",
    "sources": null,
    "insufficient_information": true
  },
  "escalation": {
    "ticket_id": 3,
    "status": "open",
    "reason": "insufficient_information"
  }
}
```

## Ticket retrieval and status update

Retrieved ticket:

```json
{
  "id": 3,
  "conversation_id": 3,
  "reason": "insufficient_information",
  "status": "open",
  "description": "What is the refund policy?"
}
```

After `PATCH /escalations/3` with status `in_progress`:

```json
{
  "id": 3,
  "status": "in_progress",
  "updated_at": "2026-12-10T23:42:57.592007Z"
}
```

## Persistence after pod recreation

The API pod was deleted and recreated by the Deployment. After recreation:

- Conversation 3 still contained the original user and assistant messages.
- Ticket 3 remained retrievable with reason `insufficient_information`.
- A password-reset query still returned a cited answer.
- ChromaDB reported 3 stored chunks.

## Validation scope

- `/health` returned healthy.
- `/ready` reported SQLite and ChromaDB available.
- Ollama `/api/tags` was reachable from the API pod.
- The validated deployment used the local Kind cluster; no Azure/AKS resources were deployed.
