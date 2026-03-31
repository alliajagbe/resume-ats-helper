from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

import requests

from services.models import ResumeSection, SectionRewrite, SectionScore
from services.scoring import extract_keywords, score_section

DEFAULT_MODEL_API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL_NAME = "openai/gpt-oss-120b:free"


@dataclass(slots=True)
class RewriteClientConfig:
    api_url: str = DEFAULT_MODEL_API_URL
    model_name: str = DEFAULT_MODEL_NAME
    api_key: str | None = None
    app_name: str = "Resume ATS Rewrite UI"
    site_url: str = "http://localhost:8501"

    @classmethod
    def from_env(cls) -> "RewriteClientConfig":
        return cls(
            api_url=os.getenv("ATS_MODEL_API_URL", DEFAULT_MODEL_API_URL),
            model_name=os.getenv("ATS_MODEL_NAME", DEFAULT_MODEL_NAME),
            api_key=os.getenv("ATS_MODEL_API_KEY"),
            app_name=os.getenv("ATS_APP_NAME", "Resume ATS Rewrite UI"),
            site_url=os.getenv("ATS_SITE_URL", "http://localhost:8501"),
        )


def generate_section_rewrite(
    section: ResumeSection,
    section_score: SectionScore,
    mode: str,
    job_description: str | None,
    config: RewriteClientConfig | None = None,
) -> SectionRewrite:
    config = config or RewriteClientConfig.from_env()
    if config.api_key:
        try:
            result = _generate_with_hosted_model(section, section_score, mode, job_description, config)
            if result:
                return result
        except requests.RequestException:
            pass

    return _generate_with_local_fallback(section, section_score, mode, job_description)


