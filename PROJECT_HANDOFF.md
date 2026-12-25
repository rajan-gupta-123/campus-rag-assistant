# Project Handoff

Last updated: 2026-12-25

This file is a resume point for future work on the ScholarVault RAG portal. It
describes the current implementation and its intended access boundaries. Never
put real credentials, tokens, or `.env` values in this file.

## What this project is

- React + TypeScript frontend in `frontend/`.
- FastAPI backend in `backend/app/`.
- Existing RAG pipeline reused from `backend/rag/`.
- MongoDB stores users, document metadata, ingestion jobs, and support requests.
- S3 stores source documents.
- Qdrant stores dense and sparse chunk vectors.
- The ingestion worker processes queued jobs. `npm run dev` starts the API,
  worker, and Vite frontend together.

The original design and product documents are under `docs/`, including the
system design, database design, PRD, and UI references.

## Current hub behavior

There are two distinct hubs and two corresponding retrieval scopes:

### Personal Study Hub

- Every signed-in user uploads to their own private library.
- Mongo documents are marked with `hub_scope: "personal"` and an
  `owner_user_id` (the stable Mongo user ObjectId).
- Personal S3 key:
  `users/{user_id}/{document_id}_{filename}`
- Personal assistant retrieval starts with Mongo documents belonging to the
  authenticated user, then restricts Qdrant search to those documents'
  `active_job_id` values. User A cannot retrieve User B's indexed chunks.
- Users can list, upload, start/retry ingestion, and delete their own personal
  documents. Backend ownership checks apply independently of frontend controls.

### General / University Data Centre Hub

- This is a separate shared corpus, not part of any user's Personal Hub.
- University Hub uploads are admin-only.
- S3 bucket is configured through application settings; the expected bucket is
  `company-knowledge-bases`.
- University object key:
  `university-data-hub/{document_id}_{filename}`
- `document_scope_filter()` only includes university documents whose S3 key
  starts with `university-data-hub/`. The chat and ingestion routes use this
  scope filter, so older documents outside that prefix are excluded.
- Signed-in non-admin users can ask questions against the shared University
  corpus. They cannot upload or manage university documents.
- Admins can browse, upload, ingest, delete, and query University Hub documents.

## Role-specific navigation

Routing and sidebars are implemented in `frontend/src/App.tsx`.

- After login, users select a hub.
- **Non-admin Personal Hub:** Documents, RAG Ingestion, AI Assistant, and Help &
  Support; no System Health item.
- **Non-admin University Hub:** AI Assistant only; assistant requests the
  `university` scope, which is limited to the `university-data-hub/` corpus.
- **Admin Personal Hub:** Personal documents, personal ingestion, personal
  assistant, and System Health.
- **Admin University Hub:** University documents, University ingestion,
  University assistant, and System Health.
- The Workspaces sidebar item was removed; hub selection is a separate screen.

The frontend is UX only. Continue to enforce permissions and corpus scoping in
FastAPI routes and Mongo queries.

## Important implementation files

- `frontend/src/App.tsx` — hub routes, allowed pages by role, sidebar navigation.
- `frontend/src/api.ts` — typed API methods; hub scope sent to documents, chat,
  and ingestion routes.
- `frontend/src/pages/HubSelectorPage.tsx` — Personal/University hub selector.
- `frontend/src/pages/DocumentsPage.tsx` — upload/list/delete UI for either hub.
- `frontend/src/pages/AssistantPage.tsx` — chat UI parameterized by hub scope.
- `frontend/src/pages/IngestionPage.tsx` — scope-aware ingestion management.
- `backend/app/api/documents.py` — uploads, document listing, ownership checks,
  and cleanup.
- `backend/app/api/chat.py` — scoped Mongo document lookup followed by
  Qdrant retrieval using only those documents' active job IDs.
- `backend/app/api/ingestion.py` — owner/scope-checked start, list, status, retry.
- `backend/app/document_scope.py` — shared query policy for personal vs
  University scope.
- `backend/app/ingestion.py` — ingestion job creation and response formatting.
- `backend/app/worker.py` — S3 download, extraction/chunking/embedding, Qdrant
  upsert, and atomic publication to Mongo.
- `backend/app/database.py` — Mongo connection uses timezone-aware datetimes
  and defines indexes.
- `tests/test_web_api.py` — route, role, owner isolation, scope, and S3 key tests.
- `tests/test_worker.py` — worker publication/failure and vector payload tests.

## Document processing and data model

The Mongo `documents` collection holds metadata including:

- `_id`, `logical_document_id`, and `version`
- `hub_scope`, `owner_user_id`, `uploaded_by`
- `filename`, `file_type`, `file_size_bytes`, `file_hash`
- `s3_bucket`, `s3_key`
- `upload_status`, `ingestion_status`, `is_active`, `active_job_id`
- timestamps and chunk counts

Ingestion jobs are queued by the API. The worker downloads from each document's
stored `s3_bucket` and `s3_key`, parses TXT/DOCX using the existing RAG code,
embeds chunks, stores dense and sparse vectors in Qdrant, verifies point counts,
then publishes the job/document state transactionally. Documents only enter
assistant retrieval after successful publication.

## Authentication and configuration safety

- Authentication is cookie-based and uses server-side dependencies.
- API role checks are not a replacement for document ownership checks.
- Configuration is loaded from environment settings; `.env` must stay private and
  untracked. Do not inspect or print its values while working.
- MongoDB needs replica-set transaction support for atomic ingestion publication.
- Bootstrap accounts are configured through environment variables; never record
  passwords or API keys here.

## Running and validating

From the repository root in PowerShell:

```powershell
.\venv\Scripts\python.exe -m backend.app.bootstrap
```

Start API, worker, and frontend from the frontend folder:

```powershell
Set-Location frontend
npm run dev
```

Frontend checks, from `frontend/`:

```powershell
npm run lint
npm run build
```

Backend tests, from the repository root:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

Some RAG tests import the Gemini client at module import time. In environments
without configured API keys, the full unittest discovery may fail before running
tests. For offline test execution only, placeholder environment values can let
the client initialize; tests mock the external calls:

```powershell
$env:GEMINI_API_KEY = 'test-only-placeholder'
$env:GOOGLE_API_KEY = 'test-only-placeholder'
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

Do not use placeholders to run the application.

At the last recorded validation, all 38 backend tests passed with test-only
placeholder provider configuration; frontend lint and production build passed.
Live AWS, MongoDB, and Qdrant integration was not verified as part of those tests.

## Data migration and operational notes

- Existing legacy documents without `hub_scope` are treated as personal to their
  `uploaded_by` user. Do not expose them as University documents automatically.
- Existing University-scoped records outside `university-data-hub/` are excluded
  by the current University scope filter. If needed, migrate their S3 objects
  and Mongo `s3_key` values before making them visible in that hub.
- Existing Personal Hub objects under older deeper prefixes are not relocated by
  the current upload-key change. Their stored Mongo `s3_key` continues to guide
  worker downloads and deletion.
- A prior S3 bucket probe returned 404 for the then-configured bucket. Verify
  bucket name, region, credentials, and permissions through a safe status check
  if live uploads fail; never reveal credentials in logs or chat.
- University uploads currently support `.txt` and `.docx`; uploaded files must
  be ingested before the University assistant can use them.
- Do not assume a “folder” exists in S3. Prefixes are part of object keys.

## Working tree caution

The repository already had numerous staged and unstaged changes across the
frontend, backend, docs, and tests during implementation. Do not reset, revert,
or clean unrelated work. Inspect `git status` and diffs before future edits.
