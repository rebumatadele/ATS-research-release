"""Live Talent Portal API.

This service is intentionally independent from the legacy Neo4j/Ollama demo in
``main.py``.  It provides a small, reproducible transaction store that the
Next.js Talent Portal can run against on a laptop or in Docker.  It is a
decision-support interface: every real-CV application is routed to manual
review because the current CV parser has not yet demonstrated adequate
coverage on diverse real resumes.

The API uses SQLite for the runnable research demonstration.  PostgreSQL is
the intended production replacement; Neo4j remains a derived graph view rather
than the source of truth for users, jobs, applications, or audit records.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sqlite3
import sys
import time
import uuid
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Literal, Mapping

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field


Role = Literal["candidate", "recruiter", "reviewer", "organization_admin", "platform_admin"]
ApplicationStatus = Literal["received", "screening", "shortlisted", "rejected", "review_required"]
log = logging.getLogger("talent_portal")


def env_flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class DatabaseTarget:
    """A SQLite development store or a PostgreSQL deployment store."""

    dialect: Literal["sqlite", "postgres"]
    location: Path | str


class DatabaseConnection:
    """Small DB-API adapter that keeps the portable query surface explicit."""

    def __init__(self, raw: Any, dialect: Literal["sqlite", "postgres"]) -> None:
        self.raw = raw
        self.dialect = dialect

    def execute(self, query: str, values: tuple[Any, ...] = ()) -> Any:
        # The application uses qmark placeholders. Psycopg uses %s, and no
        # application query embeds a literal question mark.
        if self.dialect == "postgres":
            query = query.replace("?", "%s")
        return self.raw.execute(query, values)

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()


def _default_database_target() -> DatabaseTarget:
    configured_url = os.getenv("PORTAL_DATABASE_URL", "").strip()
    if configured_url:
        if configured_url.startswith(("postgresql://", "postgres://")):
            return DatabaseTarget("postgres", configured_url)
        if configured_url.startswith("sqlite:///"):
            return DatabaseTarget("sqlite", Path(configured_url.removeprefix("sqlite:///")))
        raise RuntimeError("PORTAL_DATABASE_URL must use postgresql://, postgres://, or sqlite:///.")
    configured = os.getenv("PORTAL_DB_PATH")
    if configured:
        return DatabaseTarget("sqlite", Path(configured).expanduser().resolve())
    return DatabaseTarget("sqlite", Path(__file__).resolve().parent / "data" / "talent_portal.sqlite3")


def database_target(value: Path | str | DatabaseTarget | None = None) -> DatabaseTarget:
    if isinstance(value, DatabaseTarget):
        return value
    if value is None:
        return _default_database_target()
    if isinstance(value, Path):
        return DatabaseTarget("sqlite", value.expanduser().resolve())
    return _default_database_target() if not value else DatabaseTarget("sqlite", Path(value).expanduser().resolve())


@contextmanager
def connect(target: DatabaseTarget) -> Iterator[DatabaseConnection]:
    # FastAPI runs synchronous dependencies in a worker thread while an async
    # upload endpoint executes on the event-loop thread.  The connection is
    # request-scoped (never shared between requests), so cross-thread checking
    # is unnecessary here and would reject that legitimate hand-off.
    if target.dialect == "sqlite":
        path = Path(target.location)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(path, check_same_thread=False)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
    else:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:  # pragma: no cover - exercised only in a PostgreSQL deployment
            raise RuntimeError("PostgreSQL requires psycopg. Install services/resume-api/requirements.txt.") from exc
        raw = psycopg.connect(str(target.location), row_factory=dict_row, connect_timeout=5)
    connection = DatabaseConnection(raw, target.dialect)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def row_dict(row: Mapping[str, Any]) -> dict[str, Any]:
    return dict(row)


class RequiredSkill(BaseModel):
    esco_id: str = "manual"
    label_en: str
    label_am: str = ""
    importance: float = Field(default=1.0, ge=0, le=1)
    min_years: int = Field(default=0, ge=0, le=50)


class JobCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    title_en: str | None = None
    company: str = Field(min_length=2, max_length=160)
    company_en: str | None = None
    language: Literal["en", "am"] = "en"
    category: str = "Professionals"
    category_id: int = 2
    location_en: str = "Addis Ababa"
    location_am: str = "አዲስ አበባ"
    employment_type: Literal["full_time", "part_time", "contract"] = "full_time"
    min_education: Literal["Diploma", "Bachelor", "Master", "Doctorate"] = "Bachelor"
    description_en: str = ""
    description_am: str = ""
    required_skills: list[RequiredSkill] = Field(default_factory=list)


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    reason: str = Field(min_length=3, max_length=500)


class Actor(BaseModel):
    role: Role
    name: str
    organization_id: str | None = None


DEMO_JOBS: list[dict[str, Any]] = [
    {
        "id": "job-0001",
        "organization_id": "org-demo",
        "language": "en",
        "category_id": 2,
        "category": "Professionals",
        "title": "Senior Software Engineer",
        "title_en": "Senior Software Engineer",
        "company": "Ethio Telecom",
        "company_en": "Ethio Telecom",
        "location_en": "Addis Ababa",
        "location_am": "አዲስ አበባ",
        "employment_type": "full_time",
        "min_education": "Bachelor",
        "posted_days_ago": 2,
        "description_en": "Build and maintain backend services, mentor junior engineers, and own service reliability.",
        "description_am": "የኋላ አገልግሎቶችን ይገንቡ፣ ጀማሪ መሐንዲሶችን ያሠለጥኑ እና የአገልግሎት አስተማማኝነትን ይጠብቁ።",
        "required_skills": [
            {"esco_id": "skl/c.6342", "label_en": "Python", "label_am": "ፓይዘን", "importance": 0.95, "min_years": 4},
            {"esco_id": "skl/c.6311", "label_en": "SQL", "label_am": "ኤስኪውኤል", "importance": 0.8, "min_years": 3},
            {"esco_id": "skl/c.6347", "label_en": "Cloud computing", "label_am": "የክላውድ ስሌት", "importance": 0.7, "min_years": 2},
            {"esco_id": "skl/c.6321", "label_en": "Linux administration", "label_am": "የሊኑክስ አስተዳደር", "importance": 0.6, "min_years": 2},
        ],
    },
    {
        "id": "job-0002",
        "organization_id": "org-demo",
        "language": "am",
        "category_id": 2,
        "category": "Professionals",
        "title": "የመረጃ ተንታኝ",
        "title_en": "Data Analyst",
        "company": "የኢትዮጵያ ንግድ ባንክ",
        "company_en": "Commercial Bank of Ethiopia",
        "location_en": "Addis Ababa",
        "location_am": "አዲስ አበባ",
        "employment_type": "full_time",
        "min_education": "Bachelor",
        "posted_days_ago": 5,
        "description_en": "Analyse transaction data, build dashboards, and support data-driven retail banking decisions.",
        "description_am": "የግብይት መረጃን ይተንትኑ፣ ዳሽቦርዶችን ይገንቡ እና በመረጃ ላይ የተመሠረቱ ውሳኔዎችን ይደግፉ።",
        "required_skills": [
            {"esco_id": "skl/c.6512", "label_en": "Data analysis", "label_am": "የመረጃ ትንተና", "importance": 0.95, "min_years": 3},
            {"esco_id": "skl/c.6311", "label_en": "SQL", "label_am": "ኤስኪውኤል", "importance": 0.85, "min_years": 2},
            {"esco_id": "skl/c.7211", "label_en": "Communication skills", "label_am": "የመግባቢያ ችሎታ", "importance": 0.6, "min_years": 1},
        ],
    },
    {
        "id": "job-0003",
        "organization_id": "org-demo",
        "language": "en",
        "category_id": 1,
        "category": "Managers",
        "title": "Project Manager",
        "title_en": "Project Manager",
        "company": "Ethiopian Airlines",
        "company_en": "Ethiopian Airlines",
        "location_en": "Addis Ababa",
        "location_am": "አዲስ አበባ",
        "employment_type": "full_time",
        "min_education": "Master",
        "posted_days_ago": 8,
        "description_en": "Lead cross-functional software delivery, manage stakeholders and budgets, and report to senior leadership.",
        "description_am": "የሶፍትዌር ፕሮጀክቶችን ይመሩ፣ ባለድርሻ አካላትን እና በጀቶችን ያስተዳድሩ።",
        "required_skills": [
            {"esco_id": "skl/c.7302", "label_en": "Project management", "label_am": "የፕሮጀክት አስተዳደር", "importance": 0.95, "min_years": 5},
            {"esco_id": "skl/c.7402", "label_en": "Team leadership", "label_am": "የቡድን አመራር", "importance": 0.85, "min_years": 4},
            {"esco_id": "skl/c.7211", "label_en": "Communication skills", "label_am": "የመግባቢያ ችሎታ", "importance": 0.7, "min_years": 3},
        ],
    },
    {
        "id": "job-0004",
        "organization_id": "org-demo",
        "language": "en",
        "category_id": 3,
        "category": "Technicians",
        "title": "Cloud DevOps Engineer",
        "title_en": "Cloud DevOps Engineer",
        "company": "Dashen Bank",
        "company_en": "Dashen Bank",
        "location_en": "Bahir Dar",
        "location_am": "ባሕር ዳር",
        "employment_type": "contract",
        "min_education": "Bachelor",
        "posted_days_ago": 1,
        "description_en": "Own CI/CD pipelines, cloud infrastructure, and observability for a digital-banking platform.",
        "description_am": "ለዲጂታል ባንክ መድረክ የCI/CD ቧንቧዎችን፣ የክላውድ መሠረተ ልማትን እና ክትትልን ይያዙ።",
        "required_skills": [
            {"esco_id": "skl/c.6347", "label_en": "Cloud computing", "label_am": "የክላውድ ስሌት", "importance": 0.95, "min_years": 3},
            {"esco_id": "skl/c.6321", "label_en": "Linux administration", "label_am": "የሊኑክስ አስተዳደር", "importance": 0.9, "min_years": 3},
            {"esco_id": "skl/c.6342", "label_en": "Python", "label_am": "ፓይዘን", "importance": 0.6, "min_years": 2},
        ],
    },
]


DEMO_APPLICATIONS: list[dict[str, str]] = [
    {
        "id": "app-demo-001",
        "job_id": "job-0001",
        "candidate_id": "cand-demo-001",
        "name": "Selam Assefa",
        "email": "selam@example.test",
        "language": "en",
        "resume_text": "Senior backend engineer with Python, SQL, AWS cloud, and Linux administration experience.",
        "status": "shortlisted",
    },
    {
        "id": "app-demo-002",
        "job_id": "job-0002",
        "candidate_id": "cand-demo-002",
        "name": "Hana Tesfaye",
        "email": "hana@example.test",
        "language": "en",
        "resume_text": "Data analyst with data analysis, SQL, Power BI dashboards and communication skills.",
        "status": "review_required",
    },
    {
        "id": "app-demo-003",
        "job_id": "job-0004",
        "candidate_id": "cand-demo-003",
        "name": "Biruktaw Shiferaw",
        "email": "biruktaw@example.test",
        "language": "en",
        "resume_text": "DevOps engineer experienced in cloud computing, Linux administration, Python, Docker and CI/CD.",
        "status": "screening",
    },
]


SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "python": ("python", "ፓይዘን"),
    "sql": ("sql", "mysql", "postgresql", "sqlite", "ኤስኪውኤል"),
    "cloud computing": ("cloud", "aws", "azure", "gcp", "ክላውድ"),
    "linux administration": ("linux", "ubuntu", "red hat", "ሊኑክስ"),
    "data analysis": ("data analysis", "data analyst", "analytics", "power bi", "tableau", "excel", "የመረጃ ትንተና"),
    "communication skills": ("communication", "presentation", "customer service", "መግባቢያ"),
    "project management": ("project management", "project manager", "agile", "scrum", "ፕሮጀክት አስተዳደር"),
    "team leadership": ("leadership", "team lead", "people management", "የቡድን አመራር"),
    "customer service": ("customer service", "customer support", "call centre", "የደንበኛ አገልግሎት"),
}


def init_db(target: DatabaseTarget, *, seed_demo: bool) -> None:
    with connect(target) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'published',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS candidates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                language TEXT NOT NULL,
                resume_text TEXT NOT NULL,
                skills_json TEXT NOT NULL,
                parse_status TEXT NOT NULL,
                review_required INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES jobs(id),
                candidate_id TEXT NOT NULL REFERENCES candidates(id),
                status TEXT NOT NULL,
                score REAL NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(job_id, candidate_id)
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id TEXT PRIMARY KEY,
                actor_name TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS applications_job_score ON applications(job_id, score DESC);
            CREATE INDEX IF NOT EXISTS applications_status ON applications(status);
            """
        )
        count = db.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        if count or not seed_demo:
            return
        now = utc_now()
        for job in DEMO_JOBS:
            db.execute(
                "INSERT INTO jobs(id, organization_id, payload, status, created_at, updated_at) VALUES(?,?,?,?,?,?)",
                (job["id"], job["organization_id"], json.dumps(job, ensure_ascii=False), "published", now, now),
            )
        for sample in DEMO_APPLICATIONS:
            job = next(j for j in DEMO_JOBS if j["id"] == sample["job_id"])
            skills = extract_skills(sample["resume_text"])
            result = score_application(sample["candidate_id"], sample["job_id"], sample["language"], skills, job)
            candidate_id = sample["candidate_id"]
            db.execute(
                "INSERT INTO candidates(id,name,email,language,resume_text,skills_json,parse_status,review_required,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (candidate_id, sample["name"], sample["email"], sample["language"], sample["resume_text"], json.dumps(skills), "heuristic", 1, now),
            )
            db.execute(
                "INSERT INTO applications(id,job_id,candidate_id,status,score,result_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                (sample["id"], sample["job_id"], candidate_id, sample["status"], result["score"], json.dumps(result), now, now),
            )
        audit(db, Actor(role="platform_admin", name="system"), "seeded_demo_data", "system", "demo", {"jobs": len(DEMO_JOBS), "applications": len(DEMO_APPLICATIONS)})


