from services.parsing import ResumeParsingError, parse_resume_sections


def test_parse_resume_sections_infers_summary_and_orders_sections():
    raw_text = """
    Alli Ajagbe | ajagao25@wfu.edu
    Data Scientist

    Highly motivated Data Scientist with experience building analytics systems.

    Education
    Wake Forest University | MSBA

    Skills Profile
    Python, SQL, Tableau

    Professional Experience
    • Built fraud models that reduced loss by 12%.

    Analytical Projects
    • Developed NLP model with 0.97 F1.

    Notable Mentions
    • Won regional analytics competition.
    """

    parsed = parse_resume_sections(raw_text)

    assert [section.key for section in parsed.sections] == [
        "summary",
        "education",
        "skills",
        "experience",
        "projects",
        "notable_mentions",
    ]
    assert parsed.sections[0].original_text.startswith("Highly motivated Data Scientist")


def test_parse_resume_sections_handles_missing_headings_as_header_only():
    raw_text = """
    Candidate Name
    candidate@example.com

    Data Scientist with experience in Python, SQL, and fraud detection.
    """
    parsed = parse_resume_sections(raw_text)
    assert len(parsed.sections) == 1
    assert parsed.sections[0].key == "summary"


def test_unsupported_format_error_message():
    try:
        raise ResumeParsingError("Please upload a DOCX or PDF resume.")
    except ResumeParsingError as exc:
        assert "DOCX or PDF" in str(exc)
