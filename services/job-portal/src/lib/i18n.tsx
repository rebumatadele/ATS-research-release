"use client";

// Minimal bilingual (English / Amharic) i18n. A dictionary keyed by string id,
// a LangProvider that persists the choice and sets <html lang>, and a useT()
// hook returning the translator plus the active language.

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { Lang } from "./types";

type Dict = Record<string, { en: string; am: string }>;

export const dict: Dict = {
  "app.name": { en: "Talent Portal", am: "የሙያ ፖርታል" },
  "app.tagline": { en: "Fair bilingual hiring for Ethiopia", am: "ለኢትዮጵያ ፍትሐዊ ሁለት-ቋንቋ ቅጥር" },
  "nav.jobs": { en: "Jobs", am: "ሥራዎች" },
  "nav.recruiter": { en: "Recruiter", am: "ቀጣሪ" },
  "nav.candidate": { en: "For candidates", am: "ለእጩዎች" },
  "action.apply": { en: "Apply", am: "አመልክት" },
  "action.viewJob": { en: "View job", am: "ሥራውን ይመልከቱ" },
  "action.back": { en: "Back", am: "ተመለስ" },
  "action.submit": { en: "Submit application", am: "ማመልከቻ አስገባ" },
  "action.postJob": { en: "Post a job", am: "ሥራ ይለጥፉ" },
  "action.viewCandidates": { en: "View ranked candidates", am: "የተደረደሩ እጩዎችን ይመልከቱ" },
  "action.compare": { en: "Compare", am: "አወዳድር" },
  "jobs.title": { en: "Open positions", am: "ክፍት የሥራ ቦታዎች" },
  "jobs.search": { en: "Search jobs, skills, companies", am: "ሥራዎችን፣ ችሎታዎችን፣ ድርጅቶችን ይፈልጉ" },
  "jobs.filter.all": { en: "All categories", am: "ሁሉም ምድቦች" },
  "jobs.empty": { en: "No jobs match your search.", am: "ከፍለጋዎ ጋር የሚዛመድ ሥራ የለም።" },
  "jobs.count": { en: "positions", am: "የሥራ ቦታዎች" },
  "job.required": { en: "Required skills", am: "የሚያስፈልጉ ችሎታዎች" },
  "job.about": { en: "About this role", am: "ስለዚህ ሚና" },
  "job.minEducation": { en: "Minimum education", am: "ዝቅተኛ ትምህርት" },
  "job.postedAgo": { en: "Posted", am: "ተለጥፏል" },
  "job.daysAgo": { en: "d ago", am: "ቀናት በፊት" },
  "job.today": { en: "today", am: "ዛሬ" },
  "years.short": { en: "yrs", am: "ዓመት" },
  "apply.title": { en: "Apply to", am: "ያመልክቱ ወደ" },
  "apply.upload": { en: "Upload your résumé", am: "ሲቪዎን ይስቀሉ" },
  "apply.uploadHint": { en: "PDF, DOCX, or TXT — Amharic or English", am: "PDF፣ DOCX ወይም TXT — አማርኛ ወይም እንግሊዝኛ" },
  "apply.name": { en: "Full name", am: "ሙሉ ስም" },
  "apply.email": { en: "Email", am: "ኢሜይል" },
  "apply.privacy": {
    en: "Your name and contact details are never sent to the matching model — only your skills and experience are scored.",
    am: "ስምዎና የመገኛ ዝርዝሮችዎ ወደ ማዛመጃ ሞዴል በጭራሽ አይላኩም — የሚገመገሙት ችሎታዎችዎና ልምድዎ ብቻ ናቸው።",
  },
  "apply.done": { en: "Application received", am: "ማመልከቻ ተቀብሏል" },
  "apply.doneMsg": {
    en: "We've received your application. You can track its status on your applications page.",
    am: "ማመልከቻዎን ተቀብለናል። ሁኔታውን በማመልከቻዎች ገጽ ላይ መከታተል ይችላሉ።",
  },
  "match.title": { en: "Why this match", am: "ለምን ይህ ተዛማጅነት" },
  "match.score": { en: "Match score", am: "የተዛማጅነት ነጥብ" },
  "match.breakdown": { en: "Score breakdown", am: "የነጥብ ትንተና" },
  "match.graph": { en: "Graph match", am: "የግራፍ ተዛማጅ" },
  "match.ranker": { en: "Ranker", am: "ደረጃ ሰጪ" },
  "match.slm": { en: "Language model", am: "የቋንቋ ሞዴል" },
  "match.overlap": { en: "Skill overlap", am: "የችሎታ ተደራራቢነት" },
  "match.missing": { en: "Missing skills", am: "የጎደሉ ችሎታዎች" },
  "match.factors": { en: "Top factors (SHAP)", am: "ዋና ምክንያቶች (SHAP)" },
  "match.explanation": { en: "Explanation", am: "ማብራሪያ" },
  "match.fairness": { en: "Fairness checks", am: "የፍትሐዊነት ማረጋገጫዎች" },
  "match.noFlags": { en: "No fairness concerns flagged", am: "ምንም የፍትሐዊነት ስጋት አልተመዘገበም" },
  "recruiter.title": { en: "Recruiter workspace", am: "የቀጣሪ የሥራ ቦታ" },
  "recruiter.yourJobs": { en: "Your job postings", am: "የእርስዎ የሥራ ልጥፎች" },
  "recruiter.applicants": { en: "applicants", am: "አመልካቾች" },
  "recruiter.ranked": { en: "Ranked candidates", am: "የተደረደሩ እጩዎች" },
  "recruiter.rankedHint": {
    en: "Ranked by the fairness-aware pipeline. Identity fields are excluded from scoring.",
    am: "በፍትሐዊነት-ግንዛቤ ቧንቧ የተደረደሩ። የማንነት መስኮች ከውጤት አሰጣጥ ተገለዋል።",
  },
  "recruiter.candidate": { en: "Candidate", am: "እጩ" },
  "recruiter.score": { en: "Score", am: "ነጥብ" },
  "recruiter.flags": { en: "Flags", am: "ምልክቶች" },
  "theme.toggle": { en: "Toggle theme", am: "ገጽታ ቀይር" },
  "lang.toggle": { en: "አማርኛ", am: "English" },
  "footer.built": { en: "A thesis demo — fair, bilingual applicant tracking.", am: "የመመረቂያ ማሳያ — ፍትሐዊ፣ ሁለት-ቋንቋ የአመልካች ክትትል።" },
  "fairness.amharic_parity_ok": { en: "Amharic parity OK", am: "የአማርኛ እኩልነት ጤናማ" },
  "fairness.coverage_below_threshold": { en: "Skill coverage below threshold", am: "የችሎታ ሽፋን ከደረጃ በታች" },
  "edu.Diploma": { en: "Diploma", am: "ዲፕሎማ" },
  "edu.Bachelor": { en: "Bachelor", am: "ባችለር" },
  "edu.Master": { en: "Master", am: "ማስተር" },
  "edu.Doctorate": { en: "Doctorate", am: "ዶክተሬት" },
  "type.full_time": { en: "Full-time", am: "ሙሉ ጊዜ" },
  "type.part_time": { en: "Part-time", am: "ትርፍ ጊዜ" },
  "type.contract": { en: "Contract", am: "ውል" },
};

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (id: string) => string };
const LangContext = createContext<Ctx | null>(null);

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    const saved = (typeof window !== "undefined" && localStorage.getItem("mesob-lang")) as Lang | null;
    // Defer the persisted preference until after hydration. This avoids a
    // server/client mismatch and satisfies React's effect scheduling rule.
    const timer = window.setTimeout(() => {
      if (saved === "en" || saved === "am") setLangState(saved);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    if (typeof window !== "undefined") {
      localStorage.setItem("mesob-lang", l);
      document.documentElement.lang = l;
    }
  }, []);

  useEffect(() => { document.documentElement.lang = lang; }, [lang]);

  const t = useCallback((id: string) => {
    const entry = dict[id];
    if (!entry) return id;
    return entry[lang];
  }, [lang]);

  return <LangContext.Provider value={{ lang, setLang, t }}>{children}</LangContext.Provider>;
}

export function useT(): Ctx {
  const ctx = useContext(LangContext);
  if (!ctx) throw new Error("useT must be used within LangProvider");
  return ctx;
}

// Pick the language-appropriate field from an object with _en / _am variants.
// Accepts any object (interfaces without an index signature included).
export function bi(obj: object, base: string, lang: Lang): string {
  const rec = obj as Record<string, unknown>;
  return String(rec[`${base}_${lang}`] ?? rec[`${base}_en`] ?? "");
}
