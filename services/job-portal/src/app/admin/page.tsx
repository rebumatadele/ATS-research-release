"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError, getAdminDashboard, getJobGraph, listAdminApplications, listAudit,
  updateApplicationStatus, type AdminApplication, type AdminDashboard, type AuditEntry, type GraphPayload,
} from "@/lib/api";
import { Badge, Button, Card, WovenBand } from "@/components/ui";

const statusTone = (status: string) => status === "shortlisted" ? "good" : status === "rejected" ? "danger" : status === "review_required" ? "warn" : "primary" as const;

export default function AdminPage() {
  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null);
  const [applications, setApplications] = useState<AdminApplication[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [graph, setGraph] = useState<GraphPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function refresh() {
    try {
      const [nextDashboard, nextApplications, nextAudit] = await Promise.all([getAdminDashboard(), listAdminApplications(), listAudit()]);
      setDashboard(nextDashboard); setApplications(nextApplications); setAudit(nextAudit);
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : "Could not load the admin control center."); }
  }
  useEffect(() => {
    let cancelled = false;
    void Promise.all([getAdminDashboard(), listAdminApplications(), listAudit()])
      .then(([nextDashboard, nextApplications, nextAudit]) => {
        if (!cancelled) { setDashboard(nextDashboard); setApplications(nextApplications); setAudit(nextAudit); }
      })
      .catch((cause: unknown) => { if (!cancelled) setError(cause instanceof ApiError ? cause.message : "Could not load the admin control center."); });
    return () => { cancelled = true; };
  }, []);

  const jobIds = useMemo(() => [...new Map(applications.map((application) => [application.job_id, application.job_title])).entries()], [applications]);
  async function changeStatus(application: AdminApplication, status: AdminApplication["status"]) {
    const reason = window.prompt(`Record the human-review reason for changing this application to ${status.replace("_", " ")}:`);
    if (!reason || reason.trim().length < 3) return;
    setBusy(application.id); setError(null);
    try { await updateApplicationStatus(application.id, status, reason.trim()); await refresh(); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : "Status update failed."); }
    finally { setBusy(null); }
  }
  async function loadGraph(jobId: string) {
    try { setGraph(await getJobGraph(jobId)); } catch (cause) { setError(cause instanceof ApiError ? cause.message : "Graph view failed to load."); }
  }

  if (error && !dashboard) return <div className="mx-auto max-w-6xl px-5 py-8"><Card className="p-6 text-sm"><p style={{ color: "var(--danger)" }}>{error}</p></Card></div>;
  if (!dashboard) return <div className="mx-auto max-w-6xl px-5 py-8 text-sm" style={{ color: "var(--muted)" }}>Loading the Admin Control Center…</div>;

  return (
    <div className="mx-auto max-w-6xl px-5 py-8">
      <div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-sm font-semibold uppercase tracking-wide" style={{ color: "var(--primary)" }}>Governed operations</p><h1 className="mt-1 text-3xl font-extrabold" style={{ color: "var(--ink)" }}>Admin Control Center</h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed" style={{ color: "var(--muted)" }}>Platform oversight, human-review queue, model evidence, and an auditable graph projection. This is decision support—not an automated hiring system.</p></div>
        <Button variant="outline" onClick={() => refresh()}>Refresh live data</Button></div>
      <WovenBand thin className="my-6" />
      {error && <p className="mb-5 rounded-xl border p-4 text-sm" style={{ borderColor: "var(--danger)", color: "var(--danger)" }}>{error}</p>}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Platform metrics">
        {Object.entries(dashboard.metrics).map(([name, value]) => <Card key={name} className="p-5"><p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{name.replace("_", " ")}</p><p className="mt-2 text-3xl font-bold" style={{ color: "var(--ink)" }}>{value}</p></Card>)}
      </section>
      <section className="mt-6 grid gap-4 lg:grid-cols-2"><Card className="p-5"><h2 className="font-bold" style={{ color: "var(--ink)" }}>Safety controls</h2>
        <div className="mt-4 grid gap-3 text-sm"><p><Badge tone="good">Automatic rejection: disabled</Badge></p><p><Badge tone="warn">Manual review: required</Badge></p><p style={{ color: "var(--muted)" }}>Measured real-CV skill coverage: <strong>{(dashboard.safety.parser_real_cv_coverage * 100).toFixed(1)}%</strong>. The parser is not approved for employment decisions.</p></div>
      </Card><Card className="p-5"><h2 className="font-bold" style={{ color: "var(--ink)" }}>Model registry evidence</h2><dl className="mt-4 grid grid-cols-2 gap-3 text-sm"><dt style={{ color: "var(--faint)" }}>Registered model</dt><dd>{dashboard.model.name} v{dashboard.model.version}</dd><dt style={{ color: "var(--faint)" }}>Registry</dt><dd>{dashboard.model.registry}</dd><dt style={{ color: "var(--faint)" }}>Serving status</dt><dd>{dashboard.model.serving_status}</dd></dl></Card></section>
      <section className="mt-8"><div className="flex items-baseline justify-between"><div><h2 className="text-xl font-bold" style={{ color: "var(--ink)" }}>Human review queue</h2><p className="mt-1 text-sm" style={{ color: "var(--muted)" }}>Every status change requires an explicit reviewer reason and is stored in the audit log.</p></div><Badge tone="warn">{dashboard.metrics.review_queue} require review</Badge></div>
        <div className="mt-4 overflow-x-auto rounded-xl border" style={{ borderColor: "var(--hairline)", background: "var(--surface)" }}><table className="min-w-full text-left text-sm"><thead style={{ background: "var(--surface-2)", color: "var(--muted)" }}><tr>{["Candidate", "Job", "Evidence", "Status", "Action"].map((heading) => <th key={heading} className="px-4 py-3 font-semibold">{heading}</th>)}</tr></thead><tbody>
          {applications.map((application) => <tr key={application.id} className="border-t" style={{ borderColor: "var(--hairline)" }}><td className="px-4 py-3"><strong>{application.candidate_name}</strong><br /><span className="text-xs" style={{ color: "var(--faint)" }}>{application.language.toUpperCase()}</span></td><td className="px-4 py-3">{application.job_title}</td><td className="px-4 py-3"><strong>{application.score}%</strong><br /><span className="text-xs" style={{ color: "var(--faint)" }}>skill-coverage baseline</span></td><td className="px-4 py-3"><Badge tone={statusTone(application.status)}>{application.status.replace("_", " ")}</Badge></td><td className="px-4 py-3"><div className="flex flex-wrap gap-2"><button disabled={busy === application.id} onClick={() => changeStatus(application, "screening")} className="rounded-full border px-3 py-1.5 text-xs font-semibold" style={{ borderColor: "var(--hairline)" }}>Screen</button><button disabled={busy === application.id} onClick={() => changeStatus(application, "shortlisted")} className="rounded-full border px-3 py-1.5 text-xs font-semibold" style={{ borderColor: "var(--good)", color: "var(--good)" }}>Shortlist</button></div></td></tr>)}
        </tbody></table></div>
      </section>
      <section className="mt-8 grid gap-6 lg:grid-cols-[1.1fr_.9fr]"><Card className="p-5"><h2 className="text-xl font-bold" style={{ color: "var(--ink)" }}>Relationship graph inspector</h2><p className="mt-1 text-sm" style={{ color: "var(--muted)" }}>Job → required skill ← candidate links, ready to be synchronized to the Neo4j graph service.</p>
        <div className="mt-4 flex flex-wrap gap-2">{jobIds.map(([jobId, title]) => <button key={jobId} onClick={() => loadGraph(jobId)} className="rounded-full border px-3 py-1.5 text-xs font-semibold" style={{ borderColor: graph?.job_id === jobId ? "var(--primary)" : "var(--hairline)", color: "var(--ink)" }}>{title}</button>)}</div>
        {graph && <div className="mt-5"><p className="text-sm font-semibold">{graph.nodes.length} nodes · {graph.edges.length} relationships</p><div className="mt-3 grid gap-2 sm:grid-cols-2">{graph.nodes.map((node) => <div key={node.id} className="rounded-lg border px-3 py-2 text-sm" style={{ borderColor: "var(--hairline)", background: "var(--surface-2)" }}><Badge tone={node.type === "Job" ? "primary" : node.type === "Candidate" ? "good" : "gold"}>{node.type}</Badge><span className="ml-2">{node.label}</span></div>)}</div><p className="mt-3 text-xs" style={{ color: "var(--faint)" }}>{graph.source}</p></div>}
      </Card><Card className="p-5"><h2 className="text-xl font-bold" style={{ color: "var(--ink)" }}>Recent audit trail</h2><ol className="mt-4 grid gap-3">{audit.slice(0, 8).map((entry) => <li key={entry.id} className="border-l-2 pl-3 text-sm" style={{ borderColor: "var(--primary)" }}><p><strong>{entry.action.replaceAll("_", " ")}</strong></p><p style={{ color: "var(--muted)" }}>{entry.actor_name} · {entry.actor_role}</p><p className="text-xs" style={{ color: "var(--faint)" }}>{new Date(entry.created_at).toLocaleString()}</p></li>)}</ol></Card></section>
    </div>
  );
}
