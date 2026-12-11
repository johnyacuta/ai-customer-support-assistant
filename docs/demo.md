# Demonstration Walkthrough

This walkthrough uses the running local Kind deployment and sanitized outputs captured from actual executions.

## 1. Create a conversation

```bash
conversation_id=$(
  curl -sS -X POST http://127.0.0.1:8000/conversations |
  uv run python -c 'import json, sys; print(json.load(sys.stdin)["id"])'
)
```

## 2. Ask a supported question

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"How do I reset my password?"}'
```

Observed result: the answer cited `password-reset.md` and stated that the reset link expires after 30 minutes.

## 3. Ask a contextual follow-up

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"What if I do not receive the email?"}'
```

Observed result: the answer cited `password-reset.md` and explained checking spam/junk, verifying the registered email address, and contacting support if the issue persists.

## 4. Ask outside the knowledge base

```bash
curl -sS -X POST \
  "http://127.0.0.1:8000/conversations/$conversation_id/messages" \
  -H "Content-Type: application/json" \
  -d '{"content":"What is the refund policy?"}'
```

Observed result: the response returned `insufficient_information: true`, no sources, and an escalation summary with reason `insufficient_information`.

## 5. Retrieve and update the ticket

```bash
curl -sS http://127.0.0.1:8000/escalations/3

curl -sS -X PATCH http://127.0.0.1:8000/escalations/3 \
  -H "Content-Type: application/json" \
  -d '{"status":"in_progress"}'
```

Observed result: ticket 3 was retrievable and its status changed to `in_progress`.

## 6. Confirm persistence

After deleting and recreating the API pod:

```bash
curl -sS "http://127.0.0.1:8000/conversations/$conversation_id"
curl -sS http://127.0.0.1:8000/escalations/3
```

Observed result: the conversation messages and ticket remained available, and a password-reset query still returned a cited answer.

The exact sanitized request/response evidence is in [`evidence/execution-summary.md`](./evidence/execution-summary.md).
