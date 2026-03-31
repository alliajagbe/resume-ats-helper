from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ResumeSection:
    key: str
    label: str
    original_text: str


@dataclass(slots=True)
class ParsedResume:
    raw_text: str
    header_text: str
    sections: list[ResumeSection]


@dataclass(slots=True)
class SectionScore:
    section_key: str
    section_label: str
    score: int
    strengths: list[str] = field(default_factory=list)
    opportunities: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ResumeScore:
    overall_score: int
    mode: str
    target_score: int
    summary: str
    section_scores: list[SectionScore]
    global_recommendations: list[str] = field(default_factory=list)


@dataclass(slots=True)
class SectionRewrite:
    section_name: str
    original_text: str
    suggested_rewrite: str
    why_it_improves_score: str
    estimated_score_delta: int
    projected_section_score: int


@dataclass(slots=True)
class ResumeAnalysis:
    parsed_resume: ParsedResume
    score: ResumeScore
    rewrites: list[SectionRewrite]
