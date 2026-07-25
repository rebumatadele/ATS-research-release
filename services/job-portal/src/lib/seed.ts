// Seed data for the portal — realistic bilingual jobs, candidates, and
// pipeline-shaped match results. Used directly in dev / demo mode and as the
// fallback when the resume-api backend is unreachable (see api.ts).

import type { Application, Candidate, Job, PipelineResult, RankedCandidate } from "./types";

const skill = (en: string, am: string, importance: number, min_years: number, esco: string) =>
  ({ label_en: en, label_am: am, importance, min_years, esco_id: esco });

export const JOBS: Job[] = [
  {
    id: "job-0001", language: "en", category_id: 2, category: "Professionals",
    title: "Senior Software Engineer", title_en: "Senior Software Engineer",
    company: "Ethio Telecom", company_en: "Ethio Telecom",
    location_en: "Addis Ababa", location_am: "አዲስ አበባ",
    employment_type: "full_time", min_education: "Bachelor", posted_days_ago: 2,
    description_en:
      "Build and maintain backend services for the national telecom platform. You will design APIs, mentor junior engineers, and own service reliability.",
    description_am:
      "ለብሔራዊ የቴሌኮም መድረክ የኋላ አገልግሎቶችን ይገንቡ እና ይያዙ። ኤፒአይዎችን ይንደፉ፣ ጀማሪ መሐንዲሶችን ያሠለጥኑ፣ የአገልግሎት አስተማማኝነትን ይያዙ።",
    required_skills: [
      skill("Python", "ፓይዘን", 0.95, 4, "skl/c.6342"),
      skill("SQL", "ኤስኪውኤል", 0.8, 3, "skl/c.6311"),
      skill("Cloud computing", "የክላውድ ስሌት", 0.7, 2, "skl/c.6347"),
      skill("Linux administration", "የሊኑክስ አስተዳደር", 0.6, 2, "skl/c.6321"),
    ],
  },
  {
    id: "job-0002", language: "am", category_id: 2, category: "Professionals",
    title: "የመረጃ ተንታኝ", title_en: "Data Analyst",
    company: "የኢትዮጵያ ንግድ ባንክ", company_en: "Commercial Bank of Ethiopia",
    location_en: "Addis Ababa", location_am: "አዲስ አበባ",
    employment_type: "full_time", min_education: "Bachelor", posted_days_ago: 5,
    description_en:
      "Analyse transaction data, build dashboards, and support data-driven decisions across retail banking.",
    description_am:
      "የግብይት መረጃን ይተንትኑ፣ ዳሽቦርዶችን ይገንቡ እና በችርቻሮ ባንክ ውስጥ በመረጃ ላይ የተመሠረቱ ውሳኔዎችን ይደግፉ።",
    required_skills: [
      skill("Data analysis", "የመረጃ ትንተና", 0.95, 3, "skl/c.6512"),
      skill("SQL", "ኤስኪውኤል", 0.85, 2, "skl/c.6311"),
      skill("Communication skills", "የመግባቢያ ችሎታ", 0.6, 1, "skl/c.7211"),
    ],
  },
  {
    id: "job-0003", language: "en", category_id: 1, category: "Managers",
    title: "Project Manager", title_en: "Project Manager",
    company: "Ethiopian Airlines", company_en: "Ethiopian Airlines",
    location_en: "Addis Ababa", location_am: "አዲስ አበባ",
    employment_type: "full_time", min_education: "Master", posted_days_ago: 8,
    description_en:
      "Lead cross-functional delivery of ground-operations software projects, manage stakeholders and budgets, and report to senior leadership.",
    description_am:
      "የመሬት ሥራ ሶፍትዌር ፕሮጀክቶችን መርተው ያስተባብሩ፣ ባለድርሻ አካላትንና በጀትን ያስተዳድሩ፣ ለከፍተኛ አመራር ሪፖርት ያድርጉ።",
    required_skills: [
      skill("Project management", "የፕሮጀክት አስተዳደር", 0.95, 5, "skl/c.7302"),
      skill("Team leadership", "የቡድን አመራር", 0.85, 4, "skl/c.7402"),
      skill("Communication skills", "የመግባቢያ ችሎታ", 0.7, 3, "skl/c.7211"),
    ],
  },
  {
    id: "job-0004", language: "en", category_id: 3, category: "Technicians",
    title: "Cloud DevOps Engineer", title_en: "Cloud DevOps Engineer",
    company: "Dashen Bank", company_en: "Dashen Bank",
    location_en: "Bahir Dar", location_am: "ባህር ዳር",
    employment_type: "contract", min_education: "Bachelor", posted_days_ago: 1,
    description_en:
      "Own CI/CD pipelines, cloud infrastructure, and observability for the digital-banking platform.",
    description_am:
      "ለዲጂታል ባንክ መድረክ የ CI/CD ቧንቧዎችን፣ የክላውድ መሠረተ ልማትንና ክትትልን ይያዙ።",
    required_skills: [
      skill("Cloud computing", "የክላውድ ስሌት", 0.95, 3, "skl/c.6347"),
      skill("Linux administration", "የሊኑክስ አስተዳደር", 0.9, 3, "skl/c.6321"),
      skill("Python", "ፓይዘን", 0.6, 2, "skl/c.6342"),
    ],
  },
  {
    id: "job-0005", language: "am", category_id: 4, category: "Clerical Support",
    title: "የደንበኛ አገልግሎት ኦፊሰር", title_en: "Customer Service Officer",
    company: "አዋሽ ባንክ", company_en: "Awash Bank",
    location_en: "Hawassa", location_am: "ሐዋሳ",
    employment_type: "full_time", min_education: "Diploma", posted_days_ago: 12,
    description_en:
      "Handle customer enquiries in Amharic and English, resolve complaints, and maintain high satisfaction scores.",
    description_am:
      "የደንበኞችን ጥያቄ በአማርኛና በእንግሊዝኛ ይያዙ፣ ቅሬታዎችን ይፍቱ፣ ከፍተኛ የእርካታ ደረጃ ይጠብቁ።",
    required_skills: [
      skill("Customer service", "የደንበኛ አገልግሎት", 0.95, 2, "skl/c.4214"),
      skill("Communication skills", "የመግባቢያ ችሎታ", 0.85, 1, "skl/c.7211"),
    ],
  },
];

