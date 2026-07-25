"use client";

import Link from "next/link";
import type { Job } from "@/lib/types";
import { bi, useT } from "@/lib/i18n";
import { Badge, Card } from "./ui";

export function JobCard({ job }: { job: Job }) {
  const { t, lang } = useT();
  const title = lang === "am" ? job.title : job.title_en;
  const company = lang === "am" ? job.company : job.company_en;
  const posted = job.posted_days_ago === 0 ? t("job.today") : `${job.posted_days_ago}${t("job.daysAgo")}`;

  return (
    <Link href={`/jobs/${job.id}`} className="block">
      <Card className="h-full p-5 transition-transform hover:-translate-y-0.5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 lang={lang} className={`text-base font-bold leading-snug ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>
              {title}
            </h3>
            <p lang={lang} className={`mt-0.5 text-sm ${lang === "am" ? "am" : ""}`} style={{ color: "var(--muted)" }}>
              {company} · <span lang={lang}>{bi(job, "location", lang)}</span>
            </p>
          </div>
          <Badge tone="green" lang={lang}>{t(`type.${job.employment_type}`)}</Badge>
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {job.required_skills.slice(0, 4).map((s) => (
            <span key={s.esco_id} lang={lang}
              className={`rounded-full px-2.5 py-0.5 text-xs ${lang === "am" ? "am" : ""}`}
              style={{ background: "var(--surface-2)", color: "var(--muted)" }}>
              {lang === "am" ? s.label_am : s.label_en}
            </span>
          ))}
        </div>

        <div className="mt-4 flex items-center justify-between text-xs" style={{ color: "var(--faint)" }}>
          <span lang={lang}>{t("job.postedAgo")} {posted}</span>
          <span className="font-semibold" style={{ color: "var(--primary-ink)" }}>{t("action.viewJob")} →</span>
        </div>
      </Card>
    </Link>
  );
}
