# Talent Portal — bilingual job portal (frontend)

The product face of the thesis pipeline: a fair, bilingual (Amharic–English)
applicant tracking portal. Its visual identity is drawn from the **mesob**
(መሶብ), the Ethiopian woven serving basket — straw-gold grounds, berbere-red
primary, coffee-brown ink, and woven-band motifs. Next.js 16 (App Router) ·
React 19 · TypeScript · Tailwind v4. Fully self-contained: fonts are
self-hosted by `next/font`, no CDN or external requests at runtime.

## What it does

- **Candidate** — browse/filter bilingual job postings, read a job in Amharic
  or English, and apply by uploading a résumé. Identity fields are never sent
  to the scoring model.
- **Recruiter** — see job postings with applicant counts, and a fairness-aware
  **ranked candidate list** per job with a two-candidate compare view.
- **Match transparency** — an auditable, review-gated skill-overlap score,
  missing skills, bilingual baseline explanation, and fairness flags. When an
  operator enables the completed QLoRA adapter on a GPU host, its explanation
  appears in a separate experimental panel and cannot change score, ranking,
  status, or human review.

## Run in development

```bash
cd services/job-portal
npm install
npm run dev          # http://localhost:3000
```

Toggle language (EN ⇄ አማርኛ) and light/dark from the header.

## Live data source

The portal now uses the FastAPI Talent Portal API through the same-origin
`/api/talent/*` proxy. It has **no seed-data fallback**: an unavailable API is
shown as an operator-visible error instead of fabricated jobs or rankings.
The API provides persisted jobs, applications, review state, audit records,
and a graph projection. See [`docs/PORTAL_OPERATIONS.md`](../../docs/PORTAL_OPERATIONS.md)
for local/Docker startup, test commands, RBAC demo limitations, and the safety
contract.

## Docker

```bash
docker compose up -d job-portal      # served on http://localhost:3200
```

Multi-stage build → Next.js standalone server on a minimal `node:22-alpine`
image with a healthcheck.

## Layout

| Path | Contents |
|------|----------|
| `src/app/` | Routes: `/` (browse), `/jobs/[id]`, `/jobs/[id]/apply`, `/recruiter`, `/recruiter/jobs/[id]`, `/admin`, and `/api/talent/*` proxy |
| `src/components/` | Header, Footer, JobCard, MatchTransparency, MESOB UI kit (`ui.tsx`) |
| `src/lib/` | `types.ts`, `api.ts`, `i18n.tsx` (EN/AM), `theme.tsx` (light/dark) |
| `src/app/globals.css` | MESOB design tokens + woven-band motif |
