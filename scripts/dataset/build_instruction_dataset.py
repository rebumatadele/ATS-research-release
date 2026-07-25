"""
Build the bilingual instruction dataset for QLoRA fine-tuning (T0.5).

Two stages, both deterministic from --seed:

1. Job postings — sampled from the same ISCO category priors and ESCO skill
   banks as the résumé generator, so résumés and jobs share one vocabulary.
   Written to data/jobs/*.json in the schema gnn/build_graph.py expects
   (id, title, category_id, required_skills[{esco_id, label_en, importance,
   min_years}]).

2. Instruction rows — each résumé is paired with sampled jobs; a rule-based
   scorer produces target = {score 0-100, explanation in the résumé's
   language, missing_skills <=3}. Rows are ChatML-ready for
   slm/qlora_finetune.py: {language, candidate, job, target}.

Fairness note: the candidate JSON deliberately excludes name, email, phone
and address — the SLM never sees identity fields, only skills, experience,
education and certifications.

Usage
-----
    python -m scripts.dataset.build_instruction_dataset \
        --resumes ./data/synthetic --jobs-out ./data/jobs \
        --out ./data/instructions --n-jobs 500 --pairs-per-resume 3 --seed 1729
"""

from __future__ import annotations

import argparse
import json
import logging
import random
from pathlib import Path