def _generate_with_hosted_model(
    section: ResumeSection,
    section_score: SectionScore,
    mode: str,
    job_description: str | None,
    config: RewriteClientConfig,
) -> SectionRewrite | None:
    prompt = build_rewrite_prompt(section, section_score, mode, job_description)
    payload = {
        "model": config.model_name,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an ATS resume rewrite assistant. Rewrite only from the facts provided. "
                    "Do not invent employers, metrics, dates, tools, or achievements. "
                    "Return valid JSON with keys suggested_rewrite and why_it_improves_score."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": config.site_url,
        "X-Title": config.app_name,
    }
    response = requests.post(config.api_url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    content = data["choices"][0]["message"]["content"]
    parsed = extract_json_block(content)
    suggested_rewrite = clean_model_text(parsed.get("suggested_rewrite", ""))
    why_text = clean_model_text(parsed.get("why_it_improves_score", ""))
    if not suggested_rewrite:
        return None
    projected_score = score_section(
        ResumeSection(section.key, section.label, suggested_rewrite),
        mode=mode,
        job_keywords=extract_keywords(job_description or ""),
    ).score
    return SectionRewrite(
        section_name=section.label,
        original_text=section.original_text,
        suggested_rewrite=suggested_rewrite,
        why_it_improves_score=why_text or default_why_text(section_score, mode),
        estimated_score_delta=max(0, projected_score - section_score.score),
        projected_section_score=projected_score,
    )


def _generate_with_local_fallback(
    section: ResumeSection,
    section_score: SectionScore,
    mode: str,
    job_description: str | None,
) -> SectionRewrite:
    suggested_rewrite = heuristic_rewrite(section, section_score, mode, job_description)
    projected_score = score_section(
        ResumeSection(section.key, section.label, suggested_rewrite),
        mode=mode,
        job_keywords=extract_keywords(job_description or ""),
    ).score
    why_text = default_why_text(section_score, mode)
    return SectionRewrite(
        section_name=section.label,
        original_text=section.original_text,
        suggested_rewrite=suggested_rewrite,
        why_it_improves_score=why_text,
        estimated_score_delta=max(0, projected_score - section_score.score),
        projected_section_score=projected_score,
    )


def build_rewrite_prompt(
    section: ResumeSection,
    section_score: SectionScore,
    mode: str,
    job_description: str | None,
) -> str:
    matched_keywords = ", ".join(section_score.matched_keywords) if section_score.matched_keywords else "none yet"
    job_context = job_description.strip() if job_description else "No job description provided."
    return f"""
Rewrite the resume section below to improve estimated ATS readiness.

Section name: {section.label}
Current score: {section_score.score}/100
Current opportunities:
- {chr(10).join(section_score.opportunities[:4])}

Matched job keywords: {matched_keywords}
Mode: {mode}

Constraints:
- Stay fully truthful to the source material.
- Preserve the candidate's core facts, employers, dates, scope, and outcomes.
- Use stronger ATS-friendly wording, cleaner structure, and clearer impact framing.
- If the section is skills, return grouped skill categories.
- If the section is experience or projects, prefer bullet points.

Source section:
{section.original_text}

Target job description:
{job_context}
""".strip()


def heuristic_rewrite(
    section: ResumeSection,
    section_score: SectionScore,
    mode: str,
    job_description: str | None,
) -> str:
    lines = [line.strip("• ").strip() for line in section.original_text.splitlines() if line.strip()]
    job_keywords = extract_keywords(job_description or "", limit=8)
    keyword_phrase = ", ".join(job_keywords[:4])

    if section.key == "summary":
        base = " ".join(lines)
        rewrite = re.sub(r"\s+", " ", base).strip()
        if keyword_phrase and mode == "job_specific":
            rewrite += f" Brings experience that aligns with {keyword_phrase}."
        if not re.search(r"\b\d", rewrite):
            rewrite += " Delivers measurable business impact across data, analytics, and decision-making workflows."
        return rewrite

    if section.key == "skills":
        grouped = []
        for line in lines:
            if ":" in line:
                grouped.append(line)
            else:
                grouped.append(f"Core Tools: {line}")
        if keyword_phrase and mode == "job_specific":
            grouped.append(f"Priority Job Keywords: {keyword_phrase}")
        return "\n".join(dict.fromkeys(grouped))

    if section.key in {"experience", "projects"}:
        rewritten_lines = []
        for line in lines:
            sentence = ensure_action_led(line)
            sentence = strengthen_bullet(sentence)
            rewritten_lines.append(f"• {sentence}")
        if keyword_phrase and mode == "job_specific":
            rewritten_lines.append(f"• Reinforced alignment with target needs across {keyword_phrase}.")
        return "\n".join(dict.fromkeys(rewritten_lines))

    if section.key == "education":
        joined = "\n".join(lines)
        if "Honors" not in joined and any(word in joined.lower() for word in ("scholar", "gpa", "honor")):
            joined += "\nHonors: Highlight scholarships, leadership, or academic distinction where relevant."
        return joined

    if section.key == "notable_mentions":
        bullets = [f"• {strengthen_bullet(line)}" for line in lines]
        return "\n".join(dict.fromkeys(bullets))

    return "\n".join(f"• {strengthen_bullet(line)}" for line in lines)


def ensure_action_led(line: str) -> str:
    if not line:
        return line
    first_word = re.findall(r"[A-Za-z]+", line[:20])
    if first_word and first_word[0].lower() in {
        "built",
        "developed",
        "engineered",
        "optimized",
        "led",
        "created",
        "implemented",
        "designed",
        "headed",
        "partnered",
        "architected",
        "configured",
    }:
        return line
    return f"Delivered {line[0].lower() + line[1:]}" if len(line) > 1 else line


def strengthen_bullet(line: str) -> str:
    text = re.sub(r"\s+", " ", line).strip()
    if not re.search(r"\b\d", text):
        text += " with clear business impact."
    if not text.endswith("."):
        text += "."
    return text


def extract_json_block(content: str) -> dict[str, str]:
    if isinstance(content, dict):
        return content
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            return {}
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}


def clean_model_text(text: str) -> str:
    return text.strip().strip("`")


def default_why_text(section_score: SectionScore, mode: str) -> str:
    top_opportunity = section_score.opportunities[0] if section_score.opportunities else "Improve clarity and impact."
    mode_tail = (
        " It also increases alignment with target job language."
        if mode == "job_specific"
        else " It also improves clarity, scannability, and ATS-friendly phrasing."
    )
    return top_opportunity + mode_tail
