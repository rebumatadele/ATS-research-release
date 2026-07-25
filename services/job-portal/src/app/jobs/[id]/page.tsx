"use client";

import { use, useEffect, useState } from "react";
import { ApiError, getJob } from "@/lib/api";
import { bi, useT } from "@/lib/i18n";
import type { Job } from "@/lib/types";
import { Badge, Button, Card, Meter, WovenBand } from "@/components/ui";

export default function JobDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t, lang } = useT();
  const [job, setJob] = useState<Job | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJob(id)
      .then(setJob)
      .catch((cause: unknown) => setError(cause instanceof ApiError ? cause.message : "Could not load the job."))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return <div className="mx-auto max-w-6xl px-5 py-8 text-sm" style={{ color: "var(--muted)" }}>Loading live job…</div>;
  }

  if (!job) {
    return (
      <div className="mx-auto max-w-6xl px-5 py-8">
        <Card className="p-8 text-center">
          <p lang={lang} className={`text-base ${lang === "am" ? "am" : ""}`} style={{ color: "var(--muted)" }}>
            {error ?? (lang === "am" ? "ይህ ሥራ አልተገኘም።" : "This job could not be found.")}
          </p>
          <div className="mt-5 flex justify-center"><Button href="/" variant="outline">{t("action.back")}</Button></div>
        </Card>
      </div>
    );
  }

  const title = lang === "am" ? job.title : job.title_en;
  const company = lang === "am" ? job.company : job.company_en;
  const posted = job.posted_days_ago === 0 ? t("job.today") : `${job.posted_days_ago}${t("job.daysAgo")}`;

  return (
    <div className="mx-auto max-w-6xl px-5 py-8">
      <Button href="/" variant="ghost" className="mb-4 px-0">← {t("action.back")}</Button>
      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div>
          <h1 lang={lang} className={`text-2xl font-extrabold tracking-tight sm:text-3xl ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{title}</h1>
          <p lang={lang} className={`mt-1 text-base ${lang === "am" ? "am" : ""}`} style={{ color: "var(--muted)" }}>
            {company} · <span lang={lang}>{bi(job, "location", lang)}</span>
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Badge tone="green" lang={lang}>{t(`type.${job.employment_type}`)}</Badge>
            <Badge tone="primary" lang={lang}>{t("job.minEducation")}: {t(`edu.${job.min_education}`)}</Badge>
            <Badge tone="neutral" lang={lang}>{t("job.postedAgo")} {posted}</Badge>
          </div>
          <section className="mt-8">
            <h2 lang={lang} className={`text-lg font-bold ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{t("job.about")}</h2>
            <p lang={lang} className={`mt-2 text-sm leading-relaxed ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{bi(job, "description", lang)}</p>
          </section>
          <section className="mt-8">
            <h2 lang={lang} className={`text-lg font-bold ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{t("job.required")}</h2>
            <ul className="mt-3 grid gap-3 sm:grid-cols-2">
              {job.required_skills.map((skill) => (
                <li key={skill.esco_id}>
                  <Card className="p-4">
                    <div className="flex items-baseline justify-between gap-2">
                      <span lang={lang} className={`text-sm font-semibold ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>{lang === "am" ? skill.label_am || skill.label_en : skill.label_en}</span>
                      <span className="whitespace-nowrap text-xs" style={{ color: "var(--faint)" }}>{lang === "am" ? `ቢያንስ ${skill.min_years} ${t("years.short")}` : `min ${skill.min_years} ${t("years.short")}`}</span>
                    </div>
                    <div className="mt-2"><Meter value={skill.importance} tone="gold" /></div>
                  </Card>
                </li>
              ))}
            </ul>
          </section>
        </div>
        <aside className="lg:sticky lg:top-6 lg:self-start">
          <Card className="overflow-hidden"><WovenBand thin /><div className="p-5"><Button href={`/jobs/${job.id}/apply`} className="w-full">{t("action.apply")}</Button></div></Card>
          <div className="mt-4 rounded-xl border p-4 text-sm leading-relaxed" style={{ borderColor: "var(--hairline)", background: "var(--surface-2)", color: "var(--muted)" }}>
            {lang === "am" ? "ውጤት ከማመልከቻ በኋላ ብቻ ይታያል። የሥርዓቱ ውጤት ለውሳኔ ድጋፍ ብቻ ሲሆን የሰው ግምገማ ያስፈልጋል።" : "A match explanation is generated only after an application is submitted. It is decision-support evidence, never an automated hiring decision."}
          </div>
        </aside>
      </div>
    </div>
  );
}