export const CANDIDATES: Candidate[] = [
  {
    id: "cand-am-01", language: "am", name: "ሰለሞን አሰፋ",
    headline_en: "Backend engineer, 6 yrs", headline_am: "የኋላ ገንቢ፣ 6 ዓመት",
    years_experience: 6, education: "Bachelor",
    skills: [
      { label_en: "Python", label_am: "ፓይዘን", years: 6 },
      { label_en: "SQL", label_am: "ኤስኪውኤል", years: 5 },
      { label_en: "Cloud computing", label_am: "የክላውድ ስሌት", years: 3 },
      { label_en: "Web development", label_am: "የድር ልማት", years: 4 },
    ],
    certifications: ["AWS Certified Solutions Architect"],
  },
  {
    id: "cand-en-01", language: "en", name: "Hana Tesfaye",
    headline_en: "Data analyst, 4 yrs", headline_am: "የመረጃ ተንታኝ፣ 4 ዓመት",
    years_experience: 4, education: "Master",
    skills: [
      { label_en: "Data analysis", label_am: "የመረጃ ትንተና", years: 4 },
      { label_en: "SQL", label_am: "ኤስኪውኤል", years: 4 },
      { label_en: "Python", label_am: "ፓይዘን", years: 2 },
      { label_en: "Communication skills", label_am: "የመግባቢያ ችሎታ", years: 4 },
    ],
    certifications: ["Six Sigma Green Belt"],
  },
  {
    id: "cand-am-02", language: "am", name: "ብርቱካን ሽፈራው",
    headline_en: "DevOps, 5 yrs", headline_am: "ዲቨኦፕስ፣ 5 ዓመት",
    years_experience: 5, education: "Bachelor",
    skills: [
      { label_en: "Cloud computing", label_am: "የክላውድ ስሌት", years: 5 },
      { label_en: "Linux administration", label_am: "የሊኑክስ አስተዳደር", years: 5 },
      { label_en: "Python", label_am: "ፓይዘን", years: 3 },
    ],
    certifications: ["Cisco CCNA", "Microsoft Azure Fundamentals"],
  },
  {
    id: "cand-en-02", language: "en", name: "Dawit Bekele",
    headline_en: "Customer service lead, 3 yrs", headline_am: "የደንበኛ አገልግሎት መሪ፣ 3 ዓመት",
    years_experience: 3, education: "Diploma",
    skills: [
      { label_en: "Customer service", label_am: "የደንበኛ አገልግሎት", years: 3 },
      { label_en: "Communication skills", label_am: "የመግባቢያ ችሎታ", years: 3 },
    ],
    certifications: [],
  },
];

