"use client";

import { useEffect, useMemo, useState } from "react";
import { ApiError, listJobs } from "@/lib/api";
import type { Job } from "@/lib/types";
import { useT } from "@/lib/i18n";
import { JobCard } from "@/components/JobCard";
import { Chip, WovenBand } from "@/components/ui";

export default function Home() {
  const { t, lang } = useT();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<string>("all");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listJobs()
      .then(setJobs)
      .catch((cause: unknown) => setError(cause instanceof ApiError ? cause.message : "Could not load live jobs."))
      .finally(() => setLoading(false));
  }, []);

  const categories = useMemo(
    () => Array.from(new Set(jobs.map((j) => j.category))),
    [jobs],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return jobs.filter((job) => {
      if (category !== "all" && job.category !== category) return false;
      if (!q) return true;
      const haystack = [
        job.title,
        job.title_en,
        job.company,
        job.company_en,
        ...job.required_skills.flatMap((s) => [s.label_en, s.label_am]),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [jobs, query, category]);

  return (
    <div className="mx-auto max-w-6xl px-5 py-8">
      {/* Hero */}
      <section className="overflow-hidden rounded-2xl" style={{ background: "var(--surface)", border: "1px solid var(--hairline)" }}>
        <WovenBand />
        <div className="px-6 py-8 sm:px-8 sm:py-10">
          <h1
            lang={lang}
            className={`text-3xl font-extrabold tracking-tight sm:text-4xl ${lang === "am" ? "am" : ""}`}
            style={{ color: "var(--ink)" }}
          >
            {t("app.name")}
          </h1>
          <p
            lang={lang}
            className={`mt-2 max-w-xl text-base sm:text-lg ${lang === "am" ? "am" : ""}`}
            style={{ color: "var(--muted)" }}
          >
            {t("app.tagline")}
          </p>
        </div>
      </section>

      {/* Search */}
      <div className="mt-8">
        <label htmlFor="job-search" className="sr-only">
          {t("jobs.search")}
        </label>
        <input
          id="job-search"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("jobs.search")}
          lang={lang}
          className={`w-full rounded-full border px-5 py-3 text-sm outline-none ${lang === "am" ? "am" : ""}`}
          style={{
            borderColor: "var(--hairline)",
            background: "var(--surface-2)",
            color: "var(--ink)",
          }}
        />
      </div>

      {/* Category filter chips */}
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" onClick={() => setCategory("all")} aria-pressed={category === "all"} className="rounded-full">
          <Chip active={category === "all"} lang={lang}>
            {t("jobs.filter.all")}
          </Chip>
        </button>
        {categories.map((cat) => (
          <button key={cat} type="button" onClick={() => setCategory(cat)} aria-pressed={category === cat} className="rounded-full">
            <Chip active={category === cat}>{cat}</Chip>
          </button>
        ))}
      </div>

      {/* Count */}
      <p className="mt-6 text-sm" style={{ color: "var(--muted)" }}>
        {loading ? "Loading live jobs…" : `${filtered.length} ${t("jobs.count")}`}
      </p>

      {/* Grid / empty */}
      {error ? (
        <p className="mt-8 rounded-xl border px-5 py-5 text-sm" style={{ borderColor: "var(--danger)", color: "var(--danger)", background: "var(--surface)" }}>
          Live portal API unavailable: {error}
        </p>
      ) : !loading && filtered.length === 0 ? (
        <p
          lang={lang}
          className={`mt-8 rounded-xl px-5 py-10 text-center text-sm ${lang === "am" ? "am" : ""}`}
          style={{ background: "var(--surface-2)", color: "var(--muted)" }}
        >
          {t("jobs.empty")}
        </p>
      ) : !loading ? (
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((job) => (
            <JobCard key={job.id} job={job} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
