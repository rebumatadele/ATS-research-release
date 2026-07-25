// Domain types for the Talent Portal. The live API returns a transparent,
// review-gated score; an optional QLoRA output is explicitly supplementary.

export type Lang = "en" | "am";

export interface RequiredSkill {
  esco_id: string;
  label_en: string;
  label_am: string;
  importance: number; // 0..1
  min_years: number;
}

export interface Job {
  id: string;
  language: Lang;
  category_id: number;
  category: string;
  title: string; // language-appropriate display title
  title_en: string;
  company: string;
  company_en: string;
  location_en: string;
  location_am: string;
  employment_type: "full_time" | "part_time" | "contract";
  min_education: "Diploma" | "Bachelor" | "Master" | "Doctorate";
  posted_days_ago: number;
  description_en: string;
  description_am: string;
  required_skills: RequiredSkill[];
  status?: "published" | "archived";
  application_count?: number;
}

export interface CandidateSkill {
  label_en: string;
  label_am: string;
  years: number;
}

export interface Candidate {
  id: string;
  language: Lang;
  // identity fields are shown to recruiters but NEVER sent to the scoring model
  name: string;
  headline_en: string;
  headline_am: string;
  years_experience: number;
  education: "Diploma" | "Bachelor" | "Master" | "Doctorate";
  skills: CandidateSkill[];
  certifications: string[];
}

// Mirrors PipelineResult (end_to_end.py)
export interface PipelineResult {
  candidate_id: string;
  job_id: string;
  language: Lang;
  score: number; // 0..100
  score_components: Record<string, number>; // e.g. {graph, ranker, slm}
  skill_overlap: number; // 0..1
  missing_skills: string[];
  explanation_en: string;
  explanation_am: string;
  fairness_flags: string[];
  shap_top: [string, number][]; // [feature, signed contribution]
  timings_ms: Record<string, number>;
  pipeline_version: string;
  experimental_explanation_en?: string;
  experimental_explanation_am?: string;
  experimental_explanation_model?: string;
  experimental_explanation_status?: "available" | "unavailable";
  experimental_explanation_mode?: "experimental_explanation_only";
}

export interface RankedCandidate {
  candidate: Candidate;
  result: PipelineResult;
}

export interface Application {
  id: string;
  jobId: string;
  candidateName: string;
  status: "received" | "screening" | "shortlisted" | "rejected";
  submittedDaysAgo: number;
}