def audit(db: DatabaseConnection, actor: Actor, action: str, entity_type: str, entity_id: str, details: dict[str, Any]) -> None:
    db.execute(
        "INSERT INTO audit_log(id,actor_name,actor_role,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), actor.name, actor.role, action, entity_type, entity_id, json.dumps(details, ensure_ascii=False), utc_now()),
    )


def extract_skills(text: str) -> list[str]:
    normalised = text.lower()
    found: list[str] = []
    for skill, aliases in SKILL_ALIASES.items():
        if any(alias.lower() in normalised for alias in aliases):
            found.append(skill)
    return found


def detect_language(text: str) -> Literal["en", "am"]:
    geez = sum(1 for character in text if 0x1200 <= ord(character) <= 0x137F)
    return "am" if geez / max(1, len(text)) >= 0.05 else "en"


class QLoRAExplanationProvider:
    """Lazy, de-identified access to the trained Phi-3 QLoRA adapter.

    This provider is deliberately explanation-only. It receives neither a
    candidate name nor contact information, and its text is never used to set
    a score, ranking order, application status, or hiring decision.
    """

    model_name = "phi3-amen-qlora-adapter"
    mode = "experimental_explanation_only"

    def __init__(self, base_model: str, adapter_path: Path, max_new_tokens: int = 192) -> None:
        self.base_model = base_model
        self.adapter_path = adapter_path.expanduser().resolve()
        self.max_new_tokens = max_new_tokens
        self._slm: Any | None = None

    def _load(self) -> Any:
        if self._slm is not None:
            return self._slm
        if not self.adapter_path.exists():
            raise RuntimeError(f"QLoRA adapter path does not exist: {self.adapter_path}")
        pipeline_root = Path(__file__).resolve().parents[1] / "ai-pipeline"
        if str(pipeline_root) not in sys.path:
            sys.path.insert(0, str(pipeline_root))
        from slm.inference import SLM

        self._slm = SLM(self.base_model, self.adapter_path)
        return self._slm

    @staticmethod
    def _text(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        text = " ".join(value.split())
        return text[:1_200] if text else None

    def explain(self, *, candidate_id: str, language: str, skills: list[str], job: dict[str, Any]) -> dict[str, str]:
        candidate = {"id": candidate_id, "language": language, "skills": [{"label": skill} for skill in skills]}
        safe_job = {
            "id": job.get("id"),
            "title": job.get("title_en") or job.get("title"),
            "required_skills": [
                {"label": item.get("label_en"), "importance": item.get("importance"), "min_years": item.get("min_years")}
                for item in job.get("required_skills", [])
            ],
        }
        generated = self._load().explain(
            candidate, safe_job, language=language, graph_score=0.0, max_new=self.max_new_tokens
        )
        en = self._text(generated.get("explanation_en"))
        am = self._text(generated.get("explanation_am"))
        fallback = self._text(generated.get("explanation")) or self._text(generated.get("raw"))
        if fallback:
            if language == "am":
                am = am or fallback
            else:
                en = en or fallback
        return {key: value for key, value in {"explanation_en": en, "explanation_am": am}.items() if value}


def _default_qlora_provider() -> QLoRAExplanationProvider | None:
    if not env_flag("QLORA_EXPLANATIONS_ENABLED"):
        return None
    default_adapter = Path(__file__).resolve().parents[2] / "models" / "slm" / "phi3-amen-qlora-adapter"
    adapter = Path(os.getenv("QLORA_ADAPTER_PATH", str(default_adapter)))
    return QLoRAExplanationProvider(
        base_model=os.getenv("QLORA_BASE_MODEL", "microsoft/Phi-3-mini-4k-instruct"),
        adapter_path=adapter,
        max_new_tokens=int(os.getenv("QLORA_MAX_NEW_TOKENS", "192")),
    )


def score_application(
    candidate_id: str,
    job_id: str,
    language: str,
    skills: list[str],
    job: dict[str, Any],
    *,
    qlora_provider: Any | None = None,
) -> dict[str, Any]:
    """Return a transparent skill-overlap baseline, never a final employment decision."""
    required = job.get("required_skills", [])
    candidate_skills = {skill.lower() for skill in skills}
    matched = [skill for skill in required if skill["label_en"].lower() in candidate_skills]
    missing = [skill for skill in required if skill["label_en"].lower() not in candidate_skills]
    total_weight = sum(float(skill.get("importance", 1)) for skill in required) or 1
    overlap = sum(float(skill.get("importance", 1)) for skill in matched) / total_weight
    score = round(overlap * 100, 1)
    flags = ["manual_review_required", "real_cv_parser_not_validated"]
    if not skills:
        flags.append("insufficient_parse_coverage")
    if language == "am":
        flags.append("amharic_monitoring_required")
    matched_en = ", ".join(item["label_en"] for item in matched) or "no verified skills"
    missing_en = ", ".join(item["label_en"] for item in missing) or "none"
    matched_am = "፣ ".join(item.get("label_am") or item["label_en"] for item in matched) or "የተረጋገጠ ችሎታ የለም"
    missing_am = "፣ ".join(item.get("label_am") or item["label_en"] for item in missing) or "የለም"
    started = time.perf_counter()
    result: dict[str, Any] = {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "language": language,
        "score": score,
        "score_components": {"skill_overlap_baseline": round(overlap, 3)},
        "skill_overlap": round(overlap, 3),
        "missing_skills": [item["label_en"] for item in missing],
        "explanation_en": f"Decision-support baseline only. Verified skill coverage: {matched_en}. Missing: {missing_en}. A human reviewer must assess this application.",
        "explanation_am": f"ለውሳኔ ድጋፍ ብቻ የሚውል መነሻ መለኪያ ነው። የተረጋገጡ ችሎታዎች፦ {matched_am}። የጎደሉ፦ {missing_am}። ሰው ገምጋሚ ማመልከቻውን መመርመር አለበት።",
        "fairness_flags": flags,
        "shap_top": [["skill_overlap_baseline", round(overlap, 3)]],
        "timings_ms": {"parse": 0.0, "score": round((time.perf_counter() - started) * 1_000, 2), "total": 0.0},
        "pipeline_version": "safe-skill-baseline-1.1",
    }
    if qlora_provider is not None:
        explanation_started = time.perf_counter()
        try:
            generated = qlora_provider.explain(candidate_id=candidate_id, language=language, skills=skills, job=job)
            if generated:
                result.update({f"experimental_{key}": value for key, value in generated.items()})
                result["experimental_explanation_model"] = getattr(qlora_provider, "model_name", "configured-qlora-adapter")
                result["experimental_explanation_status"] = "available"
            else:
                result["experimental_explanation_status"] = "unavailable"
        except Exception:  # noqa: BLE001 - a non-critical model failure must not reject an application
            log.exception("QLoRA explanation generation failed without affecting the review-gated submission")
            result["experimental_explanation_status"] = "unavailable"
        result["experimental_explanation_mode"] = getattr(qlora_provider, "mode", "experimental_explanation_only")
        result["timings_ms"]["qlora_explanation"] = round((time.perf_counter() - explanation_started) * 1_000, 2)
    result["timings_ms"]["total"] = round((time.perf_counter() - started) * 1_000, 2)
    return result


def decode_resume(filename: str, content: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md"}:
        return content.decode("utf-8", errors="replace")
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
            return re.sub(r"<[^>]+>", " ", xml)
        except (KeyError, zipfile.BadZipFile) as exc:
            raise HTTPException(400, "The DOCX file could not be read") from exc
    if suffix == ".pdf":
        try:
            from PyPDF2 import PdfReader

            reader = PdfReader(io.BytesIO(content))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:  # noqa: BLE001 - user supplied PDF errors become 400s
            raise HTTPException(400, "The PDF could not be read; please upload a text-based PDF or DOCX") from exc
    raise HTTPException(400, "Only PDF, DOCX, TXT, and Markdown resumes are supported")


def load_job(db: DatabaseConnection, job_id: str) -> dict[str, Any]:
    row = db.execute("SELECT payload, status FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Job not found")
    job = json.loads(row["payload"])
    job["status"] = row["status"]
    return job


def job_summary(db: DatabaseConnection, row: Mapping[str, Any]) -> dict[str, Any]:
    job = json.loads(row["payload"])
    job["status"] = row["status"]
    job["application_count"] = db.execute("SELECT COUNT(*) AS n FROM applications WHERE job_id=?", (row["id"],)).fetchone()["n"]
    return job


def deployment_readiness(target: DatabaseTarget, demo_mode: bool) -> dict[str, Any]:
    """Expose actionable configuration checks without leaking secret values."""

    blockers: list[str] = []
    origins = [origin.strip() for origin in os.getenv("TALENT_PORTAL_ORIGINS", "").split(",") if origin.strip()]
    if demo_mode:
        blockers.append("TALENT_PORTAL_DEMO_MODE must be false for a public deployment")
    if target.dialect != "postgres":
        blockers.append("PORTAL_DATABASE_URL must point to managed PostgreSQL for a public deployment")
    if not origins or any(not origin.startswith("https://") for origin in origins):
        blockers.append("TALENT_PORTAL_ORIGINS must contain only explicit https:// origins")
    algorithm = os.getenv("TALENT_PORTAL_JWT_ALGORITHM", "RS256")
    if algorithm not in {"RS256", "ES256"}:
        blockers.append("TALENT_PORTAL_JWT_ALGORITHM must use an asymmetric algorithm (RS256 or ES256)")
    if not os.getenv("TALENT_PORTAL_JWT_PUBLIC_KEY", "").strip():
        blockers.append("TALENT_PORTAL_JWT_PUBLIC_KEY is required for non-demo role authentication")
    if not os.getenv("TALENT_PORTAL_JWT_ISSUER", "").strip():
        blockers.append("TALENT_PORTAL_JWT_ISSUER is required for non-demo role authentication")
    if not os.getenv("TALENT_PORTAL_JWT_AUDIENCE", "").strip():
        blockers.append("TALENT_PORTAL_JWT_AUDIENCE is required for non-demo role authentication")
    return {"ready": not blockers, "database": target.dialect, "blockers": blockers}


def authenticated_actor(credentials: HTTPAuthorizationCredentials) -> Actor:
    """Validate an externally issued JWT for the non-demo portal API."""

    key = os.getenv("TALENT_PORTAL_JWT_PUBLIC_KEY", "").replace("\\n", "\n").strip()
    issuer = os.getenv("TALENT_PORTAL_JWT_ISSUER", "").strip()
    audience = os.getenv("TALENT_PORTAL_JWT_AUDIENCE", "").strip()
    algorithm = os.getenv("TALENT_PORTAL_JWT_ALGORITHM", "RS256").strip()
    if not key or not issuer or not audience:
        raise HTTPException(503, "Authentication is not configured for this deployment")
    if algorithm not in {"RS256", "ES256"}:
        raise HTTPException(503, "Non-demo authentication requires RS256 or ES256")
    try:
        from jose import JWTError, jwt

        claims = jwt.decode(
            credentials.credentials,
            key,
            algorithms=[algorithm],
            issuer=issuer,
            audience=audience,
        )
    except (JWTError, ValueError) as exc:
        raise HTTPException(401, "Invalid or expired authentication token") from exc
    candidates = [claims.get("talent_role"), claims.get("role")]
    roles_claim = claims.get("roles", [])
    if isinstance(roles_claim, str):
        candidates.append(roles_claim)
    elif isinstance(roles_claim, list):
        candidates.extend(str(item) for item in roles_claim)
    valid_roles = {"candidate", "recruiter", "reviewer", "organization_admin", "platform_admin"}
    role = next((item for item in candidates if item in valid_roles), None)
    if role is None:
        raise HTTPException(403, "The token does not include a permitted Talent Portal role")
    name = str(claims.get("name") or claims.get("preferred_username") or claims.get("email") or claims.get("sub") or "authenticated-user")[:160]
    organization_id = claims.get("organization_id")
    if organization_id is not None:
        organization_id = str(organization_id)[:160]
    if role in {"recruiter", "organization_admin"} and not organization_id:
        raise HTTPException(403, "Recruiter and organization-admin tokens require organization_id")
    return Actor(role=role, name=name, organization_id=organization_id)


def create_app(
    db_path: Path | str | DatabaseTarget | None = None,
    demo_mode: bool | None = None,
    qlora_provider: Any | None = None,
) -> FastAPI:
    target = database_target(db_path)
    is_demo = demo_mode if demo_mode is not None else os.getenv("TALENT_PORTAL_DEMO_MODE", "false").lower() == "true"
    init_db(target, seed_demo=is_demo)
    provider = qlora_provider if qlora_provider is not None else _default_qlora_provider()

    app = FastAPI(title="Talent Portal API", version="1.1.0")
    app.state.database = target
    app.state.demo_mode = is_demo
    app.state.qlora_provider = provider
    app.state.deployment_readiness = deployment_readiness(target, is_demo)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in os.getenv("TALENT_PORTAL_ORIGINS", "http://localhost:3200,http://localhost:3000").split(",")],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Talent-Role", "X-Talent-Actor"],
    )

    @app.middleware("http")
    async def security_headers(request: Any, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        return response

    def db_connection() -> Iterator[DatabaseConnection]:
        with connect(app.state.database) as db:
            yield db

    bearer = HTTPBearer(auto_error=False)

    def current_actor(
        x_talent_role: Role | None = Header(default=None),
        x_talent_actor: str | None = Header(default=None),
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    ) -> Actor:
        if app.state.demo_mode:
            return Actor(role=x_talent_role or "candidate", name=x_talent_actor or "local-demo", organization_id="org-demo")
        if credentials is None:
            raise HTTPException(401, "A bearer token is required for this action")
        return authenticated_actor(credentials)

    def require(*roles: Role):
        def dependency(actor: Actor = Depends(current_actor)) -> Actor:
            if actor.role not in roles:
                raise HTTPException(403, "This action requires a higher-privilege role")
            return actor
        return dependency

    def require_job_access(actor: Actor, job: dict[str, Any]) -> None:
        if actor.role in {"recruiter", "organization_admin"} and actor.organization_id != job.get("organization_id"):
            raise HTTPException(403, "This job belongs to a different organization")

    @app.get("/health")
    def health() -> dict[str, Any]:
        with connect(app.state.database) as db:
            jobs = db.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        return {
            "status": "ok",
            "service": "talent-portal-api",
            "demo_mode": app.state.demo_mode,
            "jobs": jobs,
            "deployment_ready": app.state.deployment_readiness["ready"],
        }

    @app.get("/health/ready")
    def readiness() -> dict[str, Any]:
        return app.state.deployment_readiness

    @app.get("/api/v1/meta")
    def meta() -> dict[str, Any]:
        return {
            "name": "Talent Portal",
            "demo_mode": app.state.demo_mode,
            "decision_support": True,
            "automatic_rejection_enabled": False,
            "parser_limitations": "Real-CV skill coverage has not yet met the required deployment threshold; manual review is mandatory.",
            "pipeline_version": "safe-skill-baseline-1.1",
            "qlora_explanation": {
                "configured": app.state.qlora_provider is not None,
                "mode": "experimental_explanation_only",
                "affects_score_or_status": False,
            },
            "deployment_ready": app.state.deployment_readiness["ready"],
        }

    @app.get("/api/v1/jobs")
    def list_jobs(db: DatabaseConnection = Depends(db_connection)) -> list[dict[str, Any]]:
        rows = db.execute("SELECT id,payload,status FROM jobs WHERE status='published' ORDER BY created_at DESC").fetchall()
        return [job_summary(db, row) for row in rows]

    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str, db: DatabaseConnection = Depends(db_connection)) -> dict[str, Any]:
        return load_job(db, job_id)

    @app.post("/api/v1/jobs", status_code=201)
    def post_job(
        payload: JobCreate,
        actor: Actor = Depends(require("recruiter", "organization_admin", "platform_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> dict[str, Any]:
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        job = payload.model_dump()
        job.update(
            {
                "id": job_id,
                "organization_id": actor.organization_id or "org-platform",
                "title_en": payload.title_en or payload.title,
                "company_en": payload.company_en or payload.company,
                "posted_days_ago": 0,
                "required_skills": [item.model_dump() for item in payload.required_skills],
                "status": "published",
            }
        )
        now = utc_now()
        db.execute(
            "INSERT INTO jobs(id, organization_id, payload, status, created_at, updated_at) VALUES(?,?,?,?,?,?)",
            (job_id, job["organization_id"], json.dumps(job, ensure_ascii=False), "published", now, now),
        )
        audit(db, actor, "created_job", "job", job_id, {"title": job["title"], "required_skill_count": len(job["required_skills"])})
        return job

    @app.post("/api/v1/jobs/{job_id}/applications", status_code=201)
    async def submit_application(
        job_id: str,
        candidate_name: str = Form(..., min_length=2, max_length=120),
        candidate_email: str = Form(..., min_length=3, max_length=254),
        resume: UploadFile = File(...),
        db: DatabaseConnection = Depends(db_connection),
    ) -> dict[str, Any]:
        job = load_job(db, job_id)
        if job["status"] != "published":
            raise HTTPException(409, "Applications are not open for this job")
        if not resume.filename:
            raise HTTPException(400, "A resume file is required")
        content = await resume.read()
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(413, "Resume file is too large; the limit is 10 MB")
        resume_text = decode_resume(resume.filename, content).strip()
        language = detect_language(resume_text)
        skills = extract_skills(resume_text)
        candidate_id = f"candidate-{uuid.uuid4().hex[:12]}"
        application_id = f"application-{uuid.uuid4().hex[:12]}"
        result = score_application(candidate_id, job_id, language, skills, job, qlora_provider=app.state.qlora_provider)
        now = utc_now()
        db.execute(
            "INSERT INTO candidates(id,name,email,language,resume_text,skills_json,parse_status,review_required,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (candidate_id, candidate_name, candidate_email.lower(), language, resume_text, json.dumps(skills), "heuristic", 1, now),
        )
        db.execute(
            "INSERT INTO applications(id,job_id,candidate_id,status,score,result_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (application_id, job_id, candidate_id, "review_required", result["score"], json.dumps(result, ensure_ascii=False), now, now),
        )
        audit(db, Actor(role="candidate", name=candidate_email.lower()), "submitted_application", "application", application_id, {"job_id": job_id, "filename": Path(resume.filename).name, "manual_review_required": True})
        return {
            "id": application_id,
            "status": "review_required",
            "candidate_id": candidate_id,
            "match": result,
            "message": "Application received. It has been sent to a human reviewer; no automated employment decision was made.",
        }

    @app.get("/api/v1/recruiter/jobs")
    def recruiter_jobs(
        actor: Actor = Depends(require("recruiter", "organization_admin", "platform_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> list[dict[str, Any]]:
        if actor.role in {"platform_admin", "reviewer"}:
            rows = db.execute("SELECT id,payload,status FROM jobs ORDER BY created_at DESC").fetchall()
        else:
            rows = db.execute("SELECT id,payload,status FROM jobs WHERE organization_id=? ORDER BY created_at DESC", (actor.organization_id,)).fetchall()
        return [job_summary(db, row) for row in rows]

    @app.get("/api/v1/recruiter/jobs/{job_id}/rankings")
    def rankings(
        job_id: str,
        actor: Actor = Depends(require("recruiter", "reviewer", "organization_admin", "platform_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> dict[str, Any]:
        job = load_job(db, job_id)
        require_job_access(actor, job)
        rows = db.execute(
            """
            SELECT a.id AS application_id, a.status, a.created_at AS submitted_at, a.result_json,
                   c.id AS candidate_id, c.name, c.language, c.skills_json
            FROM applications a JOIN candidates c ON c.id=a.candidate_id
            WHERE a.job_id=? ORDER BY a.score DESC, a.created_at ASC
            """,
            (job_id,),
        ).fetchall()
        candidates: list[dict[str, Any]] = []
        for row in rows:
            result = json.loads(row["result_json"])
            candidates.append(
                {
                    "application_id": row["application_id"],
                    "status": row["status"],
                    "submitted_at": row["submitted_at"],
                    "candidate": {
                        "id": row["candidate_id"],
                        "name": row["name"],
                        "language": row["language"],
                        "headline_en": "Application awaiting human review",
                        "headline_am": "ማመልከቻው የሰው ግምገማ በመጠበቅ ላይ ነው",
                        "years_experience": 0,
                        "education": "Bachelor",
                        "skills": [{"label_en": skill, "label_am": skill, "years": 0} for skill in json.loads(row["skills_json"])],
                        "certifications": [],
                    },
                    "result": result,
                }
            )
        return {"job": job, "candidates": candidates, "decision_support_notice": "Scores are triage evidence only. Review is required before any hiring action."}

    @app.get("/api/v1/admin/dashboard")
    def admin_dashboard(
        actor: Actor = Depends(require("platform_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> dict[str, Any]:
        jobs = db.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        applications = db.execute("SELECT COUNT(*) AS n FROM applications").fetchone()["n"]
        review_queue = db.execute("SELECT COUNT(*) AS n FROM applications WHERE status='review_required'").fetchone()["n"]
        candidates = db.execute("SELECT COUNT(*) AS n FROM candidates").fetchone()["n"]
        return {
            "metrics": {"jobs": jobs, "applications": applications, "review_queue": review_queue, "candidates": candidates},
            "safety": {"automatic_rejection_enabled": False, "manual_review_required": True, "parser_real_cv_coverage": 0.133},
            "model": {
                "name": "phi3-amen-qlora-adapter",
                "version": "1",
                "registry": "MLflow",
                "serving_status": "experimental explanation-only" if app.state.qlora_provider else "registered; disabled by default",
                "affects_score_or_status": False,
            },
        }

    @app.get("/api/v1/admin/applications")
    def admin_applications(
        status: ApplicationStatus | None = Query(default=None),
        actor: Actor = Depends(require("platform_admin", "reviewer", "organization_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> list[dict[str, Any]]:
        query = """
            SELECT a.id, a.job_id, a.status, a.score, a.created_at, c.name, c.email, c.language,
                   j.payload AS job_payload
            FROM applications a JOIN candidates c ON c.id=a.candidate_id JOIN jobs j ON j.id=a.job_id
        """
        values: tuple[Any, ...] = ()
        if actor.role == "organization_admin":
            query += " WHERE j.organization_id=?"
            values = (actor.organization_id,)
        if status:
            query += " AND a.status=?" if values else " WHERE a.status=?"
            values = (*values, status)
        query += " ORDER BY a.created_at DESC"
        rows = db.execute(query, values).fetchall()
        return [
            {
                "id": row["id"], "job_id": row["job_id"], "job_title": json.loads(row["job_payload"])["title_en"],
                "candidate_name": row["name"], "candidate_email": row["email"], "language": row["language"],
                "status": row["status"], "score": row["score"], "submitted_at": row["created_at"],
            }
            for row in rows
        ]

    @app.patch("/api/v1/admin/applications/{application_id}/status")
    def update_application_status(
        application_id: str,
        update: ApplicationStatusUpdate,
        actor: Actor = Depends(require("platform_admin", "reviewer", "organization_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> dict[str, Any]:
        existing = db.execute(
            "SELECT a.id,a.status,j.organization_id FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.id=?",
            (application_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(404, "Application not found")
        if actor.role == "organization_admin" and actor.organization_id != existing["organization_id"]:
            raise HTTPException(403, "This application belongs to a different organization")
        db.execute("UPDATE applications SET status=?,updated_at=? WHERE id=?", (update.status, utc_now(), application_id))
        audit(db, actor, "updated_application_status", "application", application_id, {"from": existing["status"], "to": update.status, "reason": update.reason})
        return {"id": application_id, "status": update.status, "review_reason": update.reason}

    @app.get("/api/v1/admin/audit")
    def audit_entries(
        limit: int = Query(default=50, ge=1, le=200),
        actor: Actor = Depends(require("platform_admin")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> list[dict[str, Any]]:
        rows = db.execute("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [{**row_dict(row), "details": json.loads(row["details_json"])} for row in rows]

    @app.get("/api/v1/admin/graph/jobs/{job_id}")
    def job_graph(
        job_id: str,
        actor: Actor = Depends(require("platform_admin", "reviewer", "organization_admin", "recruiter")),
        db: DatabaseConnection = Depends(db_connection),
    ) -> dict[str, Any]:
        job = load_job(db, job_id)
        require_job_access(actor, job)
        nodes = [{"id": job_id, "label": job["title_en"], "type": "Job"}]
        edges: list[dict[str, str]] = []
        for skill in job["required_skills"]:
            skill_id = f"skill:{skill['label_en'].lower()}"
            nodes.append({"id": skill_id, "label": skill["label_en"], "type": "Skill"})
            edges.append({"source": job_id, "target": skill_id, "type": "REQUIRES_SKILL"})
        candidate_rows = db.execute(
            "SELECT c.id,c.name,c.skills_json FROM applications a JOIN candidates c ON c.id=a.candidate_id WHERE a.job_id=?",
            (job_id,),
        ).fetchall()
        for candidate in candidate_rows:
            nodes.append({"id": candidate["id"], "label": candidate["name"], "type": "Candidate"})
            edges.append({"source": candidate["id"], "target": job_id, "type": "APPLIED_TO"})
            for skill in json.loads(candidate["skills_json"]):
                skill_id = f"skill:{skill.lower()}"
                if any(node["id"] == skill_id for node in nodes):
                    edges.append({"source": candidate["id"], "target": skill_id, "type": "HAS_SKILL"})
        return {"job_id": job_id, "nodes": nodes, "edges": edges, "source": "transactional projection; Neo4j synchronization is a separate deployment concern"}

    return app


app = create_app()
