"use client";

import { use, useEffect, useState } from "react";
import { ApiError, getRankings, type RankingsResponse } from "@/lib/api";
import { bi, useT } from "@/lib/i18n";
import { Badge, Button, Card, ScoreRing, WovenBand } from "@/components/ui";
import { MatchTransparency } from "@/components/MatchTransparency";

export default function RankedCandidatesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t, lang } = useT();
  const [data, setData] = useState<RankingsResponse | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getRankings(id).then(setData).catch((cause: unknown) => setError(cause instanceof ApiError ? cause.message : "Could not load live rankings."));
  }, [id]);

  if (error) return <div className="mx-auto max-w-6xl px-5 py-8"><Card className="p-6 text-sm"><p style={{ color: "var(--danger)" }}>{error}</p></Card></div>;
  if (!data) return <div className="mx-auto max-w-6xl px-5 py-8 text-sm" style={{ color: "var(--muted)" }}>Loading live application evidence…</div>;
  const { job, candidates } = data;
  const jobTitle = bi(job, "title", lang);

  return (
    <div className="mx-auto max-w-6xl px-5 py-8">
      <Button variant="ghost" href="/recruiter" className="!px-0">← {t("action.back")}</Button>
      <h1 className="mt-1 text-2xl font-bold" style={{ color: "var(--ink)" }}>{t("recruiter.ranked")} — {jobTitle}</h1>
      <p className="mt-1 max-w-3xl text-sm" style={{ color: "var(--muted)" }}>{data.decision_support_notice}</p>
      <div className="mt-4 rounded-xl border p-4 text-sm" style={{ borderColor: "var(--warn)", background: "var(--surface-2)", color: "var(--ink)" }}>
        <strong>Safety gate active.</strong> Scores are from the transparent skill-coverage baseline. The real-CV parser has not met deployment coverage requirements, so every candidate requires human review.
      </div>
      <WovenBand thin className="my-7" />
      {candidates.length === 0 ? <Card className="p-8 text-center text-sm"><p style={{ color: "var(--muted)" }}>No applications have been received yet.</p></Card> :
        <ol className="grid gap-4">{candidates.map((entry, index) => {
          const isExpanded = expanded.has(entry.application_id);
          return <li key={entry.application_id}><Card className="p-5"><div className="flex flex-wrap items-center gap-4">
            <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-sm font-bold" style={{ background: "var(--surface-2)", color: "var(--muted)" }}>#{index + 1}</div>
            <ScoreRing score={entry.result.score} />
            <div className="min-w-[12rem] flex-1"><p className="text-base font-bold" style={{ color: "var(--ink)" }}>{entry.candidate.name}</p>
              <p className="mt-0.5 text-sm" style={{ color: "var(--muted)" }}>{lang === "am" ? entry.candidate.headline_am : entry.candidate.headline_en}</p>
              <div className="mt-2 flex flex-wrap gap-2"><Badge tone="warn">{entry.status.replace("_", " ")}</Badge><Badge tone="neutral">{Math.round(entry.result.skill_overlap * 100)}% skill coverage</Badge>
                {entry.result.missing_skills.length > 0 && <Badge tone="danger">{entry.result.missing_skills.length} {t("match.missing")}</Badge>}</div>
            </div>
            <button type="button" onClick={() => setExpanded((current) => { const next = new Set(current); if (next.has(entry.application_id)) next.delete(entry.application_id); else next.add(entry.application_id); return next; })} aria-expanded={isExpanded}
              className="rounded-full border px-5 py-2.5 text-sm font-semibold" style={{ borderColor: "var(--hairline)", background: "var(--surface)", color: "var(--ink)" }}>{isExpanded ? "Hide evidence" : t("match.title")}</button>
          </div>{isExpanded && <div className="mt-5"><MatchTransparency result={entry.result} /></div>}</Card></li>;
        })}</ol>}
    </div>
  );
}
