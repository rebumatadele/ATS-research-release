# Talent Portal production release

## Release decision

The repository is code-complete for a **review-gated Talent Portal release**:
jobs, applications, recruiter and administrator workflows, auditable manual
status changes, PostgreSQL persistence, organization-scoped privileged access,
and deterministic matching are implemented and tested. The trained Phi-3
QLoRA adapter is an optional, de-identified, explanation-only capability.

The release deliberately does not automate rejection, shortlisting, or any
other employment decision. Every CV submission remains `review_required`.
This is both the system safety contract and the correct boundary for the
current thesis evidence.

## Deployment acceptance checklist

Before a public launch, the operator must complete these environment-specific
actions. The API exposes unresolved configuration items at `/health/ready`.

1. Set `TALENT_PORTAL_DEMO_MODE=false`; demo role headers are never valid in a
   public environment.
2. Set `PORTAL_DATABASE_URL` to a managed PostgreSQL database with automated
   backups, point-in-time recovery, encrypted storage, and a least-privilege
   application account. Run one application replica until connection-pool and
   load tests define a scaling configuration.
3. Terminate TLS at a managed ingress/reverse proxy and set
   `TALENT_PORTAL_ORIGINS` to the exact HTTPS portal origins. Do not use a
   wildcard CORS origin.
4. Configure an OIDC-compatible identity provider. Set
   `TALENT_PORTAL_JWT_ALGORITHM` to `RS256` or `ES256`, plus issuer, audience,
   and public key. Issue roles only from the closed set `candidate`,
   `recruiter`, `reviewer`, `organization_admin`, and `platform_admin`.
   Recruiter and organization-admin tokens must carry `organization_id`.
5. Store all secrets in the deployment platform's secret manager—not in `.env`,
   repository history, images, browser code, or logs. Rotate the PostgreSQL
   credential and identity-provider key according to the organization policy.
6. Configure encrypted backup, retention, deletion, incident response, and
   access-review procedures for CV contents and contact details. Confirm the
   applicable Ethiopian data-protection and institutional requirements with
   the responsible organization before collecting real applicants' data.
7. Monitor `/health`, `/health/ready`, database backups, error rates, audit-log
   integrity, and manual-review backlog. Rehearse a restore and an access-key
   rotation before launch.

## QLoRA operating contract

`QLORA_EXPLANATIONS_ENABLED=false` is the default. Enabling it requires the
completed adapter, `microsoft/Phi-3-mini-4k-instruct`, CUDA-compatible
dependencies, and a dedicated GPU runtime. The provider loads lazily and is
passed only a generated candidate ID, language, extracted skill labels, and
job requirements. It is never passed name, email, or raw résumé text.

The QLoRA result is placed under `experimental_explanation_*` in the API
response. Contract tests prove that enabling the provider leaves
`score_components`, `score`, and `review_required` unchanged. An inference
failure is non-blocking: the baseline submission persists and continues to
human review.

## Research and data-use boundary

The deployed service may process user CVs to provide the service, but those
records are **not research data by default** and cannot be silently added to
the thesis dataset. Any future research use needs a separate explicit opt-in,
approved protocol, de-identification plan, access control, retention schedule,
and independent annotation/evaluation design. User-uploaded CVs alone do not
create recruiter relevance ground truth or prove fairness.

The final thesis artifacts therefore report the demonstrated implementation,
reproducible synthetic and public-label results, and the real-CV parser
coverage audit without claiming unmeasured hiring validity. This release makes
that boundary enforceable in the product rather than leaving it as a note in a
manuscript.
