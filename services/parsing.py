from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

from services.models import ParsedResume, ResumeSection

SECTION_DEFINITIONS: list[tuple[str, str, tuple[str, ...]]] = [
    ("summary", "Summary", ("summary", "professional summary", "profile", "objective")),
    ("education", "Education", ("education", "academics")),
    ("skills", "Skills Profile", ("skills", "skills profile", "technical skills", "core competencies")),
    (
        "experience",
        "Experience",
        ("experience", "professional experience", "work experience", "employment history"),
    ),
    ("projects", "Projects", ("projects", "analytical projects", "relevant projects")),
    (
        "notable_mentions",
        "Notable Mentions",
        ("notable mentions", "awards", "honors", "achievements", "honours"),
    ),
]

SECTION_LABELS = {key: label for key, label, _ in SECTION_DEFINITIONS}
SECTION_VARIANTS = {variant: key for key, _, variants in SECTION_DEFINITIONS for variant in variants}
DEFAULT_SECTION_ORDER = [key for key, _, _ in SECTION_DEFINITIONS]


class ResumeParsingError(RuntimeError):
    """Raised when a resume file cannot be parsed into text."""


def extract_text_from_path(path: str | Path) -> str:
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        command = ["textutil", "-convert", "txt", "-stdout", str(file_path)]
    elif suffix == ".pdf":
        command = ["pdftotext", str(file_path), "-"]
    else:
        raise ResumeParsingError(f"Unsupported resume format: {file_path.suffix or 'unknown'}")

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            check=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise ResumeParsingError(f"Required parsing tool is unavailable for {suffix} files.") from exc
    except subprocess.CalledProcessError as exc:
        raise ResumeParsingError(exc.stderr.strip() or f"Unable to extract text from {file_path.name}.") from exc

    text = normalize_text(result.stdout)
    if not text.strip():
        raise ResumeParsingError(f"{file_path.name} did not contain readable text.")
    return text


def extract_text_from_uploaded_file(uploaded_file) -> str:
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix not in {".docx", ".pdf"}:
        raise ResumeParsingError("Please upload a DOCX or PDF resume.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_path = Path(temp_file.name)
        temp_file.write(uploaded_file.getvalue())

    try:
        return extract_text_from_path(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)


def parse_resume_sections(raw_text: str) -> ParsedResume:
    lines = [clean_line(line) for line in raw_text.splitlines()]
    lines = [line for line in lines if line or line == ""]
    explicit_headings = _find_explicit_headings(lines)

    sections: list[ResumeSection] = []
    header_lines: list[str] = []

    if explicit_headings:
        first_heading_index = explicit_headings[0][0]
        header_lines = _trim_blanks(lines[:first_heading_index])
        sections.extend(_build_sections_from_headings(lines, explicit_headings))
    else:
        header_lines = _trim_blanks(lines)

    inferred_summary = _infer_summary_from_header(header_lines)
    if inferred_summary:
        sections = [ResumeSection("summary", SECTION_LABELS["summary"], inferred_summary)] + [
            section for section in sections if section.key != "summary"
        ]

    sections = _ordered_sections(sections)
    header_text = "\n".join(_header_identity_lines(header_lines)).strip()
    return ParsedResume(raw_text=normalize_text(raw_text), header_text=header_text, sections=sections)


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_line(line: str) -> str:
    line = line.replace("\u2022", "•").replace("\uf0b7", "•").replace("\u2217", "*")
    line = re.sub(r"[ \t]+", " ", line.strip())
    return line


def _find_explicit_headings(lines: list[str]) -> list[tuple[int, str]]:
    headings: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        heading_key = canonical_section_key(line)
        if heading_key:
            headings.append((index, heading_key))
    return headings


def canonical_section_key(line: str) -> str | None:
    normalized = re.sub(r"[^a-z0-9 ]", "", line.lower()).strip()
    normalized = re.sub(r"\s+", " ", normalized)
    return SECTION_VARIANTS.get(normalized)


def _build_sections_from_headings(lines: list[str], headings: list[tuple[int, str]]) -> list[ResumeSection]:
    sections: list[ResumeSection] = []
    seen: set[str] = set()
    for position, (start_index, section_key) in enumerate(headings):
        if section_key in seen:
            continue
        end_index = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        body = _trim_blanks(lines[start_index + 1 : end_index])
        if not body:
            continue
        seen.add(section_key)
        sections.append(
            ResumeSection(
                key=section_key,
                label=SECTION_LABELS.get(section_key, section_key.replace("_", " ").title()),
                original_text="\n".join(body).strip(),
            )
        )
    return sections


def _trim_blanks(lines: list[str]) -> list[str]:
    start = 0
    end = len(lines)
    while start < end and not lines[start]:
        start += 1
    while end > start and not lines[end - 1]:
        end -= 1
    return lines[start:end]


def _header_identity_lines(header_lines: list[str]) -> list[str]:
    non_empty = [line for line in header_lines if line]
    return non_empty[:2]


def _infer_summary_from_header(header_lines: list[str]) -> str:
    non_empty = [line for line in header_lines if line]
    if len(non_empty) <= 2:
        return ""
    summary_lines = non_empty[2:]
    if not summary_lines:
        return ""
    return "\n".join(summary_lines).strip()


def _ordered_sections(sections: list[ResumeSection]) -> list[ResumeSection]:
    section_map = {section.key: section for section in sections}
    ordered = [section_map[key] for key in DEFAULT_SECTION_ORDER if key in section_map]
    for section in sections:
        if section.key not in DEFAULT_SECTION_ORDER:
            ordered.append(section)
    return ordered
