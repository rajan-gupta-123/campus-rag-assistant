# ScholarVault RAG Knowledge Portal

React + TypeScript frontend and FastAPI API with the reusable RAG pipeline in
`backend/rag/`. The command-line workflow remains available; the web worker reuses the
existing DOCX/TXT parser, Gemini chunking and embedding code, sparse-vector builder,
and query rewriting function.

## Requirements

- Python 3.13 (or a compatible Python version)
- Node.js 20.19+ and npm
- MongoDB, Qdrant Cloud, and an AWS S3 bucket
- Gemini and OpenAI API keys

## Configure

Copy `.env.example` to `.env` and set the service URLs, credentials, bucket, and
JWT secret. Do not commit `.env`. AWS credentials are read through the standard AWS
credential chain (for example, an AWS profile or an IAM role).

The app expects a MongoDB replica set because publication updates the job and
document together in a transaction. The bootstrap command creates indexes and
pre-provisioned accounts from `SEED_ADMIN_*` and `SEED_EMPLOYEE_*` variables.
The employee support form stores requests in an additional `support_requests`
MongoDB collection.
Student and teacher sign-up requests are stored as inactive entries in `users`
with `approval_status: "pending"` and a hashed password. Administrators can
review them from Account Approvals; approval activates the account, while denial
leaves it inactive. Student accounts store `student_id` and teacher accounts
store `teacher_id`. Login, sign-up, and seeded accounts validate email syntax
and normalize casing; mailbox ownership is not verified.

## Install

From the repository root in PowerShell:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt -r backend\requirements.txt
Set-Location frontend
npm install
Set-Location ..
```

## Run

Create the pre-provisioned accounts once from the repository root:

```powershell
.\venv\Scripts\python.exe -m backend.app.bootstrap
```

Start the API and frontend together from the frontend directory:

```powershell
Set-Location frontend
npm run dev
```

The `dev` script starts FastAPI, the ingestion worker, and Vite together. FastAPI
reloads only when files under `backend/` change; the virtual environment is
excluded to prevent dependency file updates from restarting the server. The
worker watches for queued jobs, so starting ingestion in the UI begins processing
automatically. Stop all three processes with `Ctrl+C`.

Vite proxies `/api` requests to `http://127.0.0.1:8000`. Configure a different API
origin with `VITE_API_BASE_URL` if needed.

## Existing CLI and tests

Run the existing CLI from the repository root with
`.\venv\Scripts\python.exe -m backend.rag.main`.
Run the backend and RAG tests with
`.\venv\Scripts\python.exe -m unittest discover -s tests -v`.

The web API uses cookie-based sessions and server-side scope checks. Personal
Study Hub documents are private to the uploading user, stored under a stable
user-ID prefix in S3, and excluded from every other user's document and assistant
queries. The University Hub is a separate shared corpus; signed-in users can
search it, while administrators manage its uploads and ingestion. Personal
documents can be indexed and deleted by their owner. Documents are not searchable
until a worker finishes every stage and publishes the completed job. Chat is
single-turn and does not persist questions or answers.
University Hub uploads are stored under the flat S3 prefix
`university-data-hub/`; only documents under this prefix are listed, ingested,
and searched in the University Hub.

Existing documents without a hub scope remain private to their recorded uploader.
To populate the University Hub with those materials, an administrator must upload
them to the University Hub explicitly.
