from __future__ import annotations

import re
from collections import Counter

from services.models import ParsedResume, ResumeScore, ResumeSection, SectionScore

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "with",
    "using",
    "into",
    "your",
    "their",
    "this",
}
ACTION_VERBS = {
    "achieved",
    "architected",
    "automated",
    "built",
    "configured",
    "created",
    "delivered",
    "designed",
    "developed",
    "drove",
    "engineered",
    "generated",
    "headed",
    "implemented",
    "improved",
    "increased",
    "launched",
    "led",
    "managed",
    "optimized",
    "partnered",
    "reduced",
    "streamlined",
}
VAGUE_PHRASES = {
    "responsible for",
    "worked on",
    "helped with",
    "participated in",
    "hardworking",
    "team player",
    "detail oriented",
}
SECTION_WEIGHTS = {
    "summary": 0.14,
    "education": 0.12,
    "skills": 0.14,
    "experience": 0.30,
    "projects": 0.18,
    "notable_mentions": 0.12,
}


def score_resume(parsed_resume: ParsedResume, mode: str, job_description: str | None = None) -> ResumeScore:
    job_keywords = extract_keywords(job_description or "")
    section_scores = [score_section(section, mode=mode, job_keywords=job_keywords) for section in parsed_resume.sections]
    weighted_total = 0.0
    total_weight = 0.0
    for section_score in section_scores:
        weight = SECTION_WEIGHTS.get(section_score.section_key, 0.1)
        weighted_total += section_score.score * weight
        total_weight += weight
    overall_score = int(round(weighted_total / total_weight)) if total_weight else 0
    target_score = 90
    summary = build_resume_summary(overall_score, target_score, mode, section_scores)
    global_recommendations = build_global_recommendations(section_scores, mode, bool(job_keywords))
    return ResumeScore(
        overall_score=overall_score,
        mode=mode,
        target_score=target_score,
        summary=summary,
        section_scores=section_scores,
        global_recommendations=global_recommendations,
    )


def score_section(section: ResumeSection, mode: str, job_keywords: list[str]) -> SectionScore:
    text = section.original_text.strip()
    if not text:
        return SectionScore(
            section_key=section.key,
            section_label=section.label,
            score=0,
            opportunities=[f"Add content for the {section.label.lower()} section."],
        )

    words = tokenize(text)
    word_count = len(words)
    bullet_count = sum(1 for line in text.splitlines() if line.strip().startswith(("•", "-", "*")))
    number_hits = len(re.findall(r"\b\d[\d.,%+/$-]*\b", text))
    action_hits = sum(1 for word in words if word in ACTION_VERBS)
    vague_hits = sum(1 for phrase in VAGUE_PHRASES if phrase in text.lower())
    first_person_hits = len(re.findall(r"\b(I|my|me|mine)\b", text))
    matched_keywords = [keyword for keyword in job_keywords if re.search(rf"\b{re.escape(keyword)}\b", text.lower())]

    score = 40
    strengths: list[str] = []
    opportunities: list[str] = []

    if word_count >= section_word_target(section.key):
        score += 10
        strengths.append("Has enough detail to be ATS-readable.")
    else:
        opportunities.append("Add more role-specific detail so the section is not too thin.")

    if section.key in {"experience", "projects"}:
        if bullet_count >= 2:
            score += 10
            strengths.append("Uses bullet-style achievements that ATS and recruiters can scan quickly.")
        elif bullet_count == 1:
            score += 6
            strengths.append("Uses an achievement-focused bullet that is easy to scan.")
        else:
            opportunities.append("Convert dense text into bullets focused on impact and outcomes.")

        if action_hits >= 2:
            score += 10
            strengths.append("Starts achievements with strong action verbs.")
        elif action_hits == 1:
            score += 6
            strengths.append("Uses a strong action verb to describe the work.")
        else:
            opportunities.append("Use stronger action verbs at the start of each bullet.")

        if number_hits >= 1:
            score += 12
            strengths.append("Includes measurable outcomes or scope.")
        else:
            opportunities.append("Add metrics, scale, or business outcomes wherever possible.")
    elif section.key == "summary":
        if number_hits >= 1:
            score += 6
            strengths.append("Highlights measurable impact in the profile.")
        else:
            opportunities.append("Anchor the summary with at least one quantified result or domain-specific strength.")
        if action_hits >= 1:
            score += 8
    elif section.key == "skills":
        grouped_skill_buckets = len([line for line in text.splitlines() if ":" in line])
        if grouped_skill_buckets >= 2:
            score += 12
            strengths.append("Organizes skills into recruiter-friendly categories.")
        else:
            opportunities.append("Group skills into categories such as languages, ML, analytics, and cloud tools.")
        if len(set(words)) >= 10:
            score += 8
    elif section.key == "education":
        if re.search(r"\b(gpa|honors|scholar|award)\b", text.lower()):
            score += 12
            strengths.append("Includes academic distinction signals.")
        else:
            opportunities.append("Include GPA, honors, scholarships, or leadership if they strengthen your candidacy.")
    elif section.key == "notable_mentions":
        if number_hits >= 1:
            score += 10
            strengths.append("Shows selectivity or scale with numbers.")
        else:
            opportunities.append("Quantify competitiveness, scholarship value, or ranking when possible.")

    if vague_hits:
        score -= 8
        opportunities.append("Replace vague phrasing with concrete actions and business outcomes.")

    if first_person_hits:
        score -= 8
        opportunities.append("Remove first-person language to keep the resume ATS-friendly.")

    if mode == "job_specific" and job_keywords:
        keyword_score, keyword_opportunity = keyword_alignment_bonus(matched_keywords, job_keywords)
        score += keyword_score
        if keyword_score >= 12:
            strengths.append("Aligns well with role-specific keywords from the target job description.")
        elif keyword_opportunity:
            opportunities.append(keyword_opportunity)
    elif mode == "generic":
        generic_keywords = generic_section_keywords(section.key)
        generic_matches = [keyword for keyword in generic_keywords if keyword in text.lower()]
        if generic_matches:
            score += min(10, len(generic_matches) * 2)
            strengths.append("Contains terms commonly associated with ATS-friendly resume language.")
        else:
            opportunities.append("Incorporate more role-specific nouns, tools, and business outcomes.")

    score = max(25 if text else 0, min(98, score))
    if not strengths:
        strengths.append("Contains relevant source material to improve further.")
    if not opportunities:
        opportunities.append("Lightly tighten wording and keyword emphasis to push the score higher.")

    return SectionScore(
        section_key=section.key,
        section_label=section.label,
        score=score,
        strengths=dedupe_preserve_order(strengths),
        opportunities=dedupe_preserve_order(opportunities),
        matched_keywords=matched_keywords[:10],
    )


