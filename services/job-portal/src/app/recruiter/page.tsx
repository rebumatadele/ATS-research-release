"use client";

import { FormEvent, useEffect, useState } from "react";
import { ApiError, createJob, listRecruiterJobs } from "@/lib/api";
import { bi, useT } from "@/lib/i18n";
import type { Job } from "@/lib/types";
import { Badge, Button, Card, WovenBand } from "@/components/ui";

export default function RecruiterPage() {
  const { t, lang } = useT();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [showPostForm, setShowPostForm] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try { setJobs(await listRecruiterJobs()); } catch (cause) { setError(cause instanceof ApiError ? cause.message : "Could not load recruiter jobs."); }
  }
  useEffect(() => {
    let cancelled = false;
    void listRecruiterJobs()
      .then((nextJobs) => { if (!cancelled) setJobs(nextJobs); })
      .catch((cause: unknown) => { if (!cancelled) setError(cause instanceof ApiError ? cause.message : "Could not load recruiter jobs."); });
    return () => { cancelled = true; };
  }, []);

  async function postJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const skills = String(values.get("skills") ?? "").split(",").map((value) => value.trim()).filter(Boolean);
    setPending(true); setError(null);
    try {
      await createJob({
        title: String(values.get("title")), company: String(values.get("company")), description_en: String(values.get("description")),
        required_skills: skills.map((label_en, index) => ({ label_en, importance: Math.max(0.4, 1 - index * 0.1), min_years: 1 })),
      });
      event.currentTarget.reset(); setShowPostForm(false); await refresh();
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : "Could not post the job."); } finally { setPending(false); }
  }

  const inputStyle = { borderColor: "var(--hairline)", background: "var(--surface-2)", color: "var(--ink)" };
  const inputClass = "mt-1 w-full rounded-lg border px-3 py-2 text-sm";
  return (
    <div className="mx-auto max-w-6xl px-5 py-8">
      <div className="flex flex-wrap items-start justify-between gap-4"><div><h1 className="text-2xl font-bold" style={{ color: "var(--ink)" }}><span className={lang === "am" ? "am" : ""} lang={lang}>{t("recruiter.title")}</span></h1>
        <p className="mt-1 text-sm" style={{ color: "var(--muted)" }}>Manage live postings and review human-gated, transparency-first candidate evidence.</p></div>
        <Button variant="primary" onClick={() => setShowPostForm((open) => !open)}>{showPostForm ? "Close form" : t("action.postJob")}</Button></div>
      {showPostForm && <Card className="mt-5 p-5"><form className="grid gap-4 md:grid-cols-2" onSubmit={postJob}>
        <label className="text-sm font-semibold">Job title<input name="title" required className={inputClass} style={inputStyle} /></label>
        <label className="text-sm font-semibold">Organization<input name="company" required className={inputClass} style={inputStyle} /></label>
        <label className="text-sm font-semibold md:col-span-2">Description<textarea name="description" required rows={3} className={inputClass} style={inputStyle} /></label>
        <label className="text-sm font-semibold md:col-span-2">Required skills <span className="font-normal" style={{ color: "var(--muted)" }}>(comma-separated)</span><input name="skills" required placeholder="Python, SQL, Cloud computing" className={inputClass} style={inputStyle} /></label>
        <div className="md:col-span-2"><Button type="submit" disabled={pending}>{pending ? "Publishing…" : "Publish live job"}</Button></div>
      </form></Card>}
      {error && <p className="mt-4 rounded-xl border p-4 text-sm" style={{ borderColor: "var(--danger)", color: "var(--danger)" }}>{error}</p>}
      <WovenBand thin className="my-7" />
      <section aria-labelledby="your-jobs-heading"><h2 id="your-jobs-heading" className="text-sm font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{t("recruiter.yourJobs")}</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">{jobs.map((job) => <Card key={job.id} className="flex flex-col gap-4 p-5"><div className="flex items-start justify-between gap-3"><div><h3 className="text-base font-bold" style={{ color: "var(--ink)" }}>{bi(job, "title", lang)}</h3><p className="mt-0.5 text-sm" style={{ color: "var(--muted)" }}>{lang === "am" ? job.company : job.company_en}</p></div><Badge tone="primary">{job.application_count ?? 0} {t("recruiter.applicants")}</Badge></div>
          <div className="mt-auto"><Button variant="outline" href={`/recruiter/jobs/${job.id}`}>{t("action.viewCandidates")}</Button></div></Card>)}</div>
      </section>
    </div>
  );
}
