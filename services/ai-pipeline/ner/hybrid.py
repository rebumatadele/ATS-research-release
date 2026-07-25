"""Conservative hybrid extraction for résumé *review*, not automated decisions.

The trained BiLSTM-CRF remains the project's primary, reproducible NER model.
This module adds two independently attributable sources that can be evaluated
alongside it on messy CV text:

* a deterministic, auditable skill lexicon matcher; and
* an optional multilingual GLiNER zero-shot extractor.

Each output entity records its source.  The module deliberately makes no
ranking, screening, or rejection decision; callers must retain the manual
review gate described in ``docs/REAL_CV_VALIDATION.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Callable, Iterable, Mapping, Sequence


@dataclass(frozen=True)
class ExtractedEntity:
    """One extraction with enough provenance for an audit trail."""

    text: str
    label: str
    start: int
    end: int
    source: str
    score: float | None = None
    canonical: str | None = None


@dataclass(frozen=True)
class SkillTerm:
    """A canonical skill and one surface form that can be matched exactly."""

    canonical: str
    alias: str


# This is a deliberately compact, reviewable starter vocabulary.  It covers
# frequent technical and office skills in real English CVs while project job
# data contributes its own bilingual ESCO-labelled terms at runtime.  It is
# not presented as a complete ESCO replacement.
_COMMON_SKILL_ALIASES: Mapping[str, tuple[str, ...]] = {
    "Python": ("Python",),
    "Java": ("Java",),
    "JavaScript": ("JavaScript", "JS"),
    "TypeScript": ("TypeScript",),
    "C++": ("C++",),
    "C#": ("C#", "C Sharp"),
    "SQL": ("SQL", "Structured Query Language"),
    "PostgreSQL": ("PostgreSQL", "Postgres"),
    "MySQL": ("MySQL",),
    "MongoDB": ("MongoDB",),
    "Microsoft Excel": ("Microsoft Excel", "MS Excel", "Excel"),
    "Power BI": ("Power BI",),
    "Tableau": ("Tableau",),
    "Data analysis": ("Data analysis", "Data analytics"),
    "Data visualization": ("Data visualization", "Data visualisation"),
    "Machine learning": ("Machine learning",),
    "TensorFlow": ("TensorFlow",),
    "PyTorch": ("PyTorch",),
    "scikit-learn": ("scikit-learn", "sklearn"),
    "AWS": ("AWS", "Amazon Web Services"),
    "Microsoft Azure": ("Microsoft Azure", "Azure"),
    "Google Cloud": ("Google Cloud", "GCP"),
    "Docker": ("Docker",),
    "Kubernetes": ("Kubernetes", "K8s"),
    "Git": ("Git", "GitHub", "GitLab"),
    "Linux": ("Linux",),
    "React": ("React", "React.js"),
    "Angular": ("Angular", "AngularJS"),
    "Vue.js": ("Vue", "Vue.js"),
    "Node.js": ("Node", "Node.js"),
    "Django": ("Django",),
    "Flask": ("Flask",),
    "FastAPI": ("FastAPI",),
    ".NET": (".NET", "dotnet"),
    "Salesforce": ("Salesforce",),
    "SAP": ("SAP",),
    "QuickBooks": ("QuickBooks",),
    "AutoCAD": ("AutoCAD",),
    "Figma": ("Figma",),
    "Adobe Photoshop": ("Adobe Photoshop", "Photoshop"),
    "Project management": ("Project management",),
    "Agile": ("Agile",),
    "Scrum": ("Scrum",),
    "Jira": ("Jira",),
    "Customer service": ("Customer service",),
    "Communication": ("Communication skills",),
}


def default_skill_terms() -> list[SkillTerm]:
    """Return the versioned built-in vocabulary in a serialisable form."""

    return [
        SkillTerm(canonical, alias)
        for canonical, aliases in _COMMON_SKILL_ALIASES.items()
        for alias in aliases
    ]


def project_skill_terms(records: Iterable[Mapping[str, object]]) -> list[SkillTerm]:
    """Turn job/resume skill dictionaries into exact-match aliases.

    Expected entries have any of ``label_en``, ``label_am`` and ``esco_id``.
    Keeping this conversion separate makes the data provenance explicit and
    avoids hard-coding the synthetic vocabulary in the matcher.
    """

    terms: list[SkillTerm] = []
    for record in records:
        canonical = str(record.get("esco_id") or record.get("label_en") or "").strip()
        if not canonical:
            continue
        for key in ("label_en", "label_am"):
            alias = str(record.get(key) or "").strip()
            if alias:
                terms.append(SkillTerm(canonical=canonical, alias=alias))
    return terms


class RuleBasedSkillExtractor:
    """Exact, case-insensitive skill extraction with span-level provenance."""

    def __init__(self, terms: Sequence[SkillTerm] | None = None) -> None:
        source_terms = list(terms) if terms is not None else default_skill_terms()
        # Longest aliases first prevents an abbreviation from consuming a
        # longer, more specific phrase at the same character offset.
        self.terms = sorted(source_terms, key=lambda term: len(term.alias), reverse=True)
        self._patterns = [
            (
                term,
                re.compile(
                    # A period is ordinary sentence punctuation, so it must
                    # be allowed immediately after an alias (for example,
                    # ``SQL.``).  Symbols that are part of identifiers stay
                    # protected against substring matches.
                    rf"(?<![\w+#]){re.escape(term.alias)}(?![\w+#])",
                    flags=re.IGNORECASE,
                ),
            )
            for term in self.terms
        ]

    def __call__(self, text: str) -> list[ExtractedEntity]:
        occupied: list[tuple[int, int]] = []
        entities: list[ExtractedEntity] = []
        for term, pattern in self._patterns:
            for match in pattern.finditer(text):
                start, end = match.span()
                # Do not report a shorter alias wholly inside a match already
                # claimed by a more specific alias.
                if any(start >= left and end <= right for left, right in occupied):
                    continue
                occupied.append((start, end))
                entities.append(
                    ExtractedEntity(
                        text=match.group(0),
                        label="SKILL",
                        start=start,
                        end=end,
                        source="lexicon-v1",
                        canonical=term.canonical,
                    )
                )
        return sorted(entities, key=lambda entity: (entity.start, entity.end, entity.text))


class GLiNERResumeExtractor:
    """Optional zero-shot extractor, imported lazily to keep the base NER lean."""

    DEFAULT_LABELS = (
        "skill",
        "software tool",
        "programming language",
        "degree",
        "job title",
        "organization",
        "certification",
        "years of experience",
    )
    LABEL_MAP = {
        "skill": "SKILL",
        "software tool": "SKILL",
        "programming language": "SKILL",
        "degree": "EDU",
        "job title": "JOB_TITLE",
        "organization": "ORG",
        "certification": "CERT",
        "years of experience": "EXP_YEARS",
    }

    def __init__(
        self,
        model_name: str = "urchade/gliner_multi-v2.1",
        threshold: float = 0.35,
        device: str | None = None,
        labels: Sequence[str] | None = None,
        chunk_words: int = 160,
        chunk_overlap_words: int = 32,
    ) -> None:
        try:
            from gliner import GLiNER
        except ImportError as exc:  # pragma: no cover - exercised by CLI guidance
            raise RuntimeError(
                "GLiNER is optional. Install services/ai-pipeline/requirements.real-cv.txt "
                "before enabling it."
            ) from exc
        self.model_name = model_name
        self.threshold = threshold
        self.labels = tuple(labels or self.DEFAULT_LABELS)
        if not 0 <= chunk_overlap_words < chunk_words:
            raise ValueError("chunk_overlap_words must be non-negative and smaller than chunk_words")
        self.chunk_words = chunk_words
        self.chunk_overlap_words = chunk_overlap_words
        self.model = GLiNER.from_pretrained(str(self._resolve_model_source(model_name)))
        if device:
            self.model.to(device)

    @staticmethod
    def _resolve_model_source(model_name: str) -> Path:
        """Use a local snapshot on Windows systems without symlink privileges.

        Hugging Face's normal cache uses symlinks. The workstation used for
        this study does not grant the current account that privilege, so a
        repo-local snapshot is both more reliable and easier to record in the
        experiment manifest. A filesystem path supplied by the caller is
        respected unchanged.
        """

        supplied = Path(model_name)
        if supplied.exists():
            return supplied
        model_dir = Path(
            os.environ.get(
                "GLINER_MODEL_DIR",
                Path(__file__).resolve().parents[3] / "models" / "gliner" / "gliner_multi-v2.1",
            )
        )
        if not (model_dir / "config.json").exists():
            from huggingface_hub import snapshot_download

            model_dir.parent.mkdir(parents=True, exist_ok=True)
            snapshot_download(model_name, local_dir=model_dir)
        return model_dir

    @staticmethod
    def _text_chunks(text: str, chunk_words: int, overlap_words: int) -> list[tuple[str, int]]:
        """Split on whitespace with offsets so no long CV is silently dropped.

        GLiNER currently truncates inputs longer than 384 model tokens. A
        conservative 160-word window leaves room for the subword expansion in
        dense CV text.
        Overlap lets a phrase on a chunk boundary be observed in both chunks;
        ``merge_entities`` below removes the resulting duplicate span.
        """

        words = list(re.finditer(r"\S+", text))
        if len(words) <= chunk_words:
            return [(text, 0)]
        chunks: list[tuple[str, int]] = []
        step = chunk_words - overlap_words
        for first in range(0, len(words), step):
            last = min(first + chunk_words, len(words))
            start, end = words[first].start(), words[last - 1].end()
            chunks.append((text[start:end], start))
            if last == len(words):
                break
        return chunks

    def __call__(self, text: str) -> list[ExtractedEntity]:
        entities: list[ExtractedEntity] = []
        for chunk, offset in self._text_chunks(text, self.chunk_words, self.chunk_overlap_words):
            predictions = self.model.predict_entities(
                chunk,
                list(self.labels),
                threshold=self.threshold,
                flat_ner=True,
                multi_label=False,
            )
            for prediction in predictions:
                raw_label = str(prediction.get("label", "")).casefold()
                label = self.LABEL_MAP.get(raw_label)
                start, end = int(prediction["start"]) + offset, int(prediction["end"]) + offset
                if not label or start < 0 or end <= start or end > len(text):
                    continue
                entities.append(
                    ExtractedEntity(
                        text=str(prediction.get("text") or text[start:end]),
                        label=label,
                        start=start,
                        end=end,
                        source="gliner-multi-v2.1",
                        score=float(prediction["score"]) if prediction.get("score") is not None else None,
                    )
                )
        return merge_entities(entities)


def merge_entities(*groups: Iterable[ExtractedEntity]) -> list[ExtractedEntity]:
    """Merge equivalent spans while preserving every contributing source."""

    merged: dict[tuple[str, int, int, str], ExtractedEntity] = {}
    for entity in (entity for group in groups for entity in group):
        key = (entity.label, entity.start, entity.end, (entity.canonical or entity.text).casefold())
        prior = merged.get(key)
        if prior is None:
            merged[key] = entity
            continue
        sources = sorted(set(prior.source.split("+")) | set(entity.source.split("+")))
        merged[key] = ExtractedEntity(
            text=prior.text,
            label=prior.label,
            start=prior.start,
            end=prior.end,
            source="+".join(sources),
            score=max(score for score in (prior.score, entity.score) if score is not None)
            if prior.score is not None or entity.score is not None
            else None,
            canonical=prior.canonical or entity.canonical,
        )
    return sorted(merged.values(), key=lambda entity: (entity.start, entity.end, entity.label, entity.source))


class HybridResumeExtractor:
    """Combine optional trained, lexicon, and zero-shot sources for evaluation."""

    def __init__(
        self,
        lexicon: RuleBasedSkillExtractor,
        ner: Callable[[str, str], Iterable[object]] | None = None,
        gliner: Callable[[str], Iterable[ExtractedEntity]] | None = None,
    ) -> None:
        self.lexicon = lexicon
        self.ner = ner
        self.gliner = gliner

    def __call__(self, text: str, language: str = "en") -> list[ExtractedEntity]:
        neural: list[ExtractedEntity] = []
        if self.ner is not None:
            for entity in self.ner(text, language):
                neural.append(
                    ExtractedEntity(
                        text=str(entity.text),
                        label=str(entity.label),
                        start=int(entity.start),
                        end=int(entity.end),
                        source="bilstm-crf",
                    )
                )
        zero_shot = list(self.gliner(text)) if self.gliner is not None else []
        return merge_entities(neural, self.lexicon(text), zero_shot)