from scripts.dataset.generate_synthetic_resumes import (
    CATEGORY_PRIORS,
    ESCO_SKILLS,
    ETHIOPIAN_COMPANIES,
    ISCO_CATEGORIES,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

TITLE_BANK = {
    "Software Engineer": "የሶፍትዌር መሐንዲስ",
    "Data Analyst": "የመረጃ ተንታኝ",
    "Project Manager": "የፕሮጀክት ሥራ አስኪያጅ",
    "Senior Developer": "ከፍተኛ ገንቢ",
    "Team Lead": "የቡድን መሪ",
    "Consultant": "አማካሪ",
    "Operations Officer": "የኦፕሬሽን ኦፊሰር",
}

EDUCATION_LEVELS = ["Diploma", "Bachelor", "Master", "Doctorate"]
EDU_RANK = {lvl: i for i, lvl in enumerate(EDUCATION_LEVELS)}

# --- Explanation templates (target text the SLM learns to produce) ----------

EN_EXPLANATION = (
    "The candidate matches {n_matched} of {n_required} required skills ({matched}). "
    "{years_clause}{edu_clause}{missing_clause} Overall fit: {verdict}."
)
AM_EXPLANATION = (
    "እጩው ከሚያስፈልጉ {n_required} ችሎታዎች {n_matched} ያሟላል ({matched})። "
    "{years_clause}{edu_clause}{missing_clause} አጠቃላይ ተስማሚነት፦ {verdict}።"
)

VERDICTS = {
    "en": [(80, "strong"), (60, "good"), (40, "moderate"), (0, "weak")],
    "am": [(80, "ጠንካራ"), (60, "ጥሩ"), (40, "መካከለኛ"), (0, "ደካማ")],
}


# ---------------------------------------------------------------------------
# Stage 1 — job postings
# ---------------------------------------------------------------------------

def generate_jobs(n: int, rng: random.Random) -> list[dict]:
    jobs = []
    for i in range(n):
        category_id = rng.choices(range(1, 10), weights=CATEGORY_PRIORS, k=1)[0]
        idx = category_id - 1
        weights = [s["category_weights"][idx] for s in ESCO_SKILLS]
        if sum(weights) == 0:
            weights = [1.0] * len(ESCO_SKILLS)
        n_available = sum(1 for w in weights if w > 0)
        k = min(rng.randint(3, 6), n_available)
        chosen, seen = [], set()
        while len(chosen) < k:
            s = rng.choices(ESCO_SKILLS, weights=weights, k=1)[0]
            if s["esco_id"] in seen:
                continue
            seen.add(s["esco_id"])
            chosen.append(s)
        title_en = rng.choice(list(TITLE_BANK))
        company_en, company_am = rng.choice(ETHIOPIAN_COMPANIES)
        language = "am" if rng.random() < 0.20 else "en"
        jobs.append({
            "id": f"job-{i:04d}",
            "language": language,
            "category_id": category_id,
            "category": ISCO_CATEGORIES[category_id],
            "title": title_en if language == "en" else TITLE_BANK[title_en],
            "title_en": title_en,
            "company": company_en if language == "en" else company_am,
            "company_en": company_en,
            "min_education": rng.choices(EDUCATION_LEVELS, weights=[0.15, 0.55, 0.25, 0.05], k=1)[0],
            "required_skills": [{
                "esco_id": s["esco_id"],
                "label_en": s["label_en"],
                "label_am": s["label_am"],
                "importance": round(rng.uniform(0.5, 1.0), 2),
                "min_years": rng.randint(1, 6),
            } for s in chosen],
        })
    return jobs


# ---------------------------------------------------------------------------
# Stage 2 — rule-based match target
# ---------------------------------------------------------------------------

def score_pair(resume: dict, job: dict) -> tuple[int, list[dict], list[dict]]:
    """Deterministic 0-100 score + (matched, missing) required skills."""
    cand_skills = {s["esco_id"]: s for s in resume["skills"]}
    matched, missing, got, total = [], [], 0.0, 0.0
    for req in job["required_skills"]:
        total += req["importance"]
        cand = cand_skills.get(req["esco_id"])
        if cand is None:
            missing.append(req)
            continue
        matched.append(req)
        credit = 1.0 if cand["years"] >= req["min_years"] else 0.6
        got += req["importance"] * credit
    skill_score = (got / total) if total else 0.0

    best_edu = max((EDU_RANK.get(e["degree"].split(" of ")[0], 0)
                    for e in resume["education"]), default=0)
    edu_ok = best_edu >= EDU_RANK[job["min_education"]]
    category_ok = resume["category_id"] == job["category_id"]

    score = round(100 * (0.70 * skill_score + 0.15 * edu_ok + 0.15 * category_ok))
    return score, matched, missing


def build_explanation(language: str, score: int, matched: list[dict],
                      missing: list[dict], job: dict, edu_ok: bool) -> str:
    lab = "label_am" if language == "am" else "label_en"
    n_req = len(job["required_skills"])
    matched_txt = ", ".join(m[lab] for m in matched[:4]) if matched else ("ምንም" if language == "am" else "none")
    if language == "am":
        years_clause = ""
        edu_clause = ("የትምህርት መስፈርቱን ያሟላል። " if edu_ok else "የትምህርት መስፈርቱን አያሟላም። ")
        missing_clause = ("የጎደሉ ችሎታዎች፦ " + "፣ ".join(m[lab] for m in missing[:3]) + "። ") if missing else ""
    else:
        years_clause = ""
        edu_clause = ("Meets the education requirement. " if edu_ok
                      else "Does not meet the education requirement. ")
        missing_clause = ("Missing skills: " + ", ".join(m[lab] for m in missing[:3]) + ". ") if missing else ""
    verdict = next(v for cut, v in VERDICTS[language] if score >= cut)
    tpl = AM_EXPLANATION if language == "am" else EN_EXPLANATION
    return tpl.format(n_matched=len(matched), n_required=n_req, matched=matched_txt,
                      years_clause=years_clause, edu_clause=edu_clause,
                      missing_clause=missing_clause, verdict=verdict)


def candidate_view(resume: dict) -> dict:
    """What the SLM sees — identity fields deliberately stripped."""
    return {
        "language": resume["language"],
        "skills": [{"label_en": s["label_en"], "label_am": s["label_am"],
                    "years": s["years"]} for s in resume["skills"]],
        "experience": [{"title_en": x["title_en"], "years": _exp_years(x)}
                       for x in resume["experience"]],
        "education": [{"degree": e["degree"]} for e in resume["education"]],
        "certifications": resume["certifications"],
    }


def _exp_years(x: dict) -> int:
    start = int(x["start"][:4])
    end = 2026 if x["end"] == "present" else int(x["end"][:4])
    return max(1, end - start)


def job_view(job: dict) -> dict:
    return {
        "title": job["title"],
        "language": job["language"],
        "min_education": job["min_education"],
        "required_skills": [{"label_en": s["label_en"], "label_am": s["label_am"],
                             "min_years": s["min_years"]} for s in job["required_skills"]],
    }


# ---------------------------------------------------------------------------

def build_rows(resumes: list[dict], jobs: list[dict], pairs_per_resume: int,
               rng: random.Random) -> list[dict]:
    rows = []
    same_cat: dict[int, list[dict]] = {}
    for j in jobs:
        same_cat.setdefault(j["category_id"], []).append(j)
    for r in resumes:
        pool = same_cat.get(r["category_id"], [])
        picks: list[dict] = []
        if pool:
            picks.append(rng.choice(pool))          # at least one plausible match
        while len(picks) < pairs_per_resume:
            picks.append(rng.choice(jobs))          # plus random (often poor) matches
        for job in picks:
            score, matched, missing = score_pair(r, job)
            best_edu = max((EDU_RANK.get(e["degree"].split(" of ")[0], 0)
                            for e in r["education"]), default=0)
            edu_ok = best_edu >= EDU_RANK[job["min_education"]]
            lab = "label_am" if r["language"] == "am" else "label_en"
            rows.append({
                "language": r["language"],
                "candidate": candidate_view(r),
                "job": job_view(job),
                "target": {
                    "score": score,
                    "explanation": build_explanation(r["language"], score, matched,
                                                     missing, job, edu_ok),
                    "missing_skills": [m[lab] for m in missing[:3]],
                },
            })
    return rows


def load_resumes(root: Path, split: str) -> list[dict]:
    out = []
    for fp in sorted((root / split).rglob("*.json")):
        out.append(json.loads(fp.read_text(encoding="utf-8")))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Build jobs + instruction dataset.")
    p.add_argument("--resumes", type=Path, default=Path("./data/synthetic"))
    p.add_argument("--jobs-out", type=Path, default=Path("./data/jobs"))
    p.add_argument("--out", type=Path, default=Path("./data/instructions"))
    p.add_argument("--n-jobs", type=int, default=500)
    p.add_argument("--pairs-per-resume", type=int, default=3)
    p.add_argument("--dev-rows", type=int, default=200)
    p.add_argument("--seed", type=int, default=1729)
    args = p.parse_args()

    rng = random.Random(args.seed)

    jobs = generate_jobs(args.n_jobs, rng)
    args.jobs_out.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        (args.jobs_out / f"{j['id']}.json").write_text(
            json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Wrote %d job postings to %s", len(jobs), args.jobs_out)

    train_rows = build_rows(load_resumes(args.resumes, "train"), jobs,
                            args.pairs_per_resume, rng)
    dev_rows = build_rows(load_resumes(args.resumes, "dev"), jobs, 1, rng)
    rng.shuffle(dev_rows)
    dev_rows = dev_rows[: args.dev_rows]

    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train_rows), ("dev", dev_rows)):
        path = args.out / f"{name}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        log.info("Wrote %d rows to %s", len(rows), path)

    n_am = sum(1 for r in train_rows if r["language"] == "am")
    log.info("Train language mix: %d am / %d en (%.1f%% am)",
             n_am, len(train_rows) - n_am, 100 * n_am / max(1, len(train_rows)))


if __name__ == "__main__":
    main()
