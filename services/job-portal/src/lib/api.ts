// Browser-facing client for the live Talent Portal API.  There is deliberately
// no seed-data fallback: a failed API call is visible to the operator instead
// of silently showing fabricated rankings.

import type { Job, PipelineResult, RankedCandidate } from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_TALENT_API_URL ?? "/api/talent").replace(/\/$/, "");
const DEMO_MODE = process.env.NEXT_PUBLIC_TALENT_PORTAL_DEMO_MODE !== "false";

export class ApiError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
    this.name = "ApiError";
  }
}

function roleHeaders(role: "candidate" | "recruiter" | "reviewer" | "organization_admin" | "platform_admin"): Record<string, string> {
  // These headers only unlock the API when its explicitly configured
  // TALENT_PORTAL_DEMO_MODE=true. Production rejects them and requires OIDC.
  return DEMO_MODE
    ? { "X-Talent-Role": role, "X-Talent-Actor": "local-portal-demo" }
    : {};
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.detail ?? body.message ?? message;
    } catch {
      // Preserve the useful HTTP fallback when a proxy returns non-JSON.
    }
    throw new ApiError(message, response.status);
  }
  return response.json() as Promise<T>;
}

export function listJobs() {
  return request<Job[]>("/api/v1/jobs");
}

export function getJob(jobId: string) {
  return request<Job>(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
}

export function listRecruiterJobs() {
  return request<Job[]>("/api/v1/recruiter/jobs", { headers: roleHeaders("recruiter") });
}

export function getRankings(jobId: string) {
  return request<RankingsResponse>(`/api/v1/recruiter/jobs/${encodeURIComponent(jobId)}/rankings`, {
    headers: roleHeaders("recruiter"),
  });
}

export interface JobPayload {
  title: string;
  company: string;
  description_en: string;
  required_skills: { label_en: string; importance: number; min_years: number }[];
}

export function createJob(payload: JobPayload) {
  return request<Job>("/api/v1/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...roleHeaders("recruiter") },
    body: JSON.stringify(payload),
  });
}

export interface SubmittedApplication {
  id: string;
  status: string;
  candidate_id: string;
  match: PipelineResult;
  message: string;
}

export function submitApplication(jobId: string, form: FormData) {
  return request<SubmittedApplication>(`/api/v1/jobs/${encodeURIComponent(jobId)}/applications`, {
    method: "POST",
    body: form,
  });
}

export interface RankingsResponse {
  job: Job;
  candidates: (RankedCandidate & { application_id: string; status: string; submitted_at: string })[];
  decision_support_notice: string;
}

export interface AdminDashboard {
  metrics: { jobs: number; applications: number; review_queue: number; candidates: number };
  safety: { automatic_rejection_enabled: boolean; manual_review_required: boolean; parser_real_cv_coverage: number };
  model: { name: string; version: string; registry: string; serving_status: string };
}

export interface AdminApplication {
  id: string;
  job_id: string;
  job_title: string;
  candidate_name: string;
  candidate_email: string;
  language: string;
  status: "received" | "screening" | "shortlisted" | "rejected" | "review_required";
  score: number;
  submitted_at: string;
}

export interface AuditEntry {
  id: string;
  actor_name: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface GraphPayload {
  job_id: string;
  nodes: { id: string; label: string; type: string }[];
  edges: { source: string; target: string; type: string }[];
  source: string;
}

export function getAdminDashboard() {
  return request<AdminDashboard>("/api/v1/admin/dashboard", { headers: roleHeaders("platform_admin") });
}

export function listAdminApplications(status?: string) {
  const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
  return request<AdminApplication[]>(`/api/v1/admin/applications${suffix}`, { headers: roleHeaders("platform_admin") });
}

export function updateApplicationStatus(applicationId: string, status: AdminApplication["status"], reason: string) {
  return request<{ id: string; status: string }>(`/api/v1/admin/applications/${encodeURIComponent(applicationId)}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...roleHeaders("reviewer") },
    body: JSON.stringify({ status, reason }),
  });
}

export function listAudit() {
  return request<AuditEntry[]>("/api/v1/admin/audit", { headers: roleHeaders("platform_admin") });
}

export function getJobGraph(jobId: string) {
  return request<GraphPayload>(`/api/v1/admin/graph/jobs/${encodeURIComponent(jobId)}`, { headers: roleHeaders("platform_admin") });
}