// Mock pipeline-shaped match results. In production these come from
// ATSPipeline.match(); shape is identical so the transparency view is unchanged.
export function mockMatch(candidateId: string, jobId: string): PipelineResult {
  const cand = CANDIDATES.find((c) => c.id === candidateId)!;
  const job = JOBS.find((j) => j.id === jobId)!;
  const candSkills = new Set(cand.skills.map((s) => s.label_en));
  const matched = job.required_skills.filter((r) => candSkills.has(r.label_en));
  const missing = job.required_skills.filter((r) => !candSkills.has(r.label_en));
  const totalW = job.required_skills.reduce((a, r) => a + r.importance, 0);
  const gotW = matched.reduce((a, r) => a + r.importance, 0);
  const overlap = totalW ? gotW / totalW : 0;
  const graph = Math.min(1, overlap + 0.05);
  const ranker = Math.min(1, overlap * 0.9 + (cand.years_experience >= 4 ? 0.1 : 0));
  const slm = Math.min(1, overlap * 0.85 + 0.1);
  const score = Math.round(100 * (0.4 * graph + 0.4 * ranker + 0.2 * slm));
  const flags: string[] = [];
  if (cand.language === "am" && overlap >= 0.6) flags.push("amharic_parity_ok");
  if (missing.length >= 2) flags.push("coverage_below_threshold");
  return {
    candidate_id: candidateId, job_id: jobId, language: cand.language, score,
    score_components: { graph: +graph.toFixed(2), ranker: +ranker.toFixed(2), slm: +slm.toFixed(2) },
    skill_overlap: +overlap.toFixed(2),
    missing_skills: missing.map((m) => m.label_en),
    explanation_en:
      `The candidate matches ${matched.length} of ${job.required_skills.length} required skills ` +
      `(${matched.map((m) => m.label_en).join(", ") || "none"}). ` +
      `${missing.length ? "Missing: " + missing.map((m) => m.label_en).join(", ") + ". " : ""}` +
      `Overall fit: ${score >= 70 ? "strong" : score >= 50 ? "good" : "moderate"}.`,
    explanation_am:
      `እጩው ከሚያስፈልጉ ${job.required_skills.length} ችሎታዎች ${matched.length} ያሟላል ` +
      `(${matched.map((m) => m.label_am).join("፣ ") || "ምንም"})። ` +
      `${missing.length ? "የጎደሉ፦ " + missing.map((m) => m.label_am).join("፣ ") + "። " : ""}` +
      `አጠቃላይ ተስማሚነት፦ ${score >= 70 ? "ጠንካራ" : score >= 50 ? "ጥሩ" : "መካከለኛ"}።`,
    fairness_flags: flags,
    shap_top: [
      ["skill_overlap", +(overlap * 0.5).toFixed(2)],
      ["years_experience", +(cand.years_experience / 40).toFixed(2)],
      ["education_level", cand.education === "Master" ? 0.08 : 0.03],
      ["graph_score", +(graph * 0.3).toFixed(2)],
      ["is_amharic", cand.language === "am" ? -0.02 : 0.0],
    ],
    timings_ms: { ner: 42, graph: 31, ranker: 6, slm: 210, total: 289 },
    pipeline_version: "1.0.0-demo",
  };
}

export function rankedFor(jobId: string): RankedCandidate[] {
  return CANDIDATES.map((candidate) => ({ candidate, result: mockMatch(candidate.id, jobId) }))
    .sort((a, b) => b.result.score - a.result.score);
}

export const APPLICATIONS: Application[] = [
  { id: "app-1", jobId: "job-0001", candidateName: "ሰለሞን አሰፋ", status: "shortlisted", submittedDaysAgo: 1 },
  { id: "app-2", jobId: "job-0002", candidateName: "Hana Tesfaye", status: "screening", submittedDaysAgo: 3 },
  { id: "app-3", jobId: "job-0004", candidateName: "ብርቱካን ሽፈራው", status: "received", submittedDaysAgo: 0 },
];
