"use client";

// Renders a PipelineResult — the transparency view that makes the research
// pipeline's decision legible: score + component breakdown, bilingual
// explanation, skill overlap, missing skills, SHAP top factors, fairness flags.

import type { PipelineResult } from "@/lib/types";
import { useT } from "@/lib/i18n";
import { Badge, Card, Meter, ScoreRing, WovenBand } from "./ui";

export function MatchTransparency({ result }: { result: PipelineResult }) {
  const { t, lang } = useT();
  const comp = result.score_components;
  const explanation = lang === "am" ? result.explanation_am : result.explanation_en;
  const experimentalExplanation = lang === "am" ? result.experimental_explanation_am : result.experimental_explanation_en;
  const maxShap = Math.max(0.01, ...result.shap_top.map(([, v]) => Math.abs(v)));
  const componentLabels: Record<string, string> = {
    graph: t("match.graph"), ranker: t("match.ranker"), slm: t("match.slm"),
    skill_overlap_baseline: "Baseline skill coverage",
  };
  const componentTone: Record<string, "green" | "gold" | "purple" | "primary"> = {
    graph: "green", ranker: "gold", slm: "purple", skill_overlap_baseline: "primary",
  };

  return (
    <Card className="overflow-hidden">
      <WovenBand thin />
      <div className="p-5 sm:p-6">
        <div className="flex items-center gap-4">
          <ScoreRing score={result.score} />
          <div>
            <h3 className="text-base font-bold" style={{ color: "var(--ink)" }}>{t("match.title")}</h3>
            <p className="mt-0.5 text-sm" style={{ color: "var(--muted)" }}>{t("match.score")}</p>
            <p className="mt-1 font-mono text-xs" style={{ color: "var(--faint)" }}>
              {result.pipeline_version} · {result.timings_ms.total ?? "—"} ms
            </p>
          </div>
        </div>

        {/* Component breakdown */}
        <div className="mt-6 grid gap-3">
          <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{t("match.breakdown")}</p>
          {Object.entries(comp).map(([k, value]) => (
            <div key={k} className="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-sm">
              <span style={{ color: "var(--muted)" }}>{componentLabels[k] ?? k.replaceAll("_", " ")}</span>
              <Meter value={value} tone={componentTone[k] ?? "primary"} />
              <span className="text-right font-mono" style={{ color: "var(--ink)" }}>{(value * 100).toFixed(0)}</span>
            </div>
          ))}
          <div className="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-sm">
            <span style={{ color: "var(--muted)" }}>{t("match.overlap")}</span>
            <Meter value={result.skill_overlap} tone="primary" />
            <span className="text-right font-mono" style={{ color: "var(--ink)" }}>{(result.skill_overlap * 100).toFixed(0)}%</span>
          </div>
        </div>

        {/* Explanation (bilingual — shows the active language) */}
        <div className="mt-6">
          <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{t("match.explanation")}</p>
          <p lang={lang} className={`mt-1.5 text-sm leading-relaxed ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>
            {explanation}
          </p>
        </div>

        {experimentalExplanation && (
          <div className="mt-5 rounded-xl border p-3.5" style={{ borderColor: "var(--hairline)", background: "var(--surface-2)" }}>
            <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>
              {lang === "am" ? "የQLoRA የሙከራ ማብራሪያ" : "Experimental QLoRA explanation"}
            </p>
            <p lang={lang} className={`mt-1.5 text-sm leading-relaxed ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>
              {experimentalExplanation}
            </p>
            <p className="mt-2 text-xs" style={{ color: "var(--muted)" }}>
              {lang === "am"
                ? "ይህ ተጨማሪ ማብራሪያ ብቻ ነው፤ ውጤቱን፣ ደረጃውን ወይም የሰው ግምገማ ውሳኔን አይቀይርም።"
                : `Supplementary output from ${result.experimental_explanation_model ?? "the configured QLoRA adapter"}; it does not affect score, ranking, status, or human review.`}
            </p>
          </div>
        )}

        {/* Missing skills */}
        {result.missing_skills.length > 0 && (
          <div className="mt-5">
            <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{t("match.missing")}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {result.missing_skills.map((s) => <Badge key={s} tone="warn">{s}</Badge>)}
            </div>
          </div>
        )}

        {/* SHAP factors */}
        <div className="mt-6">
          <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{t("match.factors")}</p>
          <div className="mt-2 grid gap-1.5">
            {result.shap_top.map(([feat, v]) => {
              const positive = v >= 0;
              const w = (Math.abs(v) / maxShap) * 50;
              return (
                <div key={feat} className="grid grid-cols-[9rem_1fr] items-center gap-2 text-xs">
                  <span className="truncate font-mono" style={{ color: "var(--muted)" }}>{feat}</span>
                  <div className="relative grid grid-cols-2 items-center">
                    <div className="flex justify-end">
                      {!positive && <div className="h-3 rounded-l" style={{ width: `${w}%`, background: "var(--danger)" }} />}
                    </div>
                    <div className="flex justify-start">
                      {positive && <div className="h-3 rounded-r" style={{ width: `${w}%`, background: "var(--good)" }} />}
                    </div>
                    <span className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-4 w-px" style={{ background: "var(--hairline)" }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Fairness */}
        <div className="mt-6 rounded-xl p-3.5" style={{ background: "var(--surface-2)" }}>
          <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--faint)" }}>{t("match.fairness")}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {result.fairness_flags.length === 0 ? (
              <Badge tone="good">✓ {t("match.noFlags")}</Badge>
            ) : (
              result.fairness_flags.map((f) => {
                const key = `fairness.${f}`;
                const label = t(key) === key ? f : t(key);
                const tone = f.includes("ok") || f.includes("parity") ? "good" : "warn";
                return <Badge key={f} tone={tone as "good" | "warn"} lang={lang}>{label}</Badge>;
              })
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}
