# Task: Implement AI-powered Document Classification for Moon AI Study Assistant

## Existing Architecture

The project already has:

- Workspace-centric architecture.
- StudyWorkspace and WorkspaceDocument.
- Document upload and Document Library.
- FastAPI + SQLAlchemy Async.
- PostgreSQL, Qdrant, Redis, Celery.
- Existing document pipeline: Extract/OCR → Chunking → Embeddings → Qdrant.
- Authenticated AgentContext.
- Workspace-scoped Hybrid RAG.
- LangGraph Multi-Agent.

Read STRUCTURE.md, WORKFLOW.md, ROADMAP.md, and inspect the actual source code before making changes.

## Objective

Implement an AI-powered document classification workflow.

Each Workspace represents a specific learning subject or learning goal.

When users upload documents, the system should analyze whether each document is relevant to the target Workspace.

## Requirements

### 1. Analyze Existing Implementation

Inspect:

- models/document.py
- models/workspace.py
- services/document_service.py
- services/workspace_service.py
- tasks/document_tasks.py
- api/v1/workspaces.py
- schemas/document.py
- ai/agent/context.py
- Existing frontend upload components.

Do not duplicate existing functionality.

### 2. Document Classification

Analyze:

- Workspace name.
- Workspace subject.
- Workspace description.
- Learning goal.
- Document filename.
- Extracted document content.
- Main topics and important concepts.

Classify each document into:

- RELEVANT
- POSSIBLY_RELEVANT
- IRRELEVANT

Return a structured result containing:

- classification
- relevance_score
- detected_topics
- explanation
- suggested_workspace (optional)

The model must not invent a relevance score without a defined scoring mechanism. Calibrate and evaluate the scoring approach.

### 3. Upload Workflow

Implement:

Upload → Extract/OCR → Classification → User Approval → Chunking → Embedding → Qdrant.

Documents that have not been approved must not be retrievable by the study Agent.

Handle failures, retries, duplicate uploads and asynchronous processing safely.

### 4. Frontend

Show the classification result after upload.

Allow users to:

- Approve the document.
- Reject the document.
- Review uncertain results.
- Retry failed classification.

Do not automatically move or delete documents without user confirmation.

### 5. Security

- Preserve authenticated user and Workspace ownership checks.
- Never trust workspace_id or user_id provided by the LLM.
- Ensure only approved and authorized documents can be retrieved.
- Preserve existing Workspace isolation.

### 6. Testing

Add tests for:

- Relevant documents.
- Irrelevant documents.
- Ambiguous documents.
- Classification failure.
- Approval and rejection.
- Unauthorized Workspace access.
- Preventing retrieval of unapproved documents.
- Celery retry and processing states.

## Constraints

- Preserve the existing architecture.
- Do not rebuild the RAG pipeline.
- Do not replace LangGraph.
- Do not modify unrelated features.
- Follow existing code conventions.
- Create Alembic migrations only when necessary.

## Expected Result

First report the existing implementation and proposed changes.

Then implement this feature in small, testable steps.

At the end, update STRUCTURE.md, WORKFLOW.md and ROADMAP.md.