r"""
Synthetic bilingual (Amharic / English) résumé generator.

I generate 10 000 résumés stratified 80 % English / 20 % Amharic, drawing from
the Kaggle field distributions and the ESCO skill ontology. GPT-4-turbo is
optional (template fallback works offline).

Anti-leakage design (T0.2): 12 role-conditioned narrative templates per
language, curated Ethiopian identity banks (Faker has no am_ET locale),
character-level noise injection in narratives, English↔Amharic
code-switching of job titles, and varied section headers — so an NER model
cannot memorise a single fixed template.

Output structure:
    data/synthetic/{train,dev,test}/{en,am}/<id>.json

Usage:
    python -m scripts.dataset.generate_synthetic_resumes `
        --n 10000 --am-fraction 0.20 `
        --output .\data\synthetic --seed 1729
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants & resources
# ---------------------------------------------------------------------------

ISCO_CATEGORIES = {
    1: "Managers",
    2: "Professionals",
    3: "Technicians",
    4: "Clerical Support",
    5: "Service & Sales",
    6: "Skilled Agricultural",
    7: "Crafts & Trades",
    8: "Plant & Machine Operators",
    9: "Elementary Occupations",
}

CATEGORY_PRIORS = [0.118, 0.342, 0.210, 0.081, 0.069, 0.012, 0.049, 0.061, 0.058]

EDUCATION_LEVELS = ["Diploma", "Bachelor", "Master", "Doctorate"]
EDUCATION_PRIORS = [0.194, 0.531, 0.222, 0.053]

ETHIOPIAN_INSTITUTIONS = [
    ("Addis Ababa University", "አዲስ አበባ ዩኒቨርሲቲ"),
    ("Bahir Dar University", "ባህር ዳር ዩኒቨርሲቲ"),
    ("Mekelle University", "መቐለ ዩኒቨርሲቲ"),
    ("Hawassa University", "ሐዋሳ ዩኒቨርሲቲ"),
    ("Jimma University", "ጅማ ዩኒቨርሲቲ"),
    ("Adama Science & Technology University", "አዳማ ሳይንስ እና ቴክኖሎጂ ዩኒቨርሲቲ"),
    ("Arba Minch University", "አርባ ምንጭ ዩኒቨርሲቲ"),
]

ETHIOPIAN_COMPANIES = [
    ("Ethio Telecom", "ኢትዮ ቴሌኮም"),
    ("Commercial Bank of Ethiopia", "የኢትዮጵያ ንግድ ባንክ"),
    ("Ethiopian Airlines", "የኢትዮጵያ አየር መንገድ"),
    ("Awash Bank", "አዋሽ ባንክ"),
    ("Dashen Bank", "ዳሸን ባንክ"),
    ("MOENCO", "ሞዕንኮ"),
    ("Addis Ababa City Administration", "የአዲስ አበባ ከተማ አስተዳደር"),
    ("UNDP Ethiopia", "ዩኤንዲፒ ኢትዮጵያ"),
]

ESCO_SKILLS = [
    {"esco_id": "skl/c.6342", "label_en": "Python", "label_am": "ፓይዘን",
     "category_weights": [0.05, 0.40, 0.30, 0.05, 0.05, 0.0, 0.05, 0.10, 0.0]},
    {"esco_id": "skl/c.6311", "label_en": "SQL", "label_am": "ኤስኪውኤል",
     "category_weights": [0.10, 0.40, 0.20, 0.10, 0.05, 0.0, 0.05, 0.10, 0.0]},
    {"esco_id": "skl/c.7302", "label_en": "Project management", "label_am": "የፕሮጀክት አስተዳደር",
     "category_weights": [0.50, 0.20, 0.10, 0.10, 0.05, 0.0, 0.0, 0.05, 0.0]},
    {"esco_id": "skl/c.4214", "label_en": "Customer service", "label_am": "የደንበኛ አገልግሎት",
     "category_weights": [0.05, 0.10, 0.05, 0.20, 0.40, 0.0, 0.0, 0.10, 0.10]},
    {"esco_id": "skl/c.6512", "label_en": "Data analysis", "label_am": "የመረጃ ትንተና",
     "category_weights": [0.10, 0.50, 0.20, 0.05, 0.05, 0.0, 0.0, 0.10, 0.0]},
    {"esco_id": "skl/c.7211", "label_en": "Communication skills", "label_am": "የመግባቢያ ችሎታ",
     "category_weights": [0.20, 0.20, 0.10, 0.10, 0.20, 0.05, 0.05, 0.05, 0.05]},
    {"esco_id": "skl/c.6321", "label_en": "Linux administration", "label_am": "የሊኑክስ አስተዳደር",
     "category_weights": [0.05, 0.30, 0.55, 0.0, 0.0, 0.0, 0.05, 0.05, 0.0]},
    {"esco_id": "skl/c.6347", "label_en": "Cloud computing", "label_am": "የክላውድ ስሌት",
     "category_weights": [0.05, 0.50, 0.40, 0.0, 0.0, 0.0, 0.0, 0.05, 0.0]},
    {"esco_id": "skl/c.7402", "label_en": "Team leadership", "label_am": "የቡድን አመራር",
     "category_weights": [0.50, 0.20, 0.10, 0.05, 0.05, 0.05, 0.05, 0.0, 0.0]},
    {"esco_id": "skl/c.6422", "label_en": "Web development", "label_am": "የድር ልማት",
     "category_weights": [0.05, 0.50, 0.30, 0.05, 0.0, 0.0, 0.05, 0.05, 0.0]},
]

ESCO_CERTIFICATIONS = [
    ("PMP", "ፒኤምፒ"),
    ("AWS Certified Solutions Architect", "AWS ሰርቲፋይድ"),
    ("Cisco CCNA", "ሲስኮ ሲሲኤንኤ"),
    ("Microsoft Azure Fundamentals", "ማይክሮሶፍት አዙር"),
    ("Six Sigma Green Belt", "ስድስት ሲግማ"),
    ("ACCA", "አሲሲኤ"),
]

LANGUAGES_ENA = ["English", "Amharic", "Afaan Oromo", "Tigrinya", "French", "Arabic"]
LANGUAGES_AMH = ["እንግሊዝኛ", "አማርኛ", "ኦሮምኛ", "ትግርኛ", "ፈረንሳይኛ", "ዓረብኛ"]

# --- Identity banks (Faker has no am_ET locale — it raises AttributeError) ---

ETHIOPIAN_FIRST_NAMES = [
    ("አበበ", "Abebe"), ("አልማዝ", "Almaz"), ("ተስፋዬ", "Tesfaye"), ("ሙሉጌታ", "Mulugeta"),
    ("ሠናይት", "Senait"), ("ብርሃኑ", "Berhanu"), ("ፍሬህይወት", "Frehiwot"), ("ዳዊት", "Dawit"),
    ("ሄለን", "Helen"), ("ዮሐንስ", "Yohannes"), ("መሠረት", "Meseret"), ("ቴዎድሮስ", "Tewodros"),
    ("ሂሩት", "Hirut"), ("ግርማ", "Girma"), ("እየሩሳሌም", "Eyerusalem"), ("ሳሙኤል", "Samuel"),
    ("ሊያ", "Liya"), ("ናትናኤል", "Natnael"), ("ብርቱካን", "Birtukan"), ("ሰለሞን", "Solomon"),
    ("ሩት", "Ruth"), ("ኤፍሬም", "Efrem"), ("ሜሮን", "Meron"), ("ቢኒያም", "Biniam"),
]

ETHIOPIAN_FATHER_NAMES = [
    ("ከበደ", "Kebede"), ("ለማ", "Lemma"), ("ኃይሉ", "Hailu"), ("በቀለ", "Bekele"),
    ("ደስታ", "Desta"), ("አሰፋ", "Assefa"), ("ታደሰ", "Tadesse"), ("ነጋሽ", "Negash"),
    ("አየለ", "Ayele"), ("ወርቁ", "Worku"), ("ዘውዴ", "Zewde"), ("ሽፈራው", "Shiferaw"),
    ("መንግስቱ", "Mengistu"), ("አለሙ", "Alemu"), ("ተፈራ", "Tefera"), ("ገብረማርያም", "Gebremariam"),
]

ETHIOPIAN_ADDRESSES = [
    ("አዲስ አበባ፣ ቦሌ ክፍለ ከተማ", "Bole Sub-city, Addis Ababa"),
    ("አዲስ አበባ፣ የካ ክፍለ ከተማ", "Yeka Sub-city, Addis Ababa"),
    ("አዲስ አበባ፣ ቂርቆስ ክፍለ ከተማ", "Kirkos Sub-city, Addis Ababa"),
    ("አዲስ አበባ፣ አራዳ ክፍለ ከተማ", "Arada Sub-city, Addis Ababa"),
    ("አዲስ አበባ፣ ንፋስ ስልክ ላፍቶ ክፍለ ከተማ", "Nifas Silk-Lafto Sub-city, Addis Ababa"),
    ("አዳማ", "Adama"), ("ባህር ዳር", "Bahir Dar"), ("መቐለ", "Mekelle"),
    ("ሐዋሳ", "Hawassa"), ("ጅማ", "Jimma"), ("ድሬዳዋ", "Dire Dawa"), ("ጎንደር", "Gondar"),
]

EMAIL_DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "ethionet.et"]

# --- Narrative template banks (12 per language, role-conditioned slots) ---

EN_NARRATIVES = [
    "As a {title} at {company}, I delivered multiple projects on schedule and mentored junior team members.",
    "Led cross-functional initiatives as {title}, improving process efficiency and reducing operational costs.",
    "During {years} years as {title}, I coordinated stakeholder communication and exceeded quarterly targets.",
    "Responsible for planning and executing key deliverables at {company}; recognised for consistent quality.",
    "Drove data-informed decision making in the {title} role, producing regular reports for senior management.",
    "Designed and implemented new workflows at {company}, cutting turnaround time significantly.",
    "Managed client relationships and resolved escalations as {title}, maintaining high satisfaction scores.",
    "Trained and onboarded new staff while serving as {title}; authored internal documentation and guidelines.",
    "Oversaw quality assurance for team deliverables at {company} and enforced compliance standards.",
    "Contributed to strategic planning as {title}, identifying growth opportunities across departments.",
    "Handled budgeting and resource allocation for projects at {company} during my {years}-year tenure.",
    "Collaborated with international partners as {title}, aligning local operations with global standards.",
]

AM_NARRATIVES = [
    "በ{company} ውስጥ እንደ {title} በመሥራት የተለያዩ ፕሮጀክቶችን መርቻለሁ፤ የቡድን አባላትንም አሰልጥኛለሁ።",
    "ለ{years} ዓመታት በ{title} ኃላፊነት የሥራ ሂደቶችን አቀላጥፌ የአሠራር ወጪን ቀንሻለሁ።",
    "እንደ {title} ዕቅዶችን አዘጋጅቼ ተግባራዊ አድርጌያለሁ፤ ውጤቶችንም ለከፍተኛ አመራር ሪፖርት አቅርቤያለሁ።",
    "በ{company} አዳዲስ የአሠራር ዘዴዎችን በመቅረጽ የምርታማነት ዕድገት አስመዝግቤያለሁ።",
    "የ{title} ኃላፊነቶችን በብቃት ተወጥቼ ከባለድርሻ አካላት ጋር በቅርበት ሠርቻለሁ።",
    "እንደ {title} ውስብስብ ችግሮችን ፈትቻለሁ፤ የፕሮጀክት ጊዜ አጠባበቅንም አሻሽያለሁ።",
    "በ{company} የ{title} ቦታ ላይ ቡድኖችን አስተባብሬ ግቦችን በተያዘላቸው ጊዜ አሳክቻለሁ።",
    "ለ{title} ሚና የሚያስፈልጉ ቴክኒካዊ ሰነዶችን አዘጋጅቻለሁ፤ ለባልደረቦቼም ስልጠና ሰጥቻለሁ።",
    "የጥራት ደረጃዎችን ጠብቄ ሥራዎችን በወቅቱ አስረክቤያለሁ፤ የደንበኞችን እርካታም ከፍ አድርጌያለሁ።",
    "በ{title} ኃላፊነቴ የመረጃ ትንተና በማካሄድ የውሳኔ አሰጣጥ ሂደትን ደግፌያለሁ።",
    "በ{company} ለ{years} ዓመታት ስሠራ የበጀት አያያዝንና የሀብት ድልድልን መርቻለሁ።",
    "እንደ {title} ከዓለም አቀፍ አጋሮች ጋር በመተባበር የአካባቢውን አሠራር ከዓለም አቀፍ ደረጃዎች ጋር አጣጥሜያለሁ።",
]

# --- Section-header variants (anti-leakage: layout varies across résumés) ---

HEADERS = {
    "am": {
        "edu": ["ትምህርት", "የትምህርት ዳራ", "የትምህርት ሁኔታ"],
        "exp": ["ልምድ", "የሥራ ልምድ", "የሙያ ልምድ"],
        "skills": ["ችሎታዎች", "ክህሎቶች", "ሙያዊ ችሎታዎች"],
        "cert": ["የምስክር ወረቀቶች", "ሰርተፍኬቶች"],
        "lang": ["ቋንቋዎች", "የቋንቋ ችሎታ"],
    },
    "en": {
        "edu": ["EDUCATION", "Education", "ACADEMIC BACKGROUND"],
        "exp": ["EXPERIENCE", "WORK EXPERIENCE", "Professional Experience"],
        "skills": ["SKILLS", "KEY SKILLS", "Core Competencies"],
        "cert": ["CERTIFICATIONS", "CERTIFICATES"],
        "lang": ["LANGUAGES", "Language Proficiency"],
    },
}


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class Education:
    institution: str
    institution_en: str
    degree: str
    start: int
    end: int
    gpa: Optional[float]


@dataclass
class Experience:
    company: str
    company_en: str
    title: str
    title_en: str
    start: str
    end: str
    narrative: str
    narrative_en: str


@dataclass
class Skill:
    esco_id: str
    label_en: str
    label_am: str
    years: int


@dataclass
class Resume:
    id: str
    language: str
    category_id: int
    name: str
    email: str
    phone: str
    address: str
    education: list[Education]
    experience: list[Experience]
    skills: list[Skill]
    certifications: list[str]
    languages: list[str]
    plaintext: str
    markdown: str
    bio_tags: list[tuple[int, int, str]] = field(default_factory=list)


# ---------------------------------------------------------------------------

class ResumeGenerator:
    def __init__(self, seed: int = 1729, openai_client=None,
                 noise_rate: float = 0.20) -> None:
        self.rng = random.Random(seed)
        self.noise_rate = noise_rate
        self.openai_client = openai_client
        self.skill_index = ESCO_SKILLS

    def _sample_category(self) -> int:
        return self.rng.choices(range(1, 10), weights=CATEGORY_PRIORS, k=1)[0]

    def _sample_education_level(self) -> str:
        return self.rng.choices(EDUCATION_LEVELS, weights=EDUCATION_PRIORS, k=1)[0]

    def _sample_skills(self, category_id: int, k: int) -> list[Skill]:
        idx = category_id - 1
        weights = [s["category_weights"][idx] for s in self.skill_index]
        if sum(weights) == 0:
            weights = [1.0] * len(self.skill_index)
        chosen = self.rng.choices(self.skill_index, weights=weights,
                                   k=min(k, len(self.skill_index)))
        seen, out = set(), []
        for s in chosen:
            if s["esco_id"] in seen:
                continue
            seen.add(s["esco_id"])
            out.append(Skill(esco_id=s["esco_id"], label_en=s["label_en"],
                             label_am=s["label_am"], years=self.rng.randint(1, 12)))
        return out

    def _make_education(self, language: str, level: str, n: int = 1) -> list[Education]:
        out: list[Education] = []
        end = self.rng.randint(2018, 2026)
        for _ in range(n):
            inst_en, inst_am = self.rng.choice(ETHIOPIAN_INSTITUTIONS)
            duration = {"Diploma": 2, "Bachelor": 4, "Master": 2, "Doctorate": 4}[level]
            out.append(Education(
                institution=inst_am if language == "am" else inst_en,
                institution_en=inst_en,
                degree=f"{level} of "
                       f"{self.rng.choice(['Computer Science', 'Engineering', 'Business', 'Statistics', 'Economics'])}",
                start=end - duration,
                end=end,
                gpa=round(self.rng.uniform(2.5, 4.0), 2) if self.rng.random() > 0.18 else None,
            ))
            end -= duration + 1
            level = "Bachelor" if level in {"Master", "Doctorate"} else "Diploma"
        return out

    def _make_experience(self, language: str, n: int) -> list[Experience]:
        out: list[Experience] = []
        cur_year = 2026
        for _ in range(n):
            comp_en, comp_am = self.rng.choice(ETHIOPIAN_COMPANIES)
            title_en = self.rng.choice(["Software Engineer", "Data Analyst", "Project Manager",
                                         "Senior Developer", "Team Lead", "Consultant",
                                         "Operations Officer"])
            title_am = {"Software Engineer": "የሶፍትዌር መሐንዲስ",
                        "Data Analyst": "የመረጃ ተንታኝ",
                        "Project Manager": "የፕሮጀክት ሥራ አስኪያጅ",
                        "Senior Developer": "ከፍተኛ ገንቢ",
                        "Team Lead": "የቡድን መሪ",
                        "Consultant": "አማካሪ",
                        "Operations Officer": "የኦፕሬሽን ኦፊሰር"}[title_en]
            duration = self.rng.randint(1, 6)
            start_year = cur_year - duration
            narrative_en = self._narrative(title_en, "en", company=comp_en, years=duration)
            narrative_am = self._narrative(title_am, "am", company=comp_am,
                                           years=duration, alt_title=title_en)
            out.append(Experience(
                company=comp_am if language == "am" else comp_en,
                company_en=comp_en,
                title=title_am if language == "am" else title_en,
                title_en=title_en,
                start=f"{start_year}-01",
                end="present" if cur_year == 2026 else f"{cur_year}-12",
                narrative=narrative_am if language == "am" else narrative_en,
                narrative_en=narrative_en,
            ))
            cur_year = start_year - 1
            if cur_year < 2010:
                break
        return out

    def _narrative(self, title: str, language: str, company: str = "",
                   years: int = 1, alt_title: Optional[str] = None) -> str:
        if self.openai_client is not None:
            return self._narrative_gpt(title, language)
        return self._narrative_template(title, language, company, years, alt_title)

    def _narrative_template(self, title: str, language: str, company: str = "",
                            years: int = 1, alt_title: Optional[str] = None) -> str:
        # Code-switching: real Amharic résumés often keep the English job title.
        if language == "am" and alt_title and self.rng.random() < 0.15:
            title = alt_title
        bank = AM_NARRATIVES if language == "am" else EN_NARRATIVES
        text = self.rng.choice(bank).format(title=title, company=company, years=years)
        if self.rng.random() < self.noise_rate:
            text = self._inject_noise(text)
        return text

    def _inject_noise(self, text: str) -> str:
        """1–2 character-level typos, as found in real résumés (narratives only —
        never applied to tagged entity fields, so BIO offsets stay clean)."""
        chars = list(text)
        for _ in range(self.rng.randint(1, 2)):
            if len(chars) < 8:
                break
            i = self.rng.randrange(1, len(chars) - 1)
            op = self.rng.random()
            if op < 0.4:            # drop a character
                del chars[i]
            elif op < 0.75:         # duplicate a character
                chars.insert(i, chars[i])
            else:                   # swap adjacent characters
                chars[i], chars[i + 1] = chars[i + 1], chars[i]
        return "".join(chars)

    def _narrative_gpt(self, title: str, language: str) -> str:  # pragma: no cover
        prompt = (f"Write a 2-sentence resume bullet for a {title} role "
                  f"in {'Amharic' if language == 'am' else 'English'}.")
        resp = self.openai_client.chat.completions.create(
            model="gpt-4-turbo-preview",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.8,
            max_tokens=140,
        )
        return resp.choices[0].message.content.strip()

    def _render_plaintext(self, r: Resume) -> str:
        h = HEADERS[r.language]
        if r.language == "am":
            sections = [
                f"ስም፡ {r.name}",
                f"ኢሜይል፡ {r.email}    ስልክ፡ {r.phone}",
                f"አድራሻ፡ {r.address}",
                "",
                self.rng.choice(h["edu"]),
            ]
            for e in r.education:
                gpa = f", GPA {e.gpa}" if e.gpa else ""
                sections.append(f"  - {e.degree}, {e.institution} ({e.start}-{e.end}{gpa})")
            sections += ["", self.rng.choice(h["exp"])]
            for x in r.experience:
                sections.append(f"  - {x.title}, {x.company} ({x.start}-{x.end})")
                sections.append(f"      {x.narrative}")
            sections += ["", self.rng.choice(h["skills"]),
                         "  " + ", ".join(s.label_am for s in r.skills)]
        else:
            sections = [
                f"Name: {r.name}",
                f"Email: {r.email}    Phone: {r.phone}",
                f"Address: {r.address}",
                "",
                self.rng.choice(h["edu"]),
            ]
            for e in r.education:
                gpa = f", GPA {e.gpa}" if e.gpa else ""
                sections.append(f"  - {e.degree}, {e.institution} ({e.start}-{e.end}{gpa})")
            sections += ["", self.rng.choice(h["exp"])]
            for x in r.experience:
                sections.append(f"  - {x.title}, {x.company} ({x.start}-{x.end})")
                sections.append(f"      {x.narrative}")
            sections += ["", self.rng.choice(h["skills"]),
                         "  " + ", ".join(s.label_en for s in r.skills)]
        sections.append("")
        if r.certifications:
            sections.append(self.rng.choice(h["cert"]) + ": " + ", ".join(r.certifications))
        sections.append(self.rng.choice(h["lang"]) + ": " + ", ".join(r.languages))
        return "\n".join(sections).strip()

    def _bio_tag(self, r: Resume, plaintext: str) -> list[tuple[int, int, str]]:
        tags: list[tuple[int, int, str]] = []

        def add(text: str, label: str) -> None:
            for m in re.finditer(re.escape(text), plaintext):
                tags.append((m.start(), m.end(), label))

        add(r.name, "PER")
        for e in r.education:
            add(e.institution, "ORG")
            add(e.degree, "EDU")
        for x in r.experience:
            add(x.company, "ORG")
            add(x.title, "JOB_TITLE")
            # Code-switched English titles inside Amharic narratives must be tagged too
            add(x.title_en, "JOB_TITLE")
            add(x.company_en, "ORG")
        for s in r.skills:
            add(s.label_am if r.language == "am" else s.label_en, "SKILL")
        for c in r.certifications:
            add(c, "CERT")
        return sorted(set(tags))

    def generate_one(self, language: Optional[str] = None) -> Resume:
        if language is None:
            language = "am" if self.rng.random() < 0.20 else "en"
        category_id = self._sample_category()
        level = self._sample_education_level()
        first_am, first_la = self.rng.choice(ETHIOPIAN_FIRST_NAMES)
        father_am, father_la = self.rng.choice(ETHIOPIAN_FATHER_NAMES)
        addr_am, addr_en = self.rng.choice(ETHIOPIAN_ADDRESSES)
        n_exp = max(1, min(7, int(self.rng.gauss(3.4, 1.5))))
        n_skills = self.rng.randint(5, 15)

        edu = self._make_education(language, level, n=1)
        exp = self._make_experience(language, n=n_exp)
        skills = self._sample_skills(category_id, k=n_skills)
        certs = self.rng.sample(
            [a if language == "en" else b for a, b in ESCO_CERTIFICATIONS],
            k=self.rng.randint(0, 4),
        )
        langs = (LANGUAGES_AMH if language == "am" else LANGUAGES_ENA)[:self.rng.randint(2, 4)]

        r = Resume(
            id=f"{'amres' if language == 'am' else 'enres'}-{uuid.uuid4().hex[:8]}",
            language=language,
            category_id=category_id,
            name=f"{first_am} {father_am}" if language == "am" else f"{first_la} {father_la}",
            email=(f"{first_la.lower()}.{father_la.lower()}{self.rng.randint(1, 999)}"
                   f"@{self.rng.choice(EMAIL_DOMAINS)}"),
            phone=self.rng.choice([
                f"+2519{self.rng.randint(10_000_000, 99_999_999)}",
                f"09{self.rng.randint(10_000_000, 99_999_999)}",
            ]),
            address=addr_am if language == "am" else addr_en,
            education=edu,
            experience=exp,
            skills=skills,
            certifications=certs,
            languages=langs,
            plaintext="",
            markdown="",
        )
        r.plaintext = self._render_plaintext(r)
        r.markdown = "```\n" + r.plaintext + "\n```"
        r.bio_tags = self._bio_tag(r, r.plaintext)
        return r


# ---------------------------------------------------------------------------

def split_index(i: int, n: int) -> str:
    if i < int(0.8 * n):
        return "train"
    if i < int(0.9 * n):
        return "dev"
    return "test"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate bilingual synthetic résumés.")
    parser.add_argument("--n", type=int, default=10_000)
    parser.add_argument("--am-fraction", type=float, default=0.20)
    parser.add_argument("--output", type=Path, default=Path("./data/synthetic"))
    parser.add_argument("--seed", type=int, default=1729)
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    gen = ResumeGenerator(seed=args.seed)

    started = time.time()
    for i in range(args.n):
        language = "am" if random.Random(args.seed + i).random() < args.am_fraction else "en"
        r = gen.generate_one(language=language)
        split = split_index(i, args.n)
        out_dir = args.output / split / r.language
        out_dir.mkdir(parents=True, exist_ok=True)
        with (out_dir / f"{r.id}.json").open("w", encoding="utf-8") as f:
            json.dump(asdict(r), f, ensure_ascii=False, indent=2)
        if (i + 1) % 500 == 0:
            elapsed = time.time() - started
            log.info("Generated %d / %d (%.1f%%, %.1fs)", i + 1, args.n,
                     100 * (i + 1) / args.n, elapsed)

    log.info("Done. Output: %s", args.output.resolve())


if __name__ == "__main__":
    main()
