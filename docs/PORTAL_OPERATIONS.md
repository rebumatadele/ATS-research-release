# Talent Portal operations guide

The Talent Portal is now a live, two-service application rather than a UI
demo. The Next.js portal talks only to its same-origin proxy; the proxy talks
to the FastAPI service. This makes the browser flow work in local development
and Docker without exposing the backend host name to candidates.

```text
Candidate / recruiter / admin browser
                |
                v
Next.js Talent Portal (:3200)
  /api/talent/* same-origin proxy
                |
                v
FastAPI Portal API (:8300) -- PostgreSQL (transaction source of truth)
                |
                +-- MLflow model registry evidence (read-only metadata)
                +-- Neo4j graph projection (synchronization remains a deployment task)
```

## What is live

- Public bilingual job listing and job details.
- Resume upload for PDF, DOCX, TXT, and Markdown; applications persist in
  PostgreSQL and are visible to recruiters.
- Recruiter posting form and ranked application evidence view.
- Admin Control Center: metrics, human-review queue, status changes with a
  mandatory reason, immutable audit entries, model evidence, and relationship
  graph projection.
- PostgreSQL-backed jobs, applications, and audit records in Docker Compose;
  SQLite remains only for local unit tests and one-process debugging.
- Optional GPU-hosted QLoRA explanations from the completed Phi-3 adapter.
  They are de-identified, visibly marked experimental, and cannot affect a
  score, rank, status, or hiring decision.
- API contract tests covering public jobs, safe submission, RBAC, audit trail,
  recruiter posting, and rankings.

The seeded records are clearly local demonstration data. They can be replaced
by creating live jobs and applications through the UI or API. Compose persists
them in the `portal_postgres_data` volume; the SQLite path is not used there.

## Safety contract

The portal is deliberately a **decision-support** system:

- `automatic_rejection_enabled` is false.
- Every real-CV submission enters `review_required`, even when skill coverage
  is high.
- Identity fields are stored for recruiter workflow but are not scoring inputs.
- The UI displays the measured 13.3% real-CV skill coverage limitation and the
  manual-review requirement next to every ranking.
- The QLoRA model is never enabled to make an automated employment decision.
  When configured, it can only add a separate explanatory note after the
  deterministic baseline result has already been calculated.

`TALENT_PORTAL_DEMO_MODE=true` enables development-only role headers so the
demo can exercise recruiter, reviewer, and platform-admin routes. In non-demo
mode, privileged routes require an externally issued, signed JWT containing a
permitted `role`/`talent_role` and—where applicable—an `organization_id`.
The API verifies issuer, audience, signature, and expiry. Do not treat the
demo role header as authentication.

## Run locally (without Docker)

From the repository root, use two terminals:

```powershell
# Terminal 1 — API
.\.venv\Scripts\python.exe -m pip install -r services\resume-api\requirements.txt
$env:TALENT_PORTAL_DEMO_MODE = "true"
.\.venv\Scripts\python.exe -m uvicorn portal_api:app --app-dir services\resume-api --host 127.0.0.1 --port 8300
```

```powershell
# Terminal 2 — web application
Set-Location services\job-portal
npm.cmd install
npm.cmd run dev -- --hostname 127.0.0.1 --port 3200
```

Open `http://127.0.0.1:3200`. The browser only uses `/api/talent/*`; Next.js
proxies those calls to the local API. The health endpoint is
`http://127.0.0.1:8300/health`.

### Enable the trained QLoRA adapter (GPU host only)

The portal defaults to deterministic review-gated scoring. To attach the
completed adapter as a supplementary explanation service, use the same Python
environment that has the AI-pipeline CUDA dependencies installed:

```powershell
$env:QLORA_EXPLANATIONS_ENABLED = "true"
$env:QLORA_BASE_MODEL = "microsoft/Phi-3-mini-4k-instruct"
$env:QLORA_ADAPTER_PATH = (Resolve-Path "models/slm/phi3-amen-qlora-adapter").Path
.\.venv\Scripts\python.exe -m uvicorn portal_api:app --app-dir services\resume-api --host 127.0.0.1 --port 8300
```

The adapter loads lazily on the first submission. The API sends it only a
candidate ID, detected language, extracted skill labels, and a minimised job
view—never candidate name, email, or raw CV text. If inference fails, the
application is still stored and remains `review_required`.

## Run with Docker

```powershell
docker compose up --build resume-api job-portal
```

The Compose configuration supplies the internal API address and a persistent
PostgreSQL volume. It intentionally defaults to demo mode for the thesis demo;
do not use that setting or the sample database password for a public deployment.
The GPU adapter is disabled in Compose because the adapter and CUDA runtime are
host/deployment-specific; serve it from a dedicated GPU runtime when enabled.

## Public deployment gate

Before exposing the portal, set `TALENT_PORTAL_DEMO_MODE=false`, configure a
managed PostgreSQL `PORTAL_DATABASE_URL`, set explicit HTTPS browser origins,
and supply an OIDC-compatible issuer, audience, and asymmetric public key.
`GET /health/ready` lists configuration blockers without exposing secrets.
The complete launch and data-governance checklist is in
[`PRODUCTION_RELEASE.md`](PRODUCTION_RELEASE.md).

## Verify

```powershell
# FastAPI contracts
Set-Location services\resume-api
..\..\.venv\Scripts\python.exe -m pytest test_portal_api.py -q

# Portal static checks
Set-Location ..\job-portal
npm.cmd run lint
npm.cmd run build
```

Current evidence images are committed under `reports/ui/`:

- `talent-portal-jobs.png`
- `recruiter-ranking-evidence.png`
- `admin-control-center.png`
