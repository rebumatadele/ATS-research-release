from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from ner.hybrid import ExtractedEntity, GLiNERResumeExtractor, RuleBasedSkillExtractor, SkillTerm, merge_entities


def test_rule_matcher_keeps_symbol_skills_and_longest_alias() -> None:
    extractor = RuleBasedSkillExtractor(
        [
            SkillTerm("C++", "C++"),
            SkillTerm("PostgreSQL", "PostgreSQL"),
            SkillTerm("SQL", "SQL"),
        ]
    )
    entities = extractor("Built C++ services using PostgreSQL and SQL.")
    assert [(entity.text, entity.canonical) for entity in entities] == [
        ("C++", "C++"),
        ("PostgreSQL", "PostgreSQL"),
        ("SQL", "SQL"),
    ]


def test_rule_matcher_does_not_match_substrings() -> None:
    extractor = RuleBasedSkillExtractor([SkillTerm("SQL", "SQL")])
    assert extractor("The sequel was reviewed.") == []


def test_merge_entities_preserves_contributing_sources() -> None:
    first = ExtractedEntity("Python", "SKILL", 0, 6, "lexicon-v1", canonical="Python")
    second = ExtractedEntity("Python", "SKILL", 0, 6, "gliner-multi-v2.1", score=0.9)
    merged = merge_entities([first], [second])
    assert len(merged) == 1
    assert merged[0].source == "gliner-multi-v2.1+lexicon-v1"
    assert merged[0].score == 0.9


def test_gliner_chunking_keeps_offsets_and_overlap() -> None:
    text = "one two three four five six seven"
    chunks = GLiNERResumeExtractor._text_chunks(text, chunk_words=3, overlap_words=1)
    assert chunks == [("one two three", 0), ("three four five", 8), ("five six seven", 19)]
