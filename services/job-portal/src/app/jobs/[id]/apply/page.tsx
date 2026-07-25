"use client";

import { FormEvent, use, useEffect, useState } from "react";
import { ApiError, getJob, submitApplication, type SubmittedApplication } from "@/lib/api";
import { useT } from "@/lib/i18n";
import type { Job } from "@/lib/types";
import { Button, Card, WovenBand } from "@/components/ui";

export default function ApplyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t, lang } = useT();
  const [job, setJob] = useState<Job | null>(null);
  const [submitted, setSubmitted] = useState<SubmittedApplication | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { getJob(id).then(setJob).catch(() => setError("This job is not available.")); }, [id]);

  const labelCls = `block text-sm font-semibold ${lang === "am" ? "am" : ""}`;
  const inputCls = `mt-1.5 w-full rounded-lg border px-4 py-2.5 text-sm outline-none ${lang === "am" ? "am" : ""}`;
  const inputStyle = { borderColor: "var(--hairline)", background: "var(--surface-2)", color: "var(--ink)" };

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      setSubmitted(await submitApplication(id, new FormData(event.currentTarget)));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Your application could not be submitted.");
    } finally {
      setPending(false);
    }
  }

  if (submitted) {
    return (
      <div className="mx-auto max-w-6xl px-5 py-8"><div className="mx-auto max-w-xl"><Card className="overflow-hidden"><WovenBand thin />
        <div className="p-8 text-center"><h1 lang={lang} className={`text-2xl font-bold ${lang === "am" ? "am" : ""}`} style={{ color: "var(--good)" }}>✓ {t("apply.done")}</h1>
          <p lang={lang} className={`mt-3 text-sm leading-relaxed ${lang === "am" ? "am" : ""}`} style={{ color: "var(--muted)" }}>{submitted.message}</p>
          <div className="mt-4 rounded-xl border p-4 text-left text-sm" style={{ borderColor: "var(--hairline)", background: "var(--surface-2)", color: "var(--ink)" }}>
            <strong>Score: {submitted.match.score}%</strong><br />{submitted.match.explanation_en}
          </div>
          <div className="mt-6 flex justify-center"><Button href="/">{t("action.back")}</Button></div>
        </div>
      </Card></div></div>
    );
  }

  const title = job ? (lang === "am" ? job.title : job.title_en) : "";
  return (
    <div className="mx-auto max-w-6xl px-5 py-8"><div className="mx-auto max-w-xl">
      <Button href={`/jobs/${id}`} variant="ghost" className="mb-4 px-0">← {t("action.back")}</Button>
      <h1 lang={lang} className={`text-2xl font-extrabold tracking-tight ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{t("apply.title")} {title}</h1>
      <form className="mt-6 grid gap-5" onSubmit={onSubmit}>
        <div><label htmlFor="resume" className={labelCls} style={{ color: "var(--ink)" }}>{t("apply.upload")}</label>
          <input id="resume" name="resume" type="file" accept=".pdf,.docx,.txt,.md" required className={inputCls} style={inputStyle} />
          <p lang={lang} className={`mt-1.5 text-xs ${lang === "am" ? "am" : ""}`} style={{ color: "var(--faint)" }}>{t("apply.uploadHint")}</p></div>
        <div><label htmlFor="candidate_name" className={labelCls} style={{ color: "var(--ink)" }}>{t("apply.name")}</label><input id="candidate_name" name="candidate_name" type="text" required autoComplete="name" className={inputCls} style={inputStyle} /></div>
        <div><label htmlFor="candidate_email" className={labelCls} style={{ color: "var(--ink)" }}>{t("apply.email")}</label><input id="candidate_email" name="candidate_email" type="email" required autoComplete="email" className={inputCls} style={inputStyle} /></div>
        <div className="rounded-xl border p-4" style={{ background: "var(--surface-2)", borderColor: "var(--hairline)" }}><p lang={lang} className={`text-sm leading-relaxed ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{t("apply.privacy")}</p><p className="mt-2 text-xs" style={{ color: "var(--muted)" }}>No automatic rejection is enabled. Every real-CV application is routed to a human reviewer.</p></div>
        {error && <p className="rounded-lg border p-3 text-sm" style={{ borderColor: "var(--danger)", color: "var(--danger)" }}>{error}</p>}
        <div><Button type="submit" disabled={pending}>{pending ? "Submitting…" : t("action.submit")}</Button></div>
      </form>
    </div></div>
  );
}