def extract_keywords(text: str, limit: int = 20) -> list[str]:
    words = tokenize(text)
    frequencies = Counter(word for word in words if len(word) >= 4 and word not in STOPWORDS)
    common = [word for word, _ in frequencies.most_common(limit * 2)]
    keywords: list[str] = []
    for word in common:
        if word not in keywords:
            keywords.append(word)
        if len(keywords) >= limit:
            break
    return keywords


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]*", text.lower())


def section_word_target(section_key: str) -> int:
    return {
        "summary": 40,
        "education": 20,
        "skills": 20,
        "experience": 60,
        "projects": 40,
        "notable_mentions": 20,
    }.get(section_key, 25)


def keyword_alignment_bonus(matched_keywords: list[str], job_keywords: list[str]) -> tuple[int, str | None]:
    if not job_keywords:
        return 0, None
    ratio = len(set(matched_keywords)) / max(len(set(job_keywords[:10])), 1)
    bonus = int(round(min(18, ratio * 24)))
    if bonus >= 10:
        return bonus, None
    return bonus, "Mirror more of the job description's priority terms without overstating your experience."


def generic_section_keywords(section_key: str) -> set[str]:
    defaults = {
        "summary": {"analytics", "data", "strategy", "impact", "stakeholders"},
        "education": {"gpa", "honors", "scholar", "leadership"},
        "skills": {"python", "sql", "machine", "analytics", "cloud"},
        "experience": {"improved", "built", "reduced", "designed", "delivered"},
        "projects": {"model", "dashboard", "analysis", "python", "deployed"},
        "notable_mentions": {"award", "scholarship", "winner", "selected"},
    }
    return defaults.get(section_key, set())


def build_resume_summary(
    overall_score: int,
    target_score: int,
    mode: str,
    section_scores: list[SectionScore],
) -> str:
    weakest = sorted(section_scores, key=lambda section: section.score)[:2]
    weakest_labels = ", ".join(section.section_label for section in weakest) if weakest else "the current draft"
    if overall_score >= target_score:
        return f"This resume is already in a strong range for estimated ATS readiness. Focus on preserving clarity while lightly tailoring {weakest_labels}."
    gap = max(target_score - overall_score, 0)
    mode_phrase = "job-targeted alignment" if mode == "job_specific" else "resume clarity and impact"
    return f"The resume is about {gap} points shy of the 90 target. The fastest gains should come from improving {weakest_labels} and tightening {mode_phrase}."


def build_global_recommendations(
    section_scores: list[SectionScore],
    mode: str,
    has_job_keywords: bool,
) -> list[str]:
    low_sections = [section.section_label for section in section_scores if section.score < 75]
    recommendations: list[str] = []
    if low_sections:
        recommendations.append(f"Prioritize rewrite effort in: {', '.join(low_sections[:3])}.")
    recommendations.append("Keep every rewrite factual and grounded in work you actually completed.")
    if mode == "job_specific":
        if has_job_keywords:
            recommendations.append("Mirror the target job's terminology in the summary, experience, and skills sections.")
        else:
            recommendations.append("Paste a target job description to unlock keyword alignment scoring.")
    else:
        recommendations.append("Use measurable outcomes, tool names, and business impact language throughout the resume.")
    return recommendations


def dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
