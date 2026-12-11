# AI Customer Support Assistant - Product Requirements Document

## Overview and problem

Customers need fast, reliable answers to support questions without requiring a human for every request. The MVP provides a stateless RAG question-answering API, persistent conversations, contextual follow-up interpretation, and application-managed escalation tickets.

## Target user and primary use case

The primary user is a customer seeking help with documented support topics. A customer submits a question, receives an answer grounded in the knowledge base with citations, and can ask follow-up questions in the same conversation. When the knowledge base is insufficient or the customer requests human help, the application records an escalation ticket.

## Goals and non-goals

Goals:

- Answer support questions using retrieved local documentation.
- Cite the knowledge-base chunks used for factual claims.
- Interpret follow-up references using recent conversation messages.
- Explain ambiguity instead of guessing.
- Return an insufficient-information response when retrieval evidence is inadequate.
- Persist conversations, messages, citations, and escalation tickets.
- Provide customer and support-facing escalation operations.

Non-goals:

- Authentication, authorization, multi-tenancy, or external ticketing integrations.
- Conversation summarization, long-term memory, reranking, hybrid search, or agent workflows.
- Assignment, notifications, priority, SLA, dashboards, streaming, or production-scale storage.
- A production Azure deployment or managed cloud services.

## Expected workflow

1. A customer creates a conversation and submits a question.
2. The application retrieves relevant knowledge-base chunks.
3. The answer service uses the configured Ollama model to generate a grounded answer.
4. The response includes valid citations or an insufficient-information response.
5. Follow-up messages are resolved using recent conversation history, which is intent context only.
6. Ambiguous intent produces a clarification response without RAG or escalation.
7. Unsupported answers automatically create or reuse an unresolved escalation ticket.
8. Customers may explicitly request escalation.
9. Support-facing APIs can retrieve tickets and update status.

## Functional requirements

- `POST /ask` accepts a question and returns an answer, citations, and insufficient-information status.
- Conversation endpoints create conversations, list them, retrieve messages, and submit messages.
- Answers are grounded in knowledge-base content and cite supplied chunks.
- Follow-up questions can resolve references from recent persisted messages.
- Ambiguous follow-ups receive a concise clarification without citations or RAG.
- Unsupported questions receive the existing insufficient-information response.
- Automatic escalation uses reason `insufficient_information`; explicit escalation uses `customer_requested`.
- Escalation tickets support `open`, `in_progress`, and `resolved`.
- Ticket APIs support create/reuse, list/filter, retrieve, and status update.
- Technical failures return generic errors; they do not create support tickets.

## Assumptions and limitations

- Human escalation is application-managed SQLite data, not an external support platform.
- `0.70` is an initial retrieval-distance heuristic, not a validated universal threshold.
- SQLite and embedded ChromaDB are single-instance MVP storage.
- The knowledge base is local Markdown/plain-text content.
- Conversation history can resolve intent but is never factual authority or a citation source.
- Citation validation checks identifier syntax and availability, not semantic claim coverage.
- The MVP has no authentication or authorization.

## Acceptance criteria

- Supported questions return grounded answers with valid source citations.
- Follow-up questions use prior conversation context without changing the stored user message.
- Unsupported questions return insufficient-information behavior and create/reuse a ticket.
- Clarification responses do not invoke RAG or create tickets.
- Explicit escalation creates or reuses a ticket with the correct reason.
- Ticket status updates persist and are retrievable.
- Docker Compose runs the application with persistent SQLite and ChromaDB.
- Kind/Helm runs one Ready API replica with a Bound PVC and host-native Ollama connectivity.
- Pod recreation preserves conversations, tickets, and RAG data.
- Existing automated tests pass.
